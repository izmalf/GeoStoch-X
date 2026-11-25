"""
This code defines the OptimisationModel class, which is used to create and solve an optimisation model using Pyomo.
"""
# USED BY GEOSTOCH-X: geostochx/model.py build_core_instance() calls H2Planning(parameters, key,
# filename, filepath), which runs __init__ -> setup_model -> generate_objective_function -> build_model.
# GeoStoch-X then takes planning.instance and changes it (model.py). The other methods (class_solve,
# get_solve, get_param_dict, generate_plots) are h2_plan's own workflow and are not used by GeoStoch-X.

import time  # timing messages
from sys import exit  # stop the program on a missing file
from dill import dump, load  # save / load Pyomo models to files (dill handles objects pickle cannot)
from pathlib import Path  # file paths
from matplotlib import rcParams  # plot settings (generate_plots only)
from pyomo.environ import (  # Pyomo building blocks
    AbstractModel, Objective, minimize, SolverFactory, TerminationCondition,
    TransformationFactory, Var, value
)
from .vars.param import generate_parameters  # sets and parameters (vars/param.py)
from .funcs.ineq import generate_inequalities, objective_function  # constraints and objective (funcs/ineq.py)
from .vars.vars import generate_variables  # decision variables (vars/vars.py)
from .utils import (  # plotting helpers (opt/utils.py), used only by generate_plots
    wind_energy, vector_production, hydrogen_production,
    hydrogen_storage_tank_level, origin_storage_tank_levels, grid_energy,
    curtailed_energy, objective_cdf, active_trains, LCOH_contributions
)

# One cache folder for every model pickle and solver log:
#   tmp/pre   built instances or parameter dictionaries (build_model, Pareto)
#   tmp/post  solved instances (class_solve, read back by get_solve)
#   tmp/log   Gurobi / CBC logs
CACHE_DIR = Path(__file__).resolve().parent.parent / "tmp"  # src/h2_plan/tmp


