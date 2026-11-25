"""
This file contains a function to calculate weather sensitivity for a given label and number of solves.
"""
# NOT RUN BY GEOSTOCH-X. Reads n saved solves of the original workflow and writes each scenario's
# LCOH to <label>_sensitivity.csv (the original weather-sensitivity study).
import csv  # write CSV files
from os import chdir, getcwd, makedirs  # folder helpers (not used below)
from copy import deepcopy  # deep copies (not used below)
from pathlib import Path  # file paths
from h2_plan.opt import H2Planning  # the model class (to load saved solves)
from pyomo.environ import value  # read numbers from the solved model


def get_weather_sensitivity(label, n_solve):  # label = run-name prefix; n_solve = how many runs
    """
    Calculate weather sensitivity for a given label and number of solves.

    Args:
        label (str): Label for the sensitivity analysis.
        n_solve (int): Number of solves to perform.

    Returns:
        None: Writes results to a CSV file.
    """

     # Get the current working directory
    current_dir = Path(__file__).resolve().parent  # this file's folder
    
    # Target directory for presolved model
    data_dir = current_dir.parent.parent / 'data'  # output folder: src/h2_plan/data
    
    obj_dict = {}  # run number -> list of per-scenario LCOH
      # Get the current working directory

    for count in range(1, n_solve + 1):  # each run 1 .. n_solve
        try:  # carry on if one run fails
            key = f'{label}{count}'  # its run name, e.g. "label3"

            # Retrieve the solve instance
            solve = H2Planning.get_solve(key=key, reinitialise=True)  # load the solved model from tmp/post

            m = solve.instance  # the model
            end = value(m.end_time_index)  # last hour index

            # Cumulative output along each scenario path. The continuity set has
            # 12 entries per row: (s, t, d), its predecessor, the vector-decision
            # point and that point's predecessor.
            cumulative_demand = {(0, 0, 1): 0}  # discounted output accumulated along each path, starting at 0
            for s, t, d, s_0, t_0, d_0, s_v, t_v, d_v, *_ in m.vector_continuity_set:  # through the hours in order
                previous = 0 if (s, t, d) == (s_0, t_0, d_0) else cumulative_demand[(s_0, t_0, d_0)]  # previous total (0 in the first hour, which is linked to itself)
                cumulative_demand[(s, t, d)] = previous + (  # total so far = previous + this hour's discounted hydrogen output
                    8760 / (end + 1)  # scale to a year
                    * value(m.amortisation_plant)  # x annuity factor
                    * sum(m.energy_vector_production_flux[(s_v, t_v, d_v), q].value * d  # x NH3 made / 120 GJ/t
                          / value(m.hydrogen_LHV) for q in m.vectors)
                )

            # Calculate production vector
            production_vector = []  # one LCOH per scenario
            for s in m.scenario:  # each leaf scenario
                if cumulative_demand[s, end, 1] != 0:  # it produced something:
                    production_vector.append(  # LCOH of that path = 1000 x (CAPEX + its OPEX) / its output
                        1000
                        * (m.CAPEX.value + m.OPEX[s].value)
                        / cumulative_demand[s, end, 1]
                    )
                else:  # no output:
                    production_vector.append('No Production')  # mark it

                # Store results in the dictionary
                obj_dict[count] = production_vector  # store the run's list

        except Exception as e:  # the run failed:
            print(f'Failed Solve {count}: {e}')  # report it
            obj_dict[count] = ['Failed Solve']  # mark it
            continue  # next run

    # Write results to a CSV file
    data_dir.mkdir(parents=True, exist_ok=True)  # make the output folder
    with open(data_dir / f'{label}_sensitivity.csv', mode='w', newline='') as file:  # open the CSV
        writer = csv.writer(file)  # CSV writer
        for key, values in obj_dict.items():  # one row per run
            if isinstance(values, list):  # a list:
                writer.writerow([key] + list(map(str, values)))  # run number then the values
            else:  # otherwise:
                writer.writerow([key, str(values)])  # run number and the message