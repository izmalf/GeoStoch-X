"""
This module generates the parameters for the stochastic optimization model.
"""
# USED BY GEOSTOCH-X: generate_parameters builds the scenario tree, reads the weather and fills in
# every plant parameter. GeoStoch-X passes the dictionary from geostochx/model.py core_parameters().
# Values come from data/default/default.json; where it gives [low, central, high], extract_values(…, 1)
# below keeps the central value. Cost parameters (amortisation_*, *_unit_capital_cost, LCOWP …) feed
# only h2_plan's own cost constraints, which GeoStoch-X switches off and replaces (model.py _add_costs).


from pyomo.environ import Set, Param  # Pyomo sets and parameters
from numpy.random import randint, seed  # numpy random numbers (seeded below)
from math import floor  # round down
from os import path, chdir, getcwd  # file-system helpers (not used below)
from pickle import load  # read pickled files (not used below)
from pathlib import Path  # file paths
from PyStochOpt import StochasticGrid  # the compiled Rust library that builds the scenario tree and samples the weather
from pandas import read_pickle, read_csv  # CSV / pickle readers (not used below)
from numpy import ones, int64  # array of ones; numpy integer type

def extract_values(dictionary, index):  # pick one value from every [low, central, high] list
    """
    Recursively extracts values from a nested dictionary based on the given index.
    Args:
        dictionary (dict): The input dictionary.
        index (int): The index to extract values from lists or tuples.
    Returns:
        dict: A dictionary with extracted values.
    """
    extracted_dict = {}  # the result
    for key, value in dictionary.items():  # each entry
        if isinstance(value, dict):  # a nested dictionary:
            extracted_dict[key] = extract_values(value, index)  # filter it too
        elif isinstance(value, (tuple, list)):  # a list or tuple of options:
            extracted_dict[key] = value[index] if index < len(value) else None  # take the option at 'index' (1 = central), or None if the list is shorter
        elif isinstance(value, (int, int64, float)):  # a plain number:
            extracted_dict[key] = value  # keep it
        else:  # anything else (e.g. text) is not allowed
            raise ValueError(
                f"Values should be tuples, lists, integers, or floats. "
                f"Your dict contains/is a {type(value)}"
            )
    return extracted_dict  # the filtered dictionary


# (added for GeoStoch-X; see geostochx/model.py build_core_instance and geostochx/weeks.py)
# Optional node weather supplied by the caller (GeoStoch-X representative weeks):
# {"wind": {(s, t, 1): value}, "solar": {...}} for every node of the tree grid.
# None keeps PyStochOpt's random week sampling.
WEATHER_OVERRIDE = None  # stays None for random sampling (the original StochasticModel method)