class H2Planning:  # builds (and in h2_plan's own workflow, solves) one plant model
    instance = None  # the built Pyomo model (set by build_model)
    """
    This class is used to create and solve an optimisation model using Pyomo.
    It includes methods for setting up the model, generating the objective function,
    building the model, and solving it using a specified solver.
    It also includes methods for generating plots of the results and for handling
    warm starts.

    Attributes:
    .. parameters 
        instance: The Pyomo model instance.
        key: A string used to identify the model.
        solver: The solver used to solve the model.
        results: The results of the optimisation.
        model: The Pyomo model.
        alpha: The transparency level for plots.
        custom_cmap: A list of colors for plots.
        linewidth: The line width for plots.
    .. methods
        __init__(self, parameters, key, probabilities=False):
            Initializes the model with the given parameters and key.
        setup_model(self, parameters, probabilities):
            Sets up the model with the given parameters.
        generate_objective_function(self):
            Generates the objective function for the model.

        build_model(self):
            Builds the model and saves it to a file.
        get_param_dict(file_name):
            Loads the parameters from a file and returns an OptimisationModel instance.
        get_parameters(file_name):
            Loads the parameters from a file and returns them as a dictionary.
        class_solve(cls, unbounded=False, feasibility=1e-2, optimality=1e-8,
            mip_percentage=5, random_seed=42, solver='gurobi', key=None,
            parallel=False, time=None, reinitialise=False):
            Solves the model using the specified solver and parameters.
        get_solve(cls, key, reinitialise=False):
            Loads the model from a file and returns an OptimisationModel instance.
       
         generate_plots(self, all=True, demand=False, storage_tanks=False,
            conversion_process=False, electrolyser_production=False,
            curtailed=False, grid=False, quality=150):
            Generates plots of the results.
        
    """

    def __init__(self, parameters, key, filename, filepath = None):  # GeoStoch-X calls this
        self.key = key  # run name (GeoStoch-X: GX_<site>_<mode>_seed<n>)
        self.filename = filename  # wind file name (<site>_wind_4MW_GJh.csv); the solar file is found from it
        self.filepath = filepath  # folder with the weather files
        start_time = time.time()  # start the clock
        self.setup_model(parameters)  # declare sets, parameters, variables and constraints
        self.generate_objective_function()  # declare h2_plan's objective (GeoStoch-X switches it off later)
        print(f'[INFO] Setup Model completed in {time.time() - start_time:.2f} seconds')  # the "Setup Model" log line

        start_time = time.time()  # restart the clock
        self.build_model()  # create the concrete model (fill in every index and constraint)
        print(f'[INFO] Model Built in {time.time() - start_time:.2f} seconds')  # the "Model Built" log line

    def setup_model(self, parameters):  # declare the model's parts (nothing is filled in yet)
        self.model = AbstractModel()  # an abstract Pyomo model: rules first, data at create_instance
        self.model.random_seed = int(parameters['random_seed'])  # seed for the random week choice
        generate_parameters(self.model, parameters, self.filename, self.filepath)  # tree, weather, plant data
        generate_variables(self.model)  # decision variables
        generate_inequalities(self.model)  # constraints

    def generate_objective_function(self):  # h2_plan's objective: minimise Z (levelised cost)
        self.model.Obj = Objective(rule=objective_function, sense=minimize)

    def build_model(self):  # turn the abstract model into a concrete one and save it
        self.instance = self.model.create_instance()  # build every variable and constraint for every index
        presolve_dir = CACHE_DIR / 'pre'  # tmp/pre
        presolve_dir.mkdir(parents=True, exist_ok=True)
        with open(presolve_dir/f"{self.key}.pickle", 'wb') as f:  # save the built model to tmp/pre/<key>.pickle
            dump(self.instance, f)  # (GeoStoch-X deletes this file straight after, to save disk space)

    @staticmethod
    def get_parameters(file_name):  # (not used by GeoStoch-X) read a saved parameter dictionary
        """Parameter dictionary pickled under tmp/pre (e.g. by Pareto.build_models)."""
        path = CACHE_DIR / 'pre' / f"{file_name}.pickle"  # its file
        if not path.exists():  # missing: stop
            print(f"[ERROR] File {path.name} does not exist in {path.parent}")
            exit(1)
        with open(path, 'rb') as f:  # read and return it
            return load(f)

    @staticmethod
    def get_param_dict(file_name, filename=None, filepath=None):  # (not used) build a model from saved parameters
        """Build a model from a pickled parameter dictionary.

        A parameter dictionary may carry its weather file as the keys
        'weather_filename' and 'weather_filepath'; otherwise pass them here.
        """
        parameters = dict(H2Planning.get_parameters(file_name))  # the saved parameters (a copy)
        # strings are not model parameters (extract_values rejects them)
        filename = filename or parameters.pop('weather_filename', None)  # weather file: given, or stored in the dict
        filepath = filepath or parameters.pop('weather_filepath', None)
        parameters.pop('weather_filename', None)  # make sure neither key stays in the parameters
        parameters.pop('weather_filepath', None)
        if filename is None:  # no weather file anywhere
            raise ValueError(f"No weather file known for the parameters in {file_name}.pickle")
        return H2Planning(parameters, key=file_name, filename=filename, filepath=filepath)  # build it

    @classmethod
    def class_solve(  # (not used by GeoStoch-X, which solves in geostochx/solve.py) solve once with Gurobi or CBC
        cls, feasibility=1e-2, optimality=1e-8, mip_percentage=5,
        random_seed=42, solver='gurobi', key=None, parallel=False, timer=None,
        reinitialise=False, verbose = True, gurobi_options=None
    ):
        """
        This method solves the optimisation model using the specified solver
        and parameters. It also handles warm starts and saves the results to a file.
        
        Parameters:
        .. feasibility (float): Feasibility tolerance for the solver.
        .. optimality (float): Optimality tolerance for the solver.
        .. mip_percentage (float): MIP gap percentage for the solver.
        .. random_seed (int): Random seed for the solver.
        .. solver (str): The solver to use (default is 'gurobi').
        .. key (str): A string used to identify the model.
        .. parallel (bool): Whether to use parallel processing (default is False).
        .. time (int): Time limit for the solver (default is None).
        .. reinitialise (bool): Whether to reinitialise the model (default is False).

        """
        cls.filename = key  # remember the run name
        cache_dir = CACHE_DIR  # tmp folder
        (cache_dir / "log").mkdir(parents=True, exist_ok=True)  # make tmp/log
        start_time = time.time()  # start the clock

        # Check if the instance is None or if reinitialisation is required
        if cls.instance is None or reinitialise:  # no model in memory: load the saved one
            with open(cache_dir / f"pre/{key}.pickle", 'rb') as f:
                loaded = load(f)
                if isinstance(loaded, dict):  # a parameter dictionary: build the model from it
                    print('Loaded recognised as dict')
                    cls = H2Planning.get_param_dict(key)
                else:  # an already-built model
                    print('[INFO] Loaded recognised as instance')
                    cls.instance = loaded
                cls.key = key

        # Setting up the solver
        solve_kwargs = {}  # extra arguments for solve()
        cls.solver = SolverFactory(solver)  # Gurobi or CBC
        
        if solver == "cbc":  # CBC settings
            cls.solver.options['ratioGap'] = mip_percentage / 100  # relative MIP gap (5 % default)
            cls.solver.options['logLevel'] = 1
            cls.solver.options['randomCbcSeed'] = random_seed
            if parallel:
                cls.solver.options['threads'] = 8
            solve_kwargs['tee'] = True  # show the solver log
            solve_kwargs['logfile'] = str(cache_dir / f"log/{cls.key}.log")
        elif solver == "gurobi":  # Gurobi settings
            cls.solver.options['FeasibilityTol'] = feasibility  # constraint tolerance (default 0.01 here; GeoStoch-X uses 1e-7)
            cls.solver.options['OptimalityTol'] = optimality
            cls.solver.options['MIPGap'] = mip_percentage / 100  # 5 % default (GeoStoch-X uses 0.1 %)
            if timer is not None:  # optional time limit
                cls.solver.options['TimeLimit'] = timer
            if gurobi_options:  # any extra Gurobi options
                for option, value in gurobi_options.items():
                    cls.solver.options[option] = value
            cls.solver.options['LogToConsole'] = 1  # print the log
            cls.solver.options['LogFile'] = str(cache_dir / f"log/{cls.key}.log")  # and save it
            solve_kwargs['tee'] = True
            if parallel:  # 8 threads, 2 distributed jobs
                cls.solver.options['Threads'] = 8
                cls.solver.options['DistributedMIPJobs'] = 2
                
        if verbose is False:  # quiet mode: no log output
            cls.solver.options['LogToConsole'] = 0
            cls.solver.options.pop('LogFile', None)
            cls.solver.options['OutputFlag'] = 0
            solve_kwargs['tee'] = False


        # Solving the model
        cls.results = cls.solver.solve(cls.instance, **solve_kwargs)  # solve
        
        print(f'[INFO] Solved in {time.time() - start_time:.2f} seconds. Status = {cls.results.solver.termination_condition}')

        # Saving the results
        if verbose:  # print the solver's result summary
            cls.results.write()
        
        # Check if the directory exists, if not create it
        if not (cache_dir / "post").exists():
            (cache_dir / "post").mkdir(parents=True, exist_ok=True)


        open(cache_dir / f"post/{cls.key}.pickle", 'a').close()  # make sure the file exists

        with open(cache_dir / f"post/{cls.key}.pickle", 'wb') as f:  # save the solved model to tmp/post
            dump(cls.instance, f)
        return cls

    @classmethod
    def get_solve(cls, key, reinitialise=False):  # (not used) load a solved model from tmp/post
        """
        This method loads the model from a file and returns an OptimisationModel instance.
        """
        # class_solve writes solved instances to CACHE_DIR/post
        if cls.instance is None or reinitialise:  # nothing in memory: read the file
            with open(CACHE_DIR / f"post/{key}.pickle", 'rb') as f:
                cls.instance = load(f)
                cls.key = key
        return cls

    def generate_plots(  # (not used) h2_plan's result plots, drawn by opt/utils.py
        self, all=True, demand=False, storage_tanks=False, conversion_process=False,
        electrolyser_production=False, curtailed=False, grid=False, quality=150
    ):
        """
        This method generates plots of the results using matplotlib.
        Parameters:
        .. all (bool): If True, generates all plots.
        .. demand (bool): If True, generates demand plots.
        .. storage_tanks (bool): If True, generates storage tank plots.
        .. conversion_process (bool): If True, generates conversion process plots.
        .. electrolyser_production (bool): If True, generates electrolyser production plots.
        .. curtailed (bool): If True, generates curtailed energy plots.
        .. grid (bool): If True, generates grid energy plots.
        .. quality (int): Quality of the plots (default is 150).
        """
        # Set the font properties for the plots
        rcParams['font.family'] = 'serif'
        rcParams['font.serif'] = ['CMU Serif'] + rcParams['font.serif']
        rcParams['figure.dpi'] = quality  # resolution

        # Set the colors for the plots
        colors = [
            "#232333", "#000080", "#0000CD", "#008080", "#232333", "#C71585",
            "#DC143C", "#006400", "#40E0D0", "#EE82EE", "#7B68EE", "#FF0000",
            "#FF8C00", "#00FF7F", "#F5F5F5", "#00BFFF", "#F0E68C", "#AFEEEE",
            "#FFB6C1", "#E6E6FA", "#FA8072", "#FFA500", "#98FB98"
        ]

        # Set the transparency level and line width for the plots
        self.alpha = 0.75
        self.custom_cmap = colors
        self.linewidth = 1.25

        # Generate the plots based on the specified parameters
        if demand or all:  # wind and solar output
            wind_energy(self)
        if grid or all:  # grid electricity
            grid_energy(self)
        if curtailed or all:  # curtailed power
            curtailed_energy(self)
        if storage_tanks or all:  # H2 buffer and NH3 tank levels
            hydrogen_storage_tank_level(self)
            origin_storage_tank_levels(self)
        if conversion_process or all:  # NH3 production and running trains
            vector_production(self)
            active_trains(self)
        if electrolyser_production or all:  # hydrogen production
            hydrogen_production(self)
        objective_cdf(self)  # distribution of the objective over scenarios
        LCOH_contributions(self, threshold=0.01)  # LCOH broken down by component


