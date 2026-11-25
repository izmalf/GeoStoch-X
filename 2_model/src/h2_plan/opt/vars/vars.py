"""
This code defines the variables used in the optimization model.
"""
# USED BY GEOSTOCH-X: every variable here is created for each site. Units: energy flows in GJ/h,
# stores in GJ (H2) or tonnes (NH3). Index sets: full_set = every (node, hour, 1);
# vector_param_set = every NH3-train decision (one per hour here); scenario = leaf paths.
# Variables GeoStoch-X fixes at 0: energy_vector_consumption_flux, vector_storage_origin,
# capacity_vector_storage_origin, number_ships_*, energy_grid, net_grid, CAPEX, OPEX, Y, Z.
from pyomo.environ import NonNegativeIntegers, NonNegativeReals, Var, Reals  # variable types


def generate_variables(model):  # add all decision variables to the model
    # Starting with all energy-related variables
    if model.grid_wheel:  # grid wheeling switched on (off in GeoStoch-X)
        model.energy_wheeled = Var(model.full_set, within=Reals)  # power wheeled through the grid, GJ/h
    model.energy_curtailed = Var(model.full_set, within=NonNegativeReals)  # wind/solar power thrown away, GJ/h
    model.energy_electrolysers = Var(  # electricity into each electrolyser type, GJ/h
        model.full_set, model.electrolysers, within=NonNegativeReals
    )
    model.energy_gH2_flux = Var(model.full_set, within=NonNegativeReals)  # hydrogen made by the electrolysers, GJ/h (LHV)
    model.energy_penalty_vector_production = Var(  # electricity used by the NH3 trains, GJ/h
        model.vector_param_set, model.vectors, within=NonNegativeReals
    )
    model.energy_vector_production_flux = Var(  # NH3 made, as energy, GJ/h (/ 18.8 GJ/t = t/h)
        model.vector_param_set, model.vectors, within=NonNegativeReals
    )
    model.energy_vector_consumption_flux = Var(  # NH3 cracked back to hydrogen, GJ/h (fixed at 0 in GeoStoch-X)
        model.vector_param_set, model.vectors, within=NonNegativeReals
    )

    # Adding compression and GH2 balance variables
    model.energy_compression = Var(model.full_set, within=NonNegativeReals)  # electricity used by the compressor, GJ/h
    model.energy_gh2_use = Var(  # hydrogen sent straight from the electrolyser to the NH3 trains, GJ/h
        model.full_set, model.vectors, within=NonNegativeReals
    )
    model.energy_gh2_rem = Var(  # hydrogen taken from the buffer for the NH3 trains, GJ/h
        model.full_set, model.vectors, within=NonNegativeReals
    )
    model.energy_gh2_in_store = Var(model.full_set, within=NonNegativeReals)  # hydrogen put into the buffer, GJ/h
    model.energy_grid = Var(model.full_set, within=NonNegativeReals)  # grid electricity, GJ/h (fixed at 0: off-grid)

    # Generating accumulation-related variables
    model.gh2_storage = Var(model.full_set, within=NonNegativeReals)  # hydrogen in the buffer, GJ
    model.vector_storage_origin = Var(  # h2_plan's NH3 tank level (fixed at 0; GeoStoch-X uses gx_nh3_t)
        model.full_set, model.vectors, within=NonNegativeReals
    )

    # Generating equipment size-related variables
    model.number_active_trains = Var(  # NH3 trains running in each hour (whole number)
        model.vector_param_set, model.vectors, within=NonNegativeIntegers
    )

    # Generating shipping scheduling-related variables
    model.number_ships_start_charging = Var(  # h2_plan ships starting to load (fixed at 0)
        model.shipping_param_set, model.vectors, within=NonNegativeIntegers
    )
    model.number_ships_charging = Var(  # h2_plan ships loading (fixed at 0)
        model.full_set, model.vectors, within=NonNegativeReals
    )

    model.energy_HFC = Var(model.full_set, within=NonNegativeReals)  # electricity from the fuel cell, GJ/h
    model.energy_HFC_flux = Var(model.full_set, within=NonNegativeReals)  # hydrogen burned in the fuel cell, GJ/h

    # Generating capacity variables
    model.compression_capacity = Var(within=NonNegativeReals)   # peak compressor power, GJ/h
    model.compressor_throughput = Var(within=NonNegativeReals)  # peak H2 compressed, t/h
    model.capacity_HFC = Var(within=NonNegativeReals)  # fuel cell size, GJ/h of electricity
    model.capacity_gH2_storage = Var(within=NonNegativeReals)  # H2 buffer size, GJ
    model.capacity_solar = Var(within=NonNegativeReals)  # solar capacity, MW
    model.capacity_vector_storage_origin = Var(  # h2_plan's NH3 tank size (fixed at 0; GeoStoch-X uses gx_tank_t)
        model.vectors, within=NonNegativeReals
    )
    model.capacity_electrolysers = Var(  # electrolyser size per type, GJ/h of electricity
        model.electrolysers, within=NonNegativeReals
    )
    model.capacity_number_turbines = Var(within=NonNegativeReals)  # number of 4 MW turbines (continuous, not whole)
    model.net_grid = Var(model.scenario, within=NonNegativeReals)  # net grid use per scenario (fixed at 0)
    model.CAPEX = Var(within=NonNegativeReals)  # h2_plan's annualised capital cost (fixed at 0; replaced)
    model.OPEX = Var(model.scenario, within=NonNegativeReals)  # h2_plan's operating cost per scenario (fixed at 0)
    model.Z = Var(within=Reals)  # h2_plan's objective value: levelised cost (fixed at 0)
    model.Y = Var(within=Reals)  # h2_plan's annual hydrogen output (fixed at 0)