def generate_parameters(model, parameters, filename, filepath):  # called by H2Planning.setup_model (opt/core.py)
    """
    Generates and initializes parameters and sets for a stochastic optimization model.
    Args:
        model: The optimization model to which parameters and sets will be added.
        parameters (dict): A dictionary containing various parameters required for the model.
    Returns:
        None
    """
    # Set the random seed for reproducibility
    seed(model.random_seed)  # seed numpy's random generator, so runs are repeatable

    # Extract the necessary parameters from the dictionary
    parameters = extract_values(parameters, 1)  # keep the central value of every option list

    # Generate sets for vectors and electrolysers
    model.vectors = Set(initialize=[  # set of energy carriers switched on: {"NH3"}
        key for key, value in parameters['booleans']['vector_choice'].items() if value  # (keys whose switch is True)
    ])
    model.electrolysers = Set(initialize=[  # set of electrolyser types switched on: {"alkaline"}
        key for key, value in parameters['booleans']['electrolysers'].items() if value
    ])
    model.time = Set(initialize=range(  # hours of one scenario path: 0 .. (stages + 1) x stage length - 1 (e.g. 0..671)
        (parameters['n_stages'] + 1) * parameters['stage_duration']  # (3 + 1) x 168 = 672 hours
    ))
    model.time.construct()  # build the set now (needed below)

    # Stochastic structure: scenario = leaf paths, stage = 0 (root) .. n_stages
    # Generate parameters for the stochastic system
    model.scenario = Set(initialize=range(  # leaf scenarios 0 .. branches^stages - 1 (27 for 3 x 3)
        parameters['n_stochastics'] ** parameters['n_stages']
    ))
    model.stage = Set(initialize=range(parameters['n_stages'] + 1))  # stages 0 .. 3
    model.vector_operating_duration = Param(  # hours per NH3-train decision (1 here)
        initialize=parameters['vector_operating_duration']
    )
    model.n_stages = Param(initialize=parameters['n_stages'], mutable=False)  # number of branching stages (3)
    model.n_stochastics = Param(initialize=parameters['n_stochastics'], mutable=False)  # branches per stage (3)
    model.stage_duration = Param(initialize=parameters['stage_duration'], mutable=False)  # hours per stage (168 or 336)
    model.relaxed_ramping = Param(initialize=parameters['relaxed_ramping'], mutable=False)  # ramping option (True)
    model.grid_connection = Param(  # grid connection switch (False)
        initialize=parameters['booleans']['grid_connection'], mutable=False
    )
    model.shipping_decision = Param(  # hours between h2_plan ship decisions (168)
        initialize=parameters['shipping_decision'], mutable=False
    )
    model.net_present_value = Param(  # objective switch (h2_plan's objective; switched off by GeoStoch-X)
        initialize=parameters['booleans']['net_present_value'], mutable=False
    )

    # Construct sets and parameters
    model.vectors.construct()  # build these sets and parameters now (later code needs their values)
    model.electrolysers.construct()  # build it now
    model.n_stages.construct()  # build it now
    model.n_stochastics.construct()  # build it now
    model.stage_duration.construct()  # build it now
    model.shipping_decision.construct()  # build it now
    model.vector_operating_duration.construct()  # build it now
    model.scenario.construct()  # build it now
    model.stage.construct()  # build it now
    model.net_present_value.construct()  # build it now

    # Generate non-anticipativity structure for the stochastic system
    repeat_stages = {  # how many leaf scenarios share each hour's node (used by h2_plan's original cost terms)
        key: parameters['n_stochastics'] ** parameters['n_stages'] /  # = 27 / 3^(stage of hour t): 27 in the root week, 9, 3, then 1 in the last stage
             parameters['n_stochastics'] ** (key // parameters['stage_duration'])
        for key in model.time  # one value per hour
    }

    parameters['vector_operating_duration'] = int(parameters['vector_operating_duration'])  # make sure these are whole numbers
    parameters['shipping_decision'] = int(parameters['shipping_decision'])  # (same for the ship decision interval)
    model.repeat_stages = Param(  # store it on the model
        model.time, initialize=repeat_stages, mutable=False
    )
    model.repeat_stages.construct()
    model.wind = Param(initialize=parameters['booleans']['wind'], mutable=False)  # wind switch (True)
    model.solar = Param(initialize=parameters['booleans']['solar'], mutable=False)  # solar switch (True)
    model.solar.construct()  # build them now
    model.wind.construct()
    model.grid_wheel = Param(  # grid wheeling switch (False)
        initialize=parameters['booleans']['grid_wheel'], mutable=False
    )
    model.grid_wheel.construct()

    if model.grid_wheel:  # wheeling on (not in GeoStoch-X):
        parameters['wheel_period'] = int(parameters['wheel_period'])  # wheeling period in hours
        model.wheel_period = Param(initialize=parameters['wheel_period'], mutable=False)

    # PyStochOpt's StochasticGrid (Rust): it lists every tree node and draws a random contiguous week
    # (stage block) from the year's weather for each node, using the seed. See PyStochOpt/src/lib.rs.
    # Initialize stochastic grid
    stochastic_grid = StochasticGrid(  # tree: stages, branches, hours per stage, seed
        parameters['n_stages'], parameters['n_stochastics'],
        parameters['stage_duration'], model.random_seed
    )

    weather_path = Path(__file__).parent.parent.parent / "weathermodel/data/"  # an old weather folder (not used below)

    # Read the wind file and give every node its weather. Wind-only runs merge (cluster) near-equal hours;
    # GeoStoch-X has wind AND solar, so it takes the "else" branch below (hourly, no clustering).
    # Add wind dataset
    if model.wind and not model.solar:  # wind only, no solar:
        if model.grid_wheel:  # with grid wheeling: merge hours, but keep the ship and wheeling decision points
            wind_samples = stochastic_grid.add_dataset(  # (epsilon 0.001: hours whose values differ by less than this can be merged)
                filename, filepath,
                cluster=False, epsilon=0.001,
                cluster_points=[
                    (parameters['shipping_decision'], parameters['shipping']['loading_time']),
                    (parameters['wheel_period'], 0)
                ]
            )
        else:  # wind only, no wheeling:
            wind_samples = stochastic_grid.add_dataset(  # merge hours, keeping the ship decision points
                filename, filepath,
                cluster=True, epsilon=0.001,
                cluster_points=[
                    (parameters['shipping_decision'], parameters['shipping']['loading_time'])
                ]
            )
    else:  # wind and solar (GeoStoch-X):
        wind_samples = stochastic_grid.add_dataset(  # one value per (node, hour, 1) from the wind file: GJ/h from one 4 MW turbine
            filename, filepath, cluster=False
        )

    if WEATHER_OVERRIDE is not None:  # GeoStoch-X clustered tree: replace PyStochOpt's random weeks with the chosen weeks
        if set(WEATHER_OVERRIDE["wind"]) != set(wind_samples):  # the supplied weather must cover exactly the same nodes and hours
            raise ValueError("Supplied wind weather does not match the tree grid")
        wind_samples = WEATHER_OVERRIDE["wind"]  # use the supplied wind

    # Index sets built from the tree. get_grid() lists every operating point (node s, hour t, length d=1);
    # new_grid(k, shift) gives, for each operating point, the point that starts its k-hour block
    # (shift 1 = one hour earlier on the same path). Zipping them pairs each point with the one it needs.
    # Generate sets for vector continuity and shipping
    model.vector_continuity_set = Set(  # (point, previous point, train decision now, train decision an hour earlier): 12 numbers
        initialize=zip( 
            stochastic_grid.get_grid(),
            stochastic_grid.new_grid(1, 1),  # the operating point one hour earlier on the same path (the first hour points to itself)
            stochastic_grid.new_grid(parameters['vector_operating_duration']),  # the NH3-train decision covering this hour
            stochastic_grid.new_grid(parameters['vector_operating_duration'], 1)  # the NH3-train decision one hour earlier
        ),
        dimen=12
    )

    leaf_nodes = stochastic_grid.leaf_nodes()  # number of leaf scenarios passing through each node (1 to 27)

    model.vector_set_time = Set(  # (operating point, its NH3-train decision): 6 numbers
        initialize=zip(
            stochastic_grid.get_grid(),
            stochastic_grid.new_grid(parameters['vector_operating_duration'])
        ),
        dimen=6
    )
    model.vector_param_set = Set(  # the NH3-train decisions themselves, each listed once
        initialize=stochastic_grid.remove_duplicates(
            stochastic_grid.new_grid(parameters['vector_operating_duration'])
        )
    )
    model.shipping_set_time = Set(  # (operating point, its ship decision): used only by h2_plan's ship constraints
        initialize=zip(
            stochastic_grid.get_grid(),
            stochastic_grid.new_grid(parameters['shipping_decision'])
        ),
        dimen=6
    )
    model.full_set = Set(initialize=stochastic_grid.get_grid(), dimen=3)  # every operating point (s, t, d): the main index of hourly variables
    model.continuity_set = Set(  # (operating point, the point one hour earlier): used by every storage balance
        initialize=zip(
            stochastic_grid.get_grid(),
            stochastic_grid.new_grid(1, 1)
        ),
        dimen=6
    )
    model.shipping_param_set = Set(  # the ship decisions, each listed once (h2_plan ships only)
        initialize=stochastic_grid.remove_duplicates(
            stochastic_grid.new_grid(parameters['shipping_decision'])
        )
    )
    model.shipping_continuity_set = Set(  # index set for h2_plan's ship-loading balance (switched off in GeoStoch-X)
        initialize=zip(
            stochastic_grid.get_grid(),
            stochastic_grid.new_grid(1, 1),
            stochastic_grid.new_grid(parameters['shipping_decision']),
            stochastic_grid.new_grid(parameters['shipping_decision'], 1),
            stochastic_grid.new_grid(
                parameters['shipping_decision'], parameters['shipping']['loading_time']
            )
        ),
        dimen=15
    )

    model.full_set.construct()  # build these sets now
    model.continuity_set.construct()
    model.vector_param_set.construct()

    # (time and tree parameters; the old comment below says "variables" but these are parameters)
    # Add other decision variables
    model.end_time_index = Param(initialize=model.time.at(-1), mutable=False)  # last hour of the horizon (e.g. 671)
    model.time_values = Param(  # each hour's own number (used in the ramp rules)
        model.time, initialize={key: key for key in model.time}, mutable=False
    )
    model.leaf_nodes = Param(model.full_set, initialize=leaf_nodes)  # leaf count per node (GeoStoch-X divides it by 27 for random-tree probabilities)
    model.leaf_nodes.construct()  # build it now

    # Generate energy-related parameters
    n_samp = sum([  # number of tree nodes over stages 0 .. n_stages + 1 (not used below)
        parameters['n_stochastics'] ** stage
        for stage in range(parameters['n_stages'] + 2)
    ])

    if model.wind:  # wind on:
        model.turbine_power = Param(  # hourly wind output per node: GJ/h from one turbine
            model.full_set, initialize=wind_samples, mutable=False
        )
        model.turbine_power.construct()  # build it now

    if model.solar:
        # Soft-coupled H3-specific solar profile.
        #
        # Wind filename:
        #   <h3_id>_wind_4MW_GJh.csv
        #
        # Matching solar filename:
        #   <h3_id>_solar_1MW_Cameron.csv
        #
        # Wind and solar therefore correspond to the same Geo-X H3 site.
        wind_suffix = "_wind_4MW_GJh.csv"  # wind file ending; the solar file name is made from the same hexagon ID

        if not filename.endswith(wind_suffix):  # the wind file must have that ending
            raise ValueError(
                "Cannot infer H3 ID for coupled solar profile from "
                f"wind filename: {filename}"
            )

        h3_id = filename[:-len(wind_suffix)]  # the hexagon (H3) ID
        solar_filename = f"{h3_id}_solar_1MW_Cameron.csv"  # the matching solar file name
        coupled_solar_path = Path(filepath) / solar_filename  # its full path

        if not coupled_solar_path.exists():  # the solar file must exist
            raise FileNotFoundError(
                "Solar is enabled but the matching H3-specific solar "
                f"profile was not found: {coupled_solar_path}"
            )

        print(  # log line "[INFO] Reading H3-specific solar CSV file"
            f"[INFO] Reading H3-specific solar CSV file: "
            f"{coupled_solar_path}"
        )

        solar_samples = stochastic_grid.add_dataset(  # solar per node from the same tree (same weeks as wind): kW from 1 MW of PV
            solar_filename,
            filepath,
            cluster=False,
        )
        if WEATHER_OVERRIDE is not None:  # GeoStoch-X clustered tree: use the supplied solar
            if set(WEATHER_OVERRIDE["solar"]) != set(solar_samples):  # must cover the same nodes and hours
                raise ValueError("Supplied solar weather does not match the tree grid")
            solar_samples = WEATHER_OVERRIDE["solar"]  # use it
        model.solar_power = Param(  # hourly solar output per node: kW per MW installed
            model.full_set, initialize=solar_samples, mutable=False
        )
        model.solar_power.construct()  # build it now

    # Plant efficiencies and energy use (central values from default.json):
    model.fuel_cell_efficiency = Param(  # fuel cell: 0.6 (electricity out per hydrogen in, LHV)
        initialize=parameters['efficiencies']['fuel_cell'], mutable=False
    )
    model.turbine_efficiency = Param(  # wind turbines: 0.97 (losses between turbine and site)
        initialize=parameters['efficiencies']['turbine'], mutable=False
    )
    model.compressor_effiency = Param(  # hydrogen compressor: 0.995 (share of H2 kept)
        initialize=parameters['efficiencies']['compressor'], mutable=False
    )
    model.electrolyser_compression_energy = Param(  # electricity to compress electrolyser hydrogen: 5.62 GJ per tonne H2 (alkaline)
        model.electrolysers, initialize={
            key: parameters['miscillaneous']['electrolyser_compression_energy'][key]
            for key, value in parameters['booleans']['electrolysers'].items() if value
        }, mutable=False
    )
    model.storage_compression_penalty = Param(  # extra compression to put H2 into the buffer: 4.79 GJ per tonne H2
        initialize=parameters['miscillaneous']['storage_compression_penalty'], mutable=False
    )
    model.vector_compression_penalty = Param(  # compression before NH3 synthesis: 2.14 GJ per tonne H2
        model.vectors, initialize={
            key: parameters['miscillaneous']['vector_compression_penalty'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    model.electrolyser_efficiency = Param(  # electrolyser efficiency (GeoStoch-X sets it to the Geo-X value, 0.499 on the 120 GJ/t basis)
        model.electrolysers, initialize={
            key: parameters['efficiencies']['electrolysers'][key]
            for key, value in parameters['booleans']['electrolysers'].items() if value
        }, mutable=False
    )

    model.hydrogen_LHV = Param(  # hydrogen energy content: 120 GJ per tonne (LHV)
        initialize=parameters['miscillaneous']['hydrogen_LHV'], mutable=False
    )

    # Generate vector-related parameters
    model.single_train_throughput_limit = Param(  # size of one NH3 train: 114 t NH3 per hour
        model.vectors, initialize={
            key: parameters['vector_production']['single_train_throughput'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    model.vector_calorific_value = Param(  # NH3 energy content: 18.8 GJ per tonne
        model.vectors, initialize={
            key: parameters['efficiencies']['vector_calorific_value'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )
    # Define the minimum process throughput for each vector
    model.minimum_process_throughput = Param(  # minimum load of a running train: 0.4 of its size
        model.vectors, initialize={
            key: parameters['vector_production']['minimum_train_throughput'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the boil-off energy penalty for each vector
    model.bol_energy_penalty = Param(  # electricity for boil-off re-liquefaction (0 for NH3)
        model.vectors, initialize={
            key: parameters['vector_production']['boil_off_energy_penalty'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the boil-off rate (percentage) for each vector
    model.bol_rate = Param(  # boil-off rate per hour (0 for NH3)
        model.vectors, initialize={
            key: parameters['vector_production']['boil_off_percentage'][key] / 100
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the fixed energy penalty for each vector
    model.vector_fixed_energy_penalty = Param(  # share of a train's electricity drawn whenever it runs: 0.4
        model.vectors, initialize={
            key: parameters['vector_production']['fixed_energy_penalty'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the variable energy penalty for each vector
    model.vector_variable_energy_penalty = Param(  # train electricity per tonne of NH3: 1.826 GJ/t
        model.vectors, initialize={
            key: parameters['vector_production']['variable_energy_penalty'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the fugitive efficiency for each vector
    model.vector_fugitive_efficiency = Param(  # share of NH3 kept after losses: 0.95
        model.vectors, initialize={
            key: parameters['efficiencies']['vector_fugitive'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the synthetic efficiency for each vector
    model.vector_synthetic_efficiency = Param(  # NH3 energy made per unit of hydrogen energy used: 0.888
        model.vectors, initialize={
            key: parameters['efficiencies']['vector_synthesis'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the ramp-down limit for each vector
    model.ramp_down_limit = Param(  # largest fall in output per hour: 0.25 of train size
        model.vectors, initialize={
            key: parameters['vector_production']['ramp_down_limit'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Define the ramp-up limit for each vector
    model.ramp_up_limit = Param(  # largest rise in output per hour: 0.1 of train size
        model.vectors, initialize={
            key: parameters['vector_production']['ramp_up_limit'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # h2_plan ship data (not used by GeoStoch-X: its ship constraints are switched off)
    # Add shipping-related parameters
    model.journey_time = Param(  # voyage time: 360 h
        initialize=parameters['shipping']['journey_time'], mutable=False
    )
    model.loading_time = Param(  # ship loading time: 8 h
        initialize=parameters['shipping']['loading_time'], mutable=False
    )
    model.ship_storage_capacity = Param(  # ship capacity: 130,000 t NH3
        model.vectors, initialize={
            key: parameters['shipping']['storage_capacity'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )

    # Present-value factors for h2_plan's own cost terms (not used by GeoStoch-X, which annualises with a CRF):
    # Calculate the amortisation factor for equipment replacement
    equipment_lives = ones(parameters['replacement_frequencies']['system_duration'] + 20)  # one factor per possible replacement interval (1 .. 50 years)

    # Present-value factor of equipment bought in year 0 and replaced every i
    # years: equipment_lives[i - 1] = sum of delta**k for k = 0, i, 2i, ... < duration.
    # For i = 1 this is the annuity factor used for OPEX and output. (The year-0
    # purchase is the initial 1; replacement in year j is discounted by delta**j.
    # Earlier versions used delta**(j - 1), which counted year 0 twice for i = 1.)
    for i in range(1, parameters['replacement_frequencies']['system_duration']):  # replacement interval i (years)
        for j in range(1, parameters['replacement_frequencies']['system_duration']):  # year j of the plant's 30-year life
            if j % i == 0:  # equipment replaced in year j (every i years)
                equipment_lives[i - 1] += (1 / (1 + parameters['miscillaneous']['discount_factor'])) ** j  # add the discounted cost of that replacement (discount rate 12.1 %, central)

    # Add amortised costs for each piece of equipment to the model
    # factor for each piece of equipment, from its replacement interval (e.g. turbines every 30 years):
    model.amortisation_turbine = Param(
        initialize=equipment_lives[floor(parameters['replacement_frequencies']['turbine'] - 1)], mutable=False
    )
    model.amortisation_solar = Param(
        initialize=equipment_lives[floor(parameters['replacement_frequencies']['solar'] - 1)], mutable=False
    )
    model.amortisation_fuel_cell = Param(
        initialize=equipment_lives[floor(parameters['replacement_frequencies']['fuel_cell'] - 1)], mutable=False
    )
    model.amortisation_hydrogen_storage = Param(
        initialize=equipment_lives[floor(parameters['replacement_frequencies']['hydrogen_storage'] - 1)], mutable=False
    )
    model.amortisation_vector_production = Param(
        model.vectors, initialize={
            key: equipment_lives[floor(parameters['replacement_frequencies']['vector_production'][key] - 1)]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )
    model.amortisation_electrolysers = Param(
        model.electrolysers, initialize={
            key: equipment_lives[floor(parameters['replacement_frequencies']['electrolysers'][key] - 1)]
            for key, value in parameters['booleans']['electrolysers'].items() if value
        }, mutable=False
    )
    model.amortisation_vector_storage = Param(
        model.vectors, initialize={
            key: equipment_lives[floor(parameters['replacement_frequencies']['vector_storage'][key] - 1)]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )
    model.amortisation_compressor = Param(
        initialize=equipment_lives[floor(parameters['replacement_frequencies']['compressor'] - 1)], mutable=False
    )
    model.amortisation_plant = Param(initialize=equipment_lives[0], mutable=False)  # factor for one-year intervals = annuity factor for yearly costs and output

    # Define hydrogen price
    model.hydrogen_price = Param(initialize=parameters['hydrogen_price'])  # hydrogen sale price (only in h2_plan's NPV objective)

    # h2_plan's levelised cost of wind and solar power (not used by GeoStoch-X):
    # Calculate Levelized Cost of Energy (LCOE) for wind and solar
    lcoap = []  # list of levelised power costs
    if model.wind:  # wind on:
        lcowp = (  # (turbine CAPEX x replacement factor + O&M x annuity) / annual turbine output (probability-weighted)
            (parameters['capital_costs']['turbine'] * equipment_lives[parameters['replacement_frequencies']['turbine'] - 1] +
             (parameters['operating_costs']['turbine'] * equipment_lives[0])) /
            ((8760 * parameters['efficiencies']['turbine'] * equipment_lives[0] /
              int(model.time.at(-1) + 1) *
              sum([model.turbine_power[s, t, d] * d * model.leaf_nodes[s, t, d] for s, t, d in model.full_set]) /
              parameters['n_stochastics'] ** parameters['n_stages']))
        )
        model.LCOWP = Param(initialize=lcowp, mutable=False)  # store it
        lcoap.append(lcowp)  # add to the list

    if model.solar:  # solar on:
        lcos = (  # the same for solar
            (parameters['capital_costs']['solar'] * equipment_lives[parameters['replacement_frequencies']['solar'] - 1] +
             (parameters['operating_costs']['solar'] * equipment_lives[0])) /
            ((8760 * equipment_lives[0] / int(model.time.at(-1) + 1) * 0.0036 *
              sum([model.solar_power[s, t, d] * d * model.leaf_nodes[s, t, d] for s, t, d in model.full_set]) /
              parameters['n_stochastics'] ** parameters['n_stages']))
        )
        model.LCOSP = Param(initialize=lcos, mutable=False)  # store it
        lcoap.append(lcos)  # add to the list

    # Calculate average Levelized Cost of Energy (LCOE)
    model.LCAP = Param(initialize=sum(lcoap) / len(lcoap), mutable=False)  # average of the two

    # Unit costs from default.json, used only by h2_plan's cost constraints (replaced in GeoStoch-X):
    # Add cost parameters for various components
    model.vector_storage_unit_capital_cost = Param(  # NH3 tank capital cost
        model.vectors, initialize={
            key: parameters['capital_costs']['vector_storage'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )
    model.vector_storage_unit_operating_cost = Param(  # NH3 tank operating cost
        model.vectors, initialize={
            key: parameters['operating_costs']['vector_storage'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )
    model.vector_production_unit_capital_cost = Param(  # NH3 train capital cost: cost per t/h x train size (power 1 for NH3; 2/3 for LH2 economies of scale)
        model.vectors,
        initialize={
            key: (
                    parameters["capital_costs"]["vector_production"][key]
                    * parameters["vector_production"]["single_train_throughput"][key]
                    ** (2 / 3 if key == "LH2" else 1.0)
            )
            for key, enabled
            in parameters["booleans"]["vector_choice"].items()
            if enabled
        },
        mutable=False,
    )
    model.vector_production_unit_operating_cost = Param(  # NH3 train operating cost, same form
        model.vectors,
        initialize={
            key: (
                    parameters["operating_costs"]["vector_production"][key]
                    * parameters["vector_production"]["single_train_throughput"][key]
                    ** (2 / 3 if key == "LH2" else 1.0)
            )
            for key, enabled
            in parameters["booleans"]["vector_choice"].items()
            if enabled
        },
        mutable=False,
    )
    model.hydrogen_storage_cost_sf = Param(  # H2 storage cost scale factor
        initialize=parameters['hydrogen_storage_cost_sf']
    )
    if not parameters['booleans']['geographical_storage']:  # no underground storage (GeoStoch-X):
        model.hydrogen_storage_unit_capital_cost = Param(  # tank storage costs
            initialize=parameters['capital_costs']['hydrogen_storage'], mutable=False
        )
        model.hydrogen_storage_unit_operating_cost = Param(
            initialize=parameters['operating_costs']['hydrogen_storage'], mutable=False
        )
    else:  # underground storage (not used)
        model.hydrogen_storage_unit_capital_cost = Param(
            initialize=parameters['capital_costs']['geographical_storage'], mutable=False
        )
        model.hydrogen_storage_unit_operating_cost = Param(
            initialize=parameters['operating_costs']['geographical_storage'], mutable=False
        )
    model.fuel_cell_unit_capital_cost = Param(  # fuel cell costs
        initialize=parameters['capital_costs']['fuel_cell'], mutable=False
    )
    model.fuel_cell_unit_operating_cost = Param(
        initialize=parameters['operating_costs']['fuel_cell'], mutable=False
    )
    model.turbine_unit_capital_cost = Param(  # turbine costs
        initialize=parameters['capital_costs']['turbine'], mutable=False
    )
    model.turbine_unit_operating_cost = Param(
        initialize=parameters['operating_costs']['turbine'], mutable=False
    )
    model.solar_unit_capital_cost = Param(  # solar costs
        initialize=parameters['capital_costs']['solar'], mutable=False
    )
    model.solar_unit_operating_cost = Param(
        initialize=parameters['operating_costs']['solar'], mutable=False
    )
    model.compressor_unit_capital_cost = Param(  # compressor costs
        initialize=parameters['capital_costs']['compressor'], mutable=False
    )
    model.compressor_unit_operating_cost = Param(
        initialize=parameters['operating_costs']['compressor'], mutable=False
    )
    model.electrolyser_unit_capital_cost = Param(  # electrolyser costs
        model.electrolysers, initialize={
            key: parameters['capital_costs']['electrolysers'][key]
            for key, value in parameters['booleans']['electrolysers'].items() if value
        }, mutable=False
    )
    model.electrolyser_unit_operating_cost = Param(
        model.electrolysers, initialize={
            key: parameters['operating_costs']['electrolysers'][key]
            for key, value in parameters['booleans']['electrolysers'].items() if value
        }, mutable=False
    )
    model.grid_energy_factor = Param(  # grid electricity price factor (grid off)
        initialize=parameters['grid_energy_factor'], mutable=True
    )

    # Most NH3 trains that may run (GeoStoch-X sets it to nh3_synthesis.max_trains = 5). In h2_plan this is a
    # fixed number, not a design decision; GeoStoch-X adds the integer gx_trains for the trains built.
    # Define the capacity for vector production
    model.capacity_vector_production = Param(
        model.vectors, initialize={
            key: parameters['equipment']['vector_production'][key]
            for key, value in parameters['booleans']['vector_choice'].items() if value
        }, mutable=False
    )
