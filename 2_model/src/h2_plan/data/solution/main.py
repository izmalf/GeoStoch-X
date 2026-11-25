"""
This module takes an instance of the solved model and extracts the results in regards
to the planning.
"""

# NOT RUN BY GEOSTOCH-X (it writes its own report.json in geostochx/solve.py). Original workflow:
# read a solved h2_plan model and list its design and its CAPEX / OPEX by component.
from __future__ import annotations  # allows newer type-hint syntax
from h2_plan.opt import H2Planning  # the model class (for the type hint)
from collections import defaultdict  # dictionary with a default of 0
from typing import Optional  # "may be None" type hint
from pyomo.environ import value  # read numbers from the model
from pathlib import Path  # file paths
import yaml  # write YAML files


class PlanningResults:  # result reader for one solved model
    """
    
    """
    def __init__(self, model: H2Planning):  # model = a solved H2Planning object
        """
        Initialize the PlanningResults object with the given model.

        Args:
            model (H2Planning): The H2Planning model instance.
        """
        self.model = model  # keep it
        self.results = None  # no results yet

    def extract_results(self, targ: Optional[str] = None):  # design summary; also written to a YAML file
        """
        Extracts the results from the model, including ranges for all variables.
        """

        mi = self.model.instance  # the solved Pyomo model

        self._res = {  # design sizes and costs:
            "wind_turbines": mi.capacity_number_turbines.value if mi.wind else 0,  # number of turbines (0 if no wind)
            "solar_capacity": mi.capacity_solar.value if mi.solar else 0,  # solar MW (0 if no solar)
            "hydrogen_storage_capacity": mi.capacity_gH2_storage.value,  # H2 buffer, GJ
            "fuelcell_capacity": mi.capacity_HFC.value,  # fuel cell, GJ/h
            "compression_capacity": mi.compression_capacity.value,  # compressor power, GJ/h
            "compressor_throughput": mi.compressor_throughput.value,  # compressor throughput, t H2/h
            "electrolyser_capacity": sum(mi.capacity_electrolysers[k].value for k in mi.electrolysers),  # electrolyser, GJ/h (all types)
            "conversion_trains_number": (  # number of NH3 trains (the fixed maximum)
                sum(mi.capacity_vector_production[q] for q in mi.vectors)
            ),
            "vector_storage_capacity": (  # NH3 tank size
                sum(mi.capacity_vector_storage_origin[q].value for q in mi.vectors)
            ),
            "capex": mi.CAPEX.value,  # annualised capital cost
            "opex": sum(mi.OPEX[s].value for s in mi.scenario) / len(mi.scenario),  # operating cost averaged over the scenarios
            "vector": mi.vectors.at(1),  # carrier (NH3)
            'renewables': ('both' if mi.wind and mi.solar else 'solar' if mi.solar  # which renewables are on
                           else 'wind' if mi.wind else 'none'),
        }
        if targ is None:  # no folder given:
            targ = Path(__file__).parent.parent.parent / "tmp/yml"  # write to src/h2_plan/tmp/yml
        else:  # folder given:
            targ = Path(targ)  # use it
            
        if not targ.exists():  # make the folder if needed
            targ.mkdir(parents=True, exist_ok=True)
            
        with open(targ / (self.model.filename + '.yml'), "w") as file:  # write <run>.yml
            yaml.dump(self._res, file)

        return self._res  # return the summary

    def capex(self):  # capital cost of each component (same terms as total_capital_expenditure in ineq.py)
        results = {}  # component -> cost
        model = self.model.instance  # the solved model
        # Wind CAPEX
        if value(model.wind):  # wind on:
            wind_capex = (  # turbine cost x turbines x replacement factor
                value(model.turbine_unit_capital_cost)
                * value(model.capacity_number_turbines)
                * value(model.amortisation_turbine)
            )
            results["wind_capex"] = wind_capex  # store
        else:  # no wind:
            results["wind_capex"] = 0.0  # zero
    
        # Solar CAPEX
        if value(model.solar):  # solar on:
            solar_capex = (  # solar cost x MW x factor
                value(model.solar_unit_capital_cost)
                * value(model.capacity_solar)
                * value(model.amortisation_solar)
            )
            results["solar_capex"] = solar_capex  # store
        else:  # no solar:
            results["solar_capex"] = 0.0  # zero
    
        # Fuel cell CAPEX
        fuel_cell_capex = (  # fuel cell cost x size x factor
            value(model.fuel_cell_unit_capital_cost)
            * value(model.capacity_HFC)
            * value(model.amortisation_fuel_cell)
        )
        results["fuel_cell_capex"] = fuel_cell_capex  # store
    
        # Electrolysers CAPEX
        electrolyser_capex = 0.0  # running total for electrolysers
        for k in model.electrolysers:  # each type
            term = (  # cost x size x factor
                value(model.electrolyser_unit_capital_cost[k])
                * value(model.capacity_electrolysers[k])
                * value(model.amortisation_electrolysers[k])
            )
            electrolyser_capex += term  # add it
        results["electrolyser_capex"] = electrolyser_capex  # store
    
        # Compressor CAPEX
        compressor_capex = (  # compressor cost x throughput x factor
            value(model.compressor_throughput)
            * value(model.compressor_unit_capital_cost)
            * value(model.amortisation_compressor)
        )
        results["compressor_capex"] = compressor_capex  # store
    
        # H2 Storage CAPEX
        hydrogen_storage_capex = (  # H2 storage cost per GJ x size x factor x scale factor
            value(model.hydrogen_storage_unit_capital_cost)
            / value(model.hydrogen_LHV)
            * value(model.capacity_gH2_storage)
            * value(model.amortisation_hydrogen_storage)
            * value(model.hydrogen_storage_cost_sf)
        )
        results["hydrogen_storage_capex"] = hydrogen_storage_capex  # store
    
        # Vector Production CAPEX
        vector_production_capex = 0.0  # running total for NH3 trains
        for q in model.vectors:  # each carrier
            term = (  # train cost x number of trains x factor
                value(model.vector_production_unit_capital_cost[q])
                * value(model.capacity_vector_production[q])
                * value(model.amortisation_vector_production[q])
            )
            vector_production_capex += term  # add it
        results["vector_production_capex"] = vector_production_capex  # store
    
        # Vector Storage CAPEX
        vector_storage_capex = 0.0  # running total for the NH3 tank
        for q in model.vectors:  # each carrier
            term = (  # tank size x cost x factor
                value(model.capacity_vector_storage_origin[q])
                * value(model.vector_storage_unit_capital_cost[q])
                * value(model.amortisation_vector_storage[q])
            )
            vector_storage_capex += term  # add it
        results["vector_storage_capex"] = vector_storage_capex  # store
    
        # Total CAPEX
        total = sum(results.values())  # sum of the components
        results["total_CAPEX"] = total  # store
        results["CAPEX_constraint_rhs"] = value(model.CAPEX)  # the CAPEX variable, for comparison
    
        return results  # return them
        
    def opex(self):  # operating cost of each component, averaged over the scenarios
        model = self.model.instance  # the solved model
        
        # Initialize accumulator for each component
        accum = defaultdict(float)  # component -> running total
        count = 0  # number of scenarios counted
    
        for s in model.scenario:  # each scenario
            count += 1  # count it
    
            # Wind
            if value(model.wind):  # wind on:
                accum["wind_opex"] += (  # turbine O&M x turbines x annuity factor
                    value(model.turbine_unit_operating_cost)
                    * value(model.capacity_number_turbines)
                    * value(model.amortisation_plant)
                )
    
            # Solar
            if value(model.solar):  # solar on:
                accum["solar_opex"] += (  # solar O&M x MW x annuity
                    value(model.solar_unit_operating_cost)
                    * value(model.capacity_solar)
                    * value(model.amortisation_plant)
                )
    
            # Fuel Cell
            accum["fuel_cell_opex"] += (  # fuel cell O&M x size x annuity
                value(model.fuel_cell_unit_operating_cost)
                * value(model.capacity_HFC)
                * value(model.amortisation_plant)
            )
    
            # Grid
            if value(model.grid_connection):  # grid connected:
                accum["grid_opex"] += (  # net grid use x price factor x mean power cost x annuity x scale to a year
                    value(model.net_grid[s])
                    * value(model.grid_energy_factor)
                    * value(model.LCAP)
                    * value(model.amortisation_plant)
                    * (8760 / (value(model.end_time_index) + 1))
                )
    
            # Electrolyser
            for k in model.electrolysers:  # each electrolyser type:
                accum["electrolyser_opex"] += (  # O&M x size x annuity
                    value(model.electrolyser_unit_operating_cost[k])
                    * value(model.capacity_electrolysers[k])
                    * value(model.amortisation_plant)
                )
    
            # Compressor
            accum["compressor_opex"] += (  # compressor O&M x throughput x annuity
                value(model.compressor_throughput)
                * value(model.compressor_unit_operating_cost)
                * value(model.amortisation_plant)
            )
    
            # H2 Storage
            accum["hydrogen_storage_opex"] += (  # H2 storage O&M per GJ x size x annuity x scale factor
                value(model.hydrogen_storage_unit_operating_cost)
                / value(model.hydrogen_LHV)
                * value(model.capacity_gH2_storage)
                * value(model.amortisation_plant)
                * value(model.hydrogen_storage_cost_sf)
            )
    
            # Vector production
            for q in model.vectors:  # each carrier:
                accum["vector_production_opex"] += (  # NH3 train O&M x trains x annuity
                    value(model.vector_production_unit_operating_cost[q])
                    * value(model.capacity_vector_production[q])
                    * value(model.amortisation_plant)
                )
    
            # Vector storage
            for q in model.vectors:  # each carrier:
                accum["vector_storage_opex"] += (  # NH3 tank size x O&M x annuity
                    value(model.capacity_vector_storage_origin[q])
                    * value(model.vector_storage_unit_operating_cost[q])
                ) * value(model.amortisation_plant)
    
        # Compute averages
        averaged = {k: v / count for k, v in accum.items()}  # average over the scenarios
        averaged["average_total_OPEX"] = sum(averaged.values())  # plus the total
    
        return averaged  # return them
