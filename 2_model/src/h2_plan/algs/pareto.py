"""
This module contains the ParetoFront class, which is used to build and plot Pareto fronts for optimization problems.
"""

# NOT RUN BY GEOSTOCH-X. Original workflow: solve the model for a list of values of one parameter
# and plot the resulting per-scenario LCOH (mean with shaded spread) against that parameter.
import os  # operating-system helpers
import csv  # CSV files
import numpy as np  # arrays and statistics
import matplotlib.pyplot as plot  # plotting
from pathlib import Path  # file paths
from os import chdir, getcwd  # folder helpers (not used below)
from dill import dump, load  # save / load Python objects
from pyomo.environ import value as pyomo_value  # read numbers from a model
from h2_plan.opt.core import H2Planning, CACHE_DIR  # model class and its cache folder
from copy import deepcopy  # deep copies
from numpy import floor  # round down (not used below)


def save_csv(array, title, folder='PreOptimisationDataStore'):  # write a dict or list to a two-column CSV
    """
    Save a dictionary or list as a CSV file.

    Args:
        array (dict or list): Data to save.
        title (str): Name of the CSV file.
        folder (str): Folder to save the file in.
    """
    if isinstance(array, dict):  # a dictionary:
        data = array  # use as is
    else:  # a list:
        data = {i: value for i, value in enumerate(array)}  # number its items

    csv_file = os.path.join(folder, title)  # output file path
    os.makedirs(folder, exist_ok=True)  # make the folder

    with open(csv_file, mode='w', newline='') as file:  # open the file
        writer = csv.writer(file)  # CSV writer
        writer.writerow(['Key', 'Value'])  # header row
        for key, value in data.items():  # one row per entry
            writer.writerow([key, value])


