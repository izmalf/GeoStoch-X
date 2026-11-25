# USED BY GEOSTOCH-X: geostochx/model.py core_parameters() calls DefaultParams() and copies
# formulation_parameters, then overwrites the values that describe the export hub.
from pathlib import Path  # file paths
import json  # read default.json

class DefaultParams:  # loads h2_plan's default parameter file
    def __init__(self,name = 'default'):  # name of the JSON file (default.json)
        self.path = Path(__file__).resolve().parent / f"{name}.json"  # the file next to this script
        
        with open(self.path, 'r') as f:  # open it
            self.formulation_parameters = json.load(f)  # all parameters as nested dictionaries

        self.formulation_parameters.update({'shipping_regularity': 168,  # hours between ship departures (h2_plan shipping)
                                        'ramping_frequency': 1,  # hours between ramp decisions
                                        'hydrogen_storage_cost_sf': 1,  # scale factor on H2 storage cost
                                        'grid_energy_factor': 2.5})  # grid electricity cost factor (grid is off in GeoStoch-X)
        pass  # does nothing (left in by the original author)
    
        

    def filter_params(self,key):  # pick one value (e.g. low/central/high) everywhere a parameter has options
        """
        Performs a depth search to find the key in the dictionary and picks the value based on the key.
        """
        def recursive_filter(d, key):  # walk through nested dicts and lists
            if isinstance(d, dict):  # a dictionary:
                if key in d:  # it has the wanted key: take that value
                    return d[key]
                return {k: recursive_filter(v, key) for k, v in d.items()}  # otherwise filter each entry
            elif isinstance(d, list):  # a list: filter each item
                return [recursive_filter(item, key) for item in d]
            return d  # a plain value: keep it

        self.formulation_parameters = recursive_filter(self.formulation_parameters, key)  # replace with the filtered version

    def __enter__(self):  # allows "with DefaultParams() as p:" to give the parameter dictionary
        return self.formulation_parameters
    
    def __exit__(self, exc_type, exc_value, traceback):  # nothing to clean up at the end of the "with" block
        pass
