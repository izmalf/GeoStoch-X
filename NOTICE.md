# Attribution, Licensing and Data Provenance

GeoStoch-X builds upon existing open-source modelling frameworks, computational tools and geospatial datasets.

This document identifies the origins, licences and use of these components, distinguishing inherited software from the original contributions developed for GeoStoch-X.

## 1. Software and Model Attribution

| Component | Origin and version | Licence | Use in GeoStoch-X |
|---|---|---|---|
| `2_model/src/h2_plan` | [StochasticModel](https://github.com/cja119/stochasticmodel), Cameron Aldren, commit `ef041f0`, [DOI: 10.5281/zenodo.14678255](https://doi.org/10.5281/zenodo.14678255) | MIT (as indicated in the original README) | Modified copy; changes documented in `2_model/patches/h2_plan.patch` |
| PyStochOpt | [PyStochOpt](https://github.com/cja119/PyStochOpt), Cameron Aldren, commit `7988b5f` | MIT | Installed as an unmodified dependency |
| Geo-X | [Geo-X](https://github.com/ClimateCompatibleGrowth/Geo-X), commit `ca25b40` | MIT | Source code not copied; patch, Chile input files and one result file included |
| Geo-X-data-prep | [Geo-X-data-prep](https://github.com/ClimateCompatibleGrowth/Geo-X-data-prep), commit `1c0fb9d` | MIT | Source code not copied; patch and Chile-specific settings included |
| `2_model/geostoch-x` and associated scripts | Izmal Farroukh and Zhongyi Ho | MIT | Original GeoStoch-X implementation |

## 2. Data Sources and Attribution

| Data component | Source | Licence | Use in GeoStoch-X |
|---|---|---|---|
| Weather profiles of two sites | ERA5, Copernicus Climate Change Service, processed using atlite | Copernicus licence | Derived renewable generation profiles |
| Distances and land-based capacity limits | OpenStreetMap, Copernicus land cover, Natural Earth and Marine Regions, processed through Geo-X-data-prep | Respective source licences; OpenStreetMap data is licensed under ODbL | Derived geospatial parameters |

### Copernicus Attribution

Generated using Copernicus Climate Change Service information. Neither the European Commission nor ECMWF is responsible for any use of this information.

### OpenStreetMap Attribution

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

## 3. Model Modifications

Modifications to the parent modelling frameworks are documented in:

- [Model changes and methodological rationale](2_model/geostoch-x/docs/model_changes.md)
- [StochasticModel patches](2_model/patches)
- [Geo-X preprocessing patches](1_preprocessing/patches)
- [Parameter sources and references](2_model/geostoch-x/docs/references.md)

## 4. Citation and Acknowledgements

Users of GeoStoch-X should cite this work alongside the relevant parent models and methodological references listed in the [README](README.md).

The original authors and data providers retain their respective copyright and licensing rights.