class Pareto:  # a parameter sweep ("Pareto front")
    """
    Class to build and plot Pareto fronts for optimization problems.
    """
    instance = None  # (class attribute: the model)

    def __init__(self, model, parameter_name, values_list):  # model = an H2Planning object; parameter_name = what to vary; values_list = its values
        """
        Initialize the ParetoFront instance.

        Args:
            model: Optimization model instance.
            parameter_name (str): Name of the parameter to vary.
            values_list (list): List of parameter values.
        """
        self.instance = model.instance  # the built model
        self.parameter_name = parameter_name  # parameter to vary
        self.values_list = values_list  # its values
        self.label = model.key  # run name

    def build_models(self, original_parameters):  # save one parameter set per value (solved later with class_solve)
        """
        Build and save models for each parameter value.

        Args:
            original_parameters (dict): Original model parameters.
        """
        # Same cache as H2Planning, so class_solve(key=f'{label}_{count}') finds
        # the parameter pickles and get_solve finds the solved instances.
        cache_dir = CACHE_DIR  # cache folder
        (cache_dir / 'pareto').mkdir(parents=True, exist_ok=True)  # make tmp/pareto
        (cache_dir / 'pre').mkdir(parents=True, exist_ok=True)  # make tmp/pre
        if self.parameter_name == 'WeatherFactor':  # weather sweeps are not supported
            raise NotImplementedError("WeatherFactor fronts are not supported")

        with open(cache_dir / f'pareto/{self.label}.log', 'w') as log:  # log of the run names written
            for count, value in enumerate(self.values_list):  # each value
                parameters = deepcopy(original_parameters)  # copy the parameters
                parameters[self.parameter_name] = value  # set the varied parameter
                with open(cache_dir / f'pre/{self.label}_{count}.pickle', 'wb') as f:  # save the parameter set as tmp/pre/<label>_<n>.pickle
                    dump(parameters, f)
                log.write(f'{self.label}_{count}_' + '\n')  # log its name

        with open(cache_dir / f'pareto/{self.label}.pickle', 'wb') as f:  # save this sweep object itself
            dump(self, f)

    @classmethod  # class method: Pareto.build_fronts(key)
    def build_fronts(cls, key):  # read every solved run of the sweep and collect per-scenario LCOH
        """
        Build Pareto fronts by solving models for each parameter value.

        Args:
            key (str): Key to identify the Pareto front.
        """

        cache_dir = CACHE_DIR  # cache folder
        cls.label = key  # sweep name
        if cls.instance is None:  # no sweep in memory:
            with open(cache_dir / f'pareto/{cls.label}.pickle', 'rb') as f:  # load the saved sweep
                cls = load(f)

        obj_dict = {}  # (parameter, value) -> LCOH of each scenario
        for count, value in enumerate(cls.values_list):  # each value of the sweep
            try:  # carry on if one fails
                key = f'{cls.label}_{count}'  # its run name

                solve = H2Planning.get_solve(key=key, reinitialise=True)  # load the solved model

                cumulative_demand = {(0, 0, 1): 0}  # discounted output accumulated along each path
                for s, t, d, s_0, t_0, d_0, s_v, t_v, d_v, s_v0, t_v0, d_v0 in solve.instance.vector_continuity_set:  # through the hours in order
                    previous = (0 if (s, t, d) == (s_0, t_0, d_0)  # previous total (0 in the first hour)
                                else cumulative_demand[(s_0, t_0, d_0)])
                    cumulative_demand[(s, t, d)] = previous + (  # + this hour's discounted hydrogen output:
                        8760 / (pyomo_value(solve.instance.end_time_index) + 1)  # scale to a year
                        * pyomo_value(solve.instance.amortisation_plant)  # x annuity factor
                        * sum(  # x NH3 made / 120 GJ/t
                            solve.instance.energy_vector_production_flux[(s_v, t_v, d_v), q].value * d
                            / pyomo_value(solve.instance.hydrogen_LHV)
                            for q in solve.instance.vectors
                        )
                    )

                production_vector = []  # one LCOH per scenario
                for s in solve.instance.scenario:  # each scenario
                    if cumulative_demand[s, solve.instance.end_time_index.value, 1] != 0:  # it produced something:
                        production_vector.append(  # LCOH = 1000 x (CAPEX + its OPEX) / its output
                            1000 * (solve.instance.CAPEX.value + solve.instance.OPEX[s].value)
                            / cumulative_demand[s, solve.instance.end_time_index.value, 1]
                        )
                    else:  # no output:
                        production_vector.append('No Production')  # mark it
                    obj_dict[(cls.parameter_name, value)] = production_vector  # store
            except Exception as e:  # a run failed:
                print(f'Failed Solve {cls.parameter_name} {value}: {e}')  # report it
                obj_dict[(cls.parameter_name, value)] = ['Failed Solve']  # mark it
                continue  # next
        with open(cache_dir / f'pareto/{cls.label}.csv', mode='w', newline='') as file:  # write all results to tmp/pareto/<label>.csv
            writer = csv.writer(file)  # CSV writer
            for key, values in obj_dict.items():  # one row per value
                if isinstance(values, list):  # a list:
                    writer.writerow([key] + list(map(str, values)))  # key then the values
                else:  # otherwise:
                    writer.writerow([key, str(values)])  # key and the message

    @classmethod  # class method: plot a saved sweep
    def plot_pareto_front(cls, filename, axis_labels=('Varied Parameter', 'Objective Value'),
                          normaliser=(1, 1), times_time=False, aspect=(10, 8), existing=None):
        """
        Plot the Pareto front from a CSV file.

        Args:
            filename (str): Name of the CSV file.
            axis_labels (tuple): Labels for the axes.
            normaliser (tuple): Normalization factors for x and y axes.
            times_time (bool): Whether to multiply by time.
            aspect (tuple): Aspect ratio of the plot.
            existing: Existing plot object to add to.
        """
        
        csv_file = os.path.join(CACHE_DIR / 'pareto', filename)  # the sweep's CSV file

        with open(csv_file, mode='r') as file:  # count its rows
            n_lines = sum(1 for _ in file)

        arrays = [[] for _ in range(n_lines)]  # one list of numbers per row
        first_column = []  # the row labels
        x_values = []  # x values (the varied parameter)

        with open(csv_file, mode='r') as file:  # read the file
            reader = csv.reader(file)  # CSV reader
            for count, row in enumerate(reader):  # each row
                try:  # skip rows that are not numbers
                    first_column.append(row[0])  # the label
                    for j in row[1:]:  # each value
                        if float(j) != float(j):  # stop at a NaN
                            break
                        arrays[count].append(float(j))  # keep the number
                except ValueError:  # not a number:
                    continue  # skip
        for count in range(len(arrays) - 1, -1, -1):  # from the last row back to the first:
            if len(arrays[count]) == 0:  # an empty row:
                arrays.pop(count)  # drop it
                first_column.pop(count)  # and its label

        for item in first_column:  # each label, e.g. "('discount_factor', 0.08)":
            start_idx = item.find('(')  # position of "("
            end_idx = item.find(')')  # position of ")"
            if start_idx != -1 and end_idx != -1:  # both found:
                tuple_str = item[start_idx + 1:end_idx]  # text inside the brackets
                tuple_elements = tuple_str.split(',')  # split at the comma
            x_values.append(float(tuple_elements[1].strip()) / normaliser[0])  # the parameter value, scaled

        if times_time:  # optionally multiply by the x value
            arrays = [np.array(arrays[count]) * x_values[count] / normaliser[1] for count in range(len(arrays))]
        else:  # otherwise just scale
            arrays = [np.array(arr) / normaliser[1] for arr in arrays]

        means = [np.mean(arr) for arr in arrays]  # mean LCOH per value
        stds = [np.std(arr) for arr in arrays]  # standard deviation per value

        # 20 bands from 1 to 0.01 standard deviations
        confidence_intervals = np.logspace(np.log10(1), np.log10(0.01), 20, base=10)  # 20 shading levels, from 1 down to 0.01 standard deviations
        if existing is not None:  # drawing on an existing plot:
            plt = existing  # use it
            color = '#00509E'  # blue line
        else:  # new plot:
            color = 'black'  # black line
            plt = plot  # matplotlib
            plt.figure(figsize=aspect)  # new figure

        plt.plot(x_values, means, marker='o', linestyle='-', color=color, label=filename[:3])  # the mean line

        widest = [mean + std for mean, std in zip(means, stds)]   # ci = 1 band  # mean + 1 standard deviation (for the y-axis limit)
        for ci in confidence_intervals:  # each shading level
            lower_bounds = [mean - ci * std for mean, std in zip(means, stds)]  # lower edge
            upper_bounds = [mean + ci * std for mean, std in zip(means, stds)]  # upper edge
            plt.fill_between(x_values, lower_bounds, upper_bounds, color=color, alpha=(1 - ci) * 0.75)  # shade between them (narrower bands darker)
        plt.ylim((0, max(widest) * 1.25))  # y-axis from 0 to 125 % of the widest band
        plt.xlabel(axis_labels[0])  # axis labels
        plt.ylabel(axis_labels[1])
        plt.title('Pareto Front')  # title
        plt.grid(False)  # no grid
        return plt  # return the plot
