"""
This module implements the Dinkelbach algorithm for optimizing the levelized cost of hydrogen (LCOH).
"""

# NOT RUN BY GEOSTOCH-X (it has its own loop in geostochx/solve.py). This is how the original
# StochasticModel found the minimum LCOH: it solved h2_plan's NPV model with the hydrogen price set
# to the current LCOH guess, recomputed LCOH from that design, and repeated until the two agreed to
# within 5 % (GeoStoch-X: 0.001 EUR/kg). Each round rebuilds the whole model from scratch.
from numpy import abs  # absolute value
import pandas as pd  # tables (iteration log)
from copy import deepcopy  # deep copies of the parameters
from pathlib import Path  # file paths
from h2_plan.opt import H2Planning  # the model builder
from h2_plan.opt.core import CACHE_DIR  # h2_plan's cache folder (src/h2_plan/tmp)
from pyomo.environ import value  # read numbers from the solved model
import time  # clock


class Dinkelbach:  # the original Dinkelbach loop
    instance = None  # (unused class attribute)

    def __init__(self, key, tolerance=0.05, initial_guess=5, model=None):  # store the settings (this constructor is not used by warm_start)
        """
        Initialize the Dinkelbach class.

        Args:
            key (str): Unique identifier for the instance.
            tolerance (float): Convergence tolerance for the algorithm.
            initial_guess (float): Initial guess for the LCOH value.
            model (object): Optional model instance.
        """
        self.key = key  # run name
        self.tolerance = tolerance  # relative tolerance (5 %)
        self.initial_guess = initial_guess  # first LCOH guess
        self.instance = model  # optional model

    @classmethod  # class method: called as Dinkelbach.warm_start(...)
    def warm_start(cls, key, original_parameters, initial_guess=5, tolerance=0.05, max_price=10,
                   time_lim=None, filename=None, filepath=None):
        """
        Perform a warm start for the Dinkelbach algorithm.

        Args:
            key (str): Unique identifier for the instance.
            original_parameters (dict): Original parameters for the optimization model.
            initial_guess (float): Initial guess for the LCOH value.
            tolerance (float): Convergence tolerance for the algorithm.
            max_price (float): Maximum allowable price for hydrogen.
            time_lim (float): Optional time limit for the optimization process.
            filename, filepath: weather file passed to H2Planning (defaults to the
                parameters' 'weather_filename' / 'weather_filepath' keys).
        """
        hydrogen_price = max_price  # start the "price" at the maximum (10)
        break_out = False  # True once converged
        LCOH = initial_guess  # first LCOH guess (5)
        start_time = time.time()  # start the clock
        filename = filename or original_parameters.get('weather_filename')  # weather file: given, or stored in the parameters
        filepath = filepath or original_parameters.get('weather_filepath')
        if filename is None:  # no weather file: stop
            raise ValueError("Dinkelbach.warm_start needs the weather filename")

        # The loop can resume: each round is written to tmp/dinklebach/<key>.csv and read back.
        # Iteration log
        cache_dir = CACHE_DIR  # cache folder
        (cache_dir / 'dinklebach').mkdir(parents=True, exist_ok=True)  # make tmp/dinklebach

        # Iterate until the difference between hydrogen_price and LCOH is within tolerance
        while abs(hydrogen_price - LCOH) > tolerance * hydrogen_price:  # repeat while price and LCOH differ by more than 5 % of the price

            try:  # try to read the iteration log
                df = pd.read_csv(cache_dir / f'dinklebach/{key}.csv')  # the log for this run
                if not df.empty:  # it has rows:
                    # Retrieve the last row of the log file
                    last_row = df.iloc[-1]  # the last round
                    hydrogen_price = last_row['Hydrogen Price']  # its price
                    LCOH = last_row['LCOH']  # its LCOH
                    break_out = last_row['Break Out']  # whether it had converged
                else:  # empty log:
                    # Initialize the log file if empty
                    df = pd.DataFrame(columns=['Hydrogen Price', 'LCOH', 'Break Out'])  # start a log table
                    new_row = pd.DataFrame([{  # with the current values
                        'Hydrogen Price': hydrogen_price,
                        'LCOH': LCOH,
                        'Break Out': break_out
                    }])
                    df = pd.concat([df, new_row], ignore_index=True)  # add the row
                    df.to_csv(cache_dir / f'dinklebach/{key}.csv', index=False)  # save it
            except FileNotFoundError:  # no log yet:
                # Create a new log file if it does not exist
                df = pd.DataFrame(columns=['Hydrogen Price', 'LCOH', 'Break Out'])  # create one with the current values
                new_row = pd.DataFrame([{
                    'Hydrogen Price': hydrogen_price,
                    'LCOH': LCOH,
                    'Break Out': break_out
                }])
                df = pd.concat([df, new_row], ignore_index=True)
                df.to_csv(cache_dir / f'dinklebach/{key}.csv', index=False)  # save it

            if not break_out:  # not converged yet:
                # Adjust LCOH if it exceeds the maximum price
                if LCOH > max_price:  # cap the guess at the maximum price
                    LCOH = max_price

                # Update parameters with the current hydrogen price
                parameters = deepcopy(original_parameters)  # copy the parameters
                parameters.pop('weather_filename', None)   # strings are not model parameters
                parameters.pop('weather_filepath', None)
                hydrogen_price = LCOH  # new price = current LCOH guess
                parameters['hydrogen_price'] = LCOH  # put it in the NPV objective (Z = cost - output x price)

                # Solve the optimization model
                H2Planning(parameters, key, filename=filename, filepath=filepath)  # rebuild the whole model with this price
                current_time = time.time()  # time so far
                if time_lim is not None:  # with a time limit:
                    instance = H2Planning.class_solve(  # solve with the time that is left (at least 1 s); 5 % MIP gap, 0.01 feasibility tolerance (class_solve defaults)
                        key=key,
                        timer=max(1.0, time_lim - (current_time - start_time)),
                        reinitialise=True
                    ).instance
                else:  # no time limit:
                    instance = H2Planning.class_solve(  # solve
                        key=key,
                        reinitialise=True
                    ).instance

                # Annual hydrogen output of the design, discounted (same formula as obj_constraint_2):
                # Calculate the discounted demand
                discounted_demand = (  # (8760 / horizon) x annuity factor x
                    (8760 / (value(instance.end_time_index) + 1) * value(instance.amortisation_plant) *
                     sum(
                         sum(
                             (instance.leaf_nodes[s, t, d]) *  # leaf count of each node (equal weights: every path 1/27)
                             instance.energy_vector_production_flux[(s_v, t_v, d_v), q].value * d  # x NH3 made (GJ/h) x 1 h
                             for s, t, d, s_v, t_v, d_v in instance.vector_set_time  # over every hour and node
                         ) / value(instance.hydrogen_LHV)  # / 120 GJ/t = hydrogen tonnes
                         for q in instance.vectors
                     )) / len(instance.scenario.data())  # / 27 paths: average over the scenarios
                )

                # Update LCOH based on the new discounted demand
                LCOH = (  # new LCOH = 1000 x (mean OPEX + CAPEX) / discounted output
                    (10**3) * sum(instance.OPEX[s].value / len(instance.scenario) for s in instance.scenario) +  # mean operating cost over the paths
                    (10**3) * instance.CAPEX.value  # + capital cost
                ) / discounted_demand  # / output

                # Check for convergence
                if abs(hydrogen_price - LCOH) < tolerance * hydrogen_price:  # price and LCOH within 5 %:
                    break_out = True  # converged

                # Log the updated values
                new_row = pd.DataFrame([{  # log this round
                    'Hydrogen Price': hydrogen_price,
                    'LCOH': LCOH,
                    'Break Out': break_out
                }])
                df = pd.concat([df, new_row], ignore_index=True)  # add it
                df.to_csv(cache_dir / f'dinklebach/{key}.csv', index=False)  # save the log
