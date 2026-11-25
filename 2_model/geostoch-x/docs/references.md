# References and parameter sources

Every number in `config/geostoch_x.yaml`, plus the StochasticModel defaults that GeoStoch-X
still uses, with its source. Status:

- **cited**: a source states the value
- **supported**: sources give a range that includes the value
- **inherited**: taken from Geo-X or StochasticModel, which give no source (or one I could not verify)
- **assumption**: a modelling choice; say so in the report

All items marked *check* earlier were checked on 17 Nov 2026 (see the notes at each entry).
Two remain open: the study behind the BNamericas article [26], and the Siemens figure is
from a press-release reprint [30].

## 1. Parameter table

### Finance and weather

| Parameter | Value | Source | Status |
|---|---|---|---|
| Discount rate (plant and infrastructure) | 6% | Geo-X Chile `country_parameters.xlsx` [1] | inherited |
| Plant lifetime | 20 y | Geo-X Chile [1] | inherited |
| Infrastructure (line) lifetime | 50 y | Geo-X Chile [1] | inherited |
| USD per EUR, 2023 | 1.0813 | ECB euro reference rate, 2023 annual average [20] | cited |
| Weather | ERA5 hourly, via atlite (Geo-X method) | [4], [5] | cited |
| Hexagons | H3 resolution used by Geo-X | [1], [7] | cited |

### Wind, solar and land

| Parameter | Value | Source | Status |
|---|---|---|---|
| Wind CAPEX | EUR 1.58 M/MW | Allington et al. 2022, via Geo-X [14] | cited |
| Wind fixed O&M | USD 43/kW-yr (EUR 39,768/MW-yr) | NREL 2019 Cost of Wind Energy Review, land-based representative project (2019 USD) [18] | cited |
| Turbine size | 4 MW per placement | Geo-X `gen_capacity` [1] | inherited |
| Turbine spacing | 10 x 5 rotor radii (1,500 x 750 m) | Geo-X-data-prep, GLAES `distributeItems` [6], [33] | inherited |
| Wind electrical efficiency | 0.97 (3% transformer loss) | StochasticModel default, "assumed" [3] | inherited |
| Solar CAPEX | EUR 1.47 M/MW | Allington et al. 2022, via Geo-X [14] | cited |
| Solar fixed O&M | EUR 9,500/MW-yr | Danish Energy Agency, Cost of New Entry for Denmark (2024), Table 1, utility-scale PV, 2030 values at 2023 prices [19] | cited |
| Solar placement | 1 MW per point, 440 m spacing | Geo-X-data-prep [33] | inherited |
| Land exclusions | coast 250 m, wetland, built-up, water; cropland for PV; slope optional; **no protected areas** | Geo-X-data-prep `prep_before_spider.py` [33], GLAES [6] | inherited (limitation) |

### Electrolysis, hydrogen and fuel cell

| Parameter | Value | Source | Status |
|---|---|---|---|
| Electrolyser CAPEX | EUR 1.25 M/MW | Müller et al. 2023, via Geo-X [15] | cited |
| Electrolyser efficiency | 0.59 MWh H2 (HHV) / MWh el | IRENA 2020 (Taibi et al.), via Geo-X [16] | cited |
| H2 HHV | 39.4 kWh/kg | physical constant (≈141.8 MJ/kg) | cited |
| H2 LHV | 120 GJ/t | physical constant (≈119.96 MJ/kg) | cited |
| Electrolyser fixed O&M | 3% of CAPEX/yr | IEA GHR 2025 assumptions annex, p. 6, water electrolysis "Annual OPEX 3.0%" [17] | cited |
| Stack replacement | 20% of CAPEX per 80,000 full-load h | Geo-X `storage_units.csv` meta row [1] (no source given). IEA GHR 2025 uses 50,000 h (up to 95,000 h) [17] | inherited |
| H2 storage CAPEX | EUR 21,700/MWh | Müller et al. 2023, via Geo-X [15] | cited |
| H2 storage fixed O&M | 4% of CAPEX | StochasticModel ratio (0.02/0.5; CAPEX "USDOE value") [3] | inherited |
| Compressor CAPEX / O&M | USD 9.8 M and 0.196 M per t-H2/h | StochasticModel default (no source) [3] | inherited |
| Compressor lifetime | 15 y | StochasticModel; Geo-X also uses 15 y (Cerniauskas 2021) [1] | inherited / cited |
| Fuel cell CAPEX | USD 0.233 M per GJ/h | StochasticModel, cites doi:10.1039/d0ee01707h [3] *DOI did not resolve in search* | inherited |
| Fuel cell O&M | 4% of CAPEX | StochasticModel default [3] | inherited |
| Fuel cell efficiency | 0.6 (LHV) | StochasticModel default, range 0.5–0.7 "assumed" [3] | inherited |
| Fuel cell lifetime | 10 y | StochasticModel default [3] | inherited |

### Ammonia synthesis and storage

| Parameter | Value | Source | Status |
|---|---|---|---|
| NH3 synthesis CAPEX incl. ASU | USD 770 per t-NH3/yr (range 560–980) | IEA GHR 2025 assumptions annex, p. 7, Haber-Bosch using electrolytic H2 [17]. IEA also gives 0.6 MWh/t NH3 electricity and a 25 y lifetime (we use 20 y) | cited |
| NH3 synthesis O&M | 2.9% of CAPEX | IEA GHR 2025 [17] | cited |
| NH3 train size | 114 t-NH3/h | StochasticModel default (no source) [3] | inherited |
| Max trains | 5 | assumption | assumption |
| Minimum train load | 40% (range 25–75%) | StochasticModel central value [3]; literature: about 27% for a flexible design [22], 70% for a conventional loop and 5–10% claimed for flexible designs [23]; turndown matters most for storage [25] | supported |
| Ramp limits | +10%/h, −25%/h | StochasticModel, cites "Hatton et al." [3] *not found* | inherited |
| Synthesis energy | 1.826 GJ/t variable + 40% fixed penalty | StochasticModel default (no source) [3] | inherited |
| NH3 fugitive efficiency | 0.95 | StochasticModel, "high fugitive loss through purge" [3] | inherited |
| Trains always on (no shutdown) | yes | assumption; minimum down time 48 h if shutdown allowed, assumption | assumption |
| NH3 storage CAPEX / O&M | USD 1.3 M / 0.052 M per kt | StochasticModel, cites doi:10.1016/j.ijhydene.2018.06.121 [3] *DOI did not resolve in search* | inherited |
| Max tank | 200 kt | assumption | assumption |

### Ports and shipping

| Parameter | Value | Source | Status |
|---|---|---|---|
| Ports | Mejillones, Quintero (Oxiquim), Coronel (Oxiquim), Punta Arenas / Cabo Negro | terminals with ammonia or methanol transfer authorisation, BNamericas [26]; one per coastal area. Quintero = Oxiquim Valparaíso region (our inference) | cited |
| Terminal investment | USD 90 M per berth (±50%), naturally sheltered port archetype | IEA GHR 2025 assumptions annex, p. 9: naturally sheltered jetty port USD 90 M (quay wall 170, open coast 190–1,100), ±50%, for a ~60,000 DWT tanker [17] | cited |
| Terminal scope (what the USD 90 M covers) | berthing (jetties, mooring piles, quay walls), superstructure (loading arms, manifolds, pipelines), dredging, land preparation, breakwater where needed; **no storage tanks**, no operating cost | IEA GHR 2025 assumptions annex, p. 9 notes [17]. Loading is by pipeline and loading arms to a tanker alongside the jetty | cited |
| Loading rate | 2,083 t/h per berth (50 kt in 24 h) | ammonia carriers load at 1,814 t/h (MGC, 23 kt) and 2,730 t/h (LGC, 40 kt) [45, Table 8.7] | supported |
| Per-tonne loading (handling) cost | 0 in the base; 1.68 USD/t sensitivity (tag `handling`) | handling charge of 1.68 USD/t for loading/unloading ammonia from a transport mode, apart from pipelines [45, p. 11 of the chapter PDF], citing the UNIDO Fertilizer Manual [46] (2010-era USD) | cited (sensitivity) |
| Per-call port charges | not included | port fees split into fixed (pilotage, berthing, waste disposal) and variable (days berthed, security) [45]; no sourced value for Chilean ammonia exports found | gap |
| Per-tonne NH3 synthesis O&M | 0 in the base; 0.10 EUR/t option (`nh3_synthesis.variable_om_eur_per_t`) | variable O&M 0.10 EUR/t NH3 (range 0.05–0.20, 2015 EUR), catalyst replacement and miscellaneous consumables; fixed O&M 3% of CAPEX [47, p. 328–329] | cited (option); effect about EUR 0.0006/kg H2 |
| Wind O&M split into fixed and per-MWh | all fixed in the base (NREL, 39,768 EUR/MW/yr); DEA split as an option (`wind.variable_om_eur_per_mwh`) | onshore wind fixed O&M 19,676 EUR/MW/yr plus variable O&M 2.5 EUR/MWh, 2023 prices [48, p. 209–210] | cited (option) |
| Electrolyser variable O&M | not included apart from stack replacement (per MWh) and water (per kg H2) | variable O&M not explicitly quantified; stack replacement excluded from the fixed O&M %; electricity and water not in OPEX [49, p. 50, 63] | consistent |
| Terminal O&M | 3%/yr | assumption (matches electrolyser O&M share) | assumption |
| Cargo per ship | 50,000 t | large ammonia cargoes 40–60 kt [27]; MOL VLAC about 58 kt [28]; ~85% of the IEA ~60,000 DWT berth design ship [17] | supported |
| Call interval | 1 per week (168 h) | assumption (matches tree stage) | assumption |
| Loading window | 24 h | assumption | assumption |
| Max berths | 3 | assumption | assumption |
| Loading loss | 0.5% | assumption | assumption |
| Line-loss value for port choice | EUR 30/MWh | assumption | assumption |

### Transmission

| Parameter | Value | Source | Status |
|---|---|---|---|
| Line CAPEX / O&M | EUR 1.1 M/km, EUR 30/km-yr per circuit | Geo-X Chile `technology_parameters.xlsx` "Grid" [1] (no source given) | inherited |
| Route factor | 1.25 | PyPSA-Eur default `length_factor` [29]; measured median 1.15 for ~1,950 Korean circuits [34] | cited |
| Line loss | 5% per 1,000 km (max 20%) | ±800 kV HVDC: ~2% per 1,000 km plus <1.5% for both converters [30]; 5% is cautious | supported |
| Circuit capacity | 4 GW | one ±800 kV UHVDC bipole, Belo Monte (Xingu–Estreito, 4 GW, ~2,076 km) [31]; Chile's Kimal–Lo Aguirre is 3 GW, ±600 kV [32] | supported |
| Max circuits | 4 | assumption | assumption |

### Water

| Parameter | Value | Source | Status |
|---|---|---|---|
| Water cost | EUR 0.027/kg H2 | Geo-X Chile "lowest water cost" (21 L/kg; Geo-X water sources: US DOE 2016, Patterson et al. 2019, Zhou & Tol 2005) [1] | inherited |

### Method settings (no source needed; state as choices)

Tree 3 x 3 x 3 weeks of 168 h, Ward clustering on three features, 72 h calm window, worst week at
p = 1/52, Dinkelbach tolerance EUR 0.001/kg, MIP gap 0.1%, 30 min per sub-problem, 4 h per site.
Methods: Ward [8], Dinkelbach [9], VSS and EVPI [10], [11], Spearman [12], Pyomo and Gurobi [13].

## 2. Reference list

**Models and data**

1. Sanchez-Lopez, M., Naqvi, S., Leonard, A., Schirren, L., Hirmer, S. (2026). Geo-X: Generalised geospatial software for production of green commodities. *SoftwareX* 34, 102712. https://doi.org/10.1016/j.softx.2026.102712 (code: https://github.com/ClimateCompatibleGrowth/Geo-X)
2. Halloran, C., Leonard, A., Salmon, N., Müller, L., Hirmer, S. (2024). GeoH2 model: Geospatial cost optimization of green hydrogen production including storage and transportation. *MethodsX* 12, 102660. https://doi.org/10.1016/j.mex.2024.102660
3. StochasticModel (Chile–Rotterdam hydrogen supply chain model) and PyStochOpt, Imperial College London. https://github.com/cja119/ChileRotterdamSupplyModel; parameter sources in `PreOptimisationDataStore/DefaultParameters.py`
4. Hersbach, H. et al. (2020). The ERA5 global reanalysis. *Q. J. R. Meteorol. Soc.* 146, 1999–2049. https://doi.org/10.1002/qj.3803
5. Hofmann, F., Hampp, J., Neumann, F., Brown, T., Hörsch, J. (2021). atlite: A lightweight Python package for calculating renewable power potentials and time series. *J. Open Source Softw.* 6(62), 3294. https://doi.org/10.21105/joss.03294
6. Ryberg, D.S., Robinius, M., Stolten, D. (2018). Evaluating land eligibility constraints of renewable energy sources in Europe. *Energies* 11(5), 1246. https://doi.org/10.3390/en11051246 (GLAES)
7. Uber Technologies. H3: a hexagonal hierarchical geospatial indexing system. https://h3geo.org

**Methods**

8. Ward, J.H. (1963). Hierarchical grouping to optimize an objective function. *J. Am. Stat. Assoc.* 58(301), 236–244. https://doi.org/10.1080/01621459.1963.10500845
9. Dinkelbach, W. (1967). On nonlinear fractional programming. *Management Science* 13(7), 492–498. https://doi.org/10.1287/mnsc.13.7.492
10. Birge, J.R. (1982). The value of the stochastic solution in stochastic linear programs with fixed recourse. *Math. Programming* 24, 314–325. https://doi.org/10.1007/BF01585113
11. Birge, J.R., Louveaux, F. (2011). *Introduction to Stochastic Programming*, 2nd ed. Springer. https://doi.org/10.1007/978-1-4614-0237-4
12. Spearman, C. (1904). The proof and measurement of association between two things. *Am. J. Psychol.* 15(1), 72–101. https://doi.org/10.2307/1412159
13. Bynum, M.L. et al. (2021). *Pyomo – Optimization Modeling in Python*, 3rd ed. Springer; Gurobi Optimization, LLC. Gurobi Optimizer Reference Manual. https://www.gurobi.com

**Costs and technology**

14. Allington, L. et al. (2022). Selected 'Starter kit' energy system modelling data for selected countries in Africa, East Asia, and South America (#CCG, 2021). *Data in Brief* 42, 108021. https://doi.org/10.1016/j.dib.2022.108021
15. Müller, L.A., Leonard, A., Trotter, P.A., Hirmer, S. (2023). Green hydrogen production and use in low- and middle-income countries: a least-cost geospatial modelling approach applied to Kenya. *Applied Energy* 343, 121219. https://doi.org/10.1016/j.apenergy.2023.121219
16. IRENA (Taibi, E. et al.) (2020). *Green Hydrogen Cost Reduction: Scaling up Electrolysers to Meet the 1.5 °C Climate Goal*. https://www.irena.org/publications/2020/Dec/Green-hydrogen-cost-reduction
17. IEA (2025). *Global Hydrogen Review 2025 – Assumptions Annex*. https://iea.blob.core.windows.net/assets/15673ab3-a86a-4434-bff4-490bb42d3563/GlobalHydrogenReview2025AssumptionsAnnex.pdf
18. Stehly, T., Beiter, P., Duffy, P. (2020). *2019 Cost of Wind Energy Review*. NREL/TP-5000-78471. https://doi.org/10.2172/1756710 — land-based O&M: survey range USD 33–59/kW/yr, "average across respondents was ~$43/kW/yr and is assumed to be the all-in levelized OpEx" (O&M section, p. 29 of the PDF). Checked.
19. Danish Energy Agency (2024). *Determining the Cost of New Entry (CONE) for Denmark*, December 2024, Table 1 "Possible technologies and cost information for 2030, price level 2023": PV utility scale, investment 0.38 M€/MW, fixed O&M 9,500 €/MWy (based on the DEA technology catalogues, https://ens.dk/technologydata). https://ens.dk/media/6428/download. Checked. Note: the value is for 2030, not 2023.
20. European Central Bank. Euro foreign exchange reference rates, USD, 2023 annual average. https://data.ecb.europa.eu

**Ammonia synthesis flexibility**

22. Cheema, I.I., Krewer, U. (2018). Operating envelope of Haber–Bosch process design for power-to-ammonia. *RSC Advances* 8, 34926–34936. https://doi.org/10.1039/C8RA06821F — abstract: up to 73% reduction and 24% enhancement of ammonia production. Checked (abstract; open access).
23. Rouwenhorst, K. (2023). Flexible ammonia synthesis: shifting the narrative around hydrogen storage. Ammonia Energy Association, 27 April 2023. https://ammoniaenergy.org/articles/flexible-ammonia-synthesis-shifting-the-narrative-around-hydrogen-storage (Casale 70–110% conventional, ~10% flexible; Topsoe 5%)
24. Armijo, J., Philibert, C. (2020). Flexible production of green hydrogen and ammonia from variable solar and wind energy: case study of Chile and Argentina. *Int. J. Hydrogen Energy* 45, 1541–1558. https://doi.org/10.1016/j.ijhydene.2019.11.028
25. Tully, Z. et al. (2025). Hydrogen storage minimisation under industrial flexibility constraints: a techno-economic analysis of off-grid green ammonia production. *Int. J. Hydrogen Energy* 111, 12–21. https://doi.org/10.1016/j.ijhydene.2025.02.109 (NREL/JA-5000-89569). Finding: turndown matters far more than ramping for storage. Checked; full author list not confirmed.

**Ports and shipping**

26. BNamericas. Chile's green hydrogen push: study identifies importing logistics gaps. https://bnamericas.com/en/features/chiles-green-hydrogen-push-study-identifies-importing-logistics-gaps — six terminals authorised for ammonia or methanol transfer (Puerto Mejillones and Enaex: ammonia; Oxiquim in Antofagasta, Valparaíso and Biobío: methanol; Cabo Negro: methanol). *Open:* the underlying study is not named in what I could access; a likely candidate is GIZ & Subiabre & Sánchez Ingenieros, *Estudio de cuantificación de la capacidad de infraestructura portuaria chilena para proyectos de hidrógeno* (Team Europe RH2), unconfirmed.
27. Argus Media (2024). Lack of infrastructure to hamper VLAC development. https://www.argusmedia.com/en/news-and-insights/latest-market-news/2567075-lack-of-infrastructure-to-hamper-vlac-development
28. ICIS (2021). Japan's MOL places order for world's largest ammonia tankers. https://icis.com/explore/resources/news/2021/08/10/10672554/japan-s-mol-places-order-for-world-s-largest-ammonia-tankers

**Transmission**

29. Hörsch, J., Hofmann, F., Schlachtberger, D., Brown, T. (2018). PyPSA-Eur: An open optimisation model of the European transmission system. *Energy Strategy Reviews* 22, 207–215. https://doi.org/10.1016/j.esr.2018.08.012 (`lines: length_factor: 1.25`)
30. Siemens Energy (2010). First 800-kV high-voltage direct-current link in China now fully operational. Press release, 3 Sep 2010 (reprinted by T&D World: https://www.tdworld.com/overhead-transmission/article/20960842/first-800-kv-high-voltage-direct-current-link-in-china-now-fully-operational): Yunnan–Guangdong, 5,000 MW, "losses are as low as around two percent per 1000 kilometers, plus less than 1.5 percent losses for both converter stations". Checked via reprints.
31. Xingu–Estreito HVDC transmission line (Belo Monte), ±800 kV, 4,000 MW per bipole. ABB: https://new.abb.com/news/detail/534/abb-wins-75-million-power-order-for-hvdc-link-in-brazil
32. Kimal–Lo Aguirre HVDC, ±600 kV, 3,000 MW, ~1,340 km, Chile. https://switchgear-magazine.com/news/technology/chile-starts-3-gw-hvdc-power-line/
34. GIST Korea Test System (2026). arXiv:2606.12791 (median route/straight-line ratio 1.15). https://arxiv.org/pdf/2606.12791

**Land**

33. Geo-X-data-prep: land exclusions (GLAES) and hexagon preparation. https://github.com/ClimateCompatibleGrowth/Geo-X-data-prep (`prep_before_spider.py`)
35. UNEP-WCMC & IUCN. World Database on Protected Areas (WDPA), Protected Planet. https://www.protectedplanet.net (for the protected-area extension)

**Supply-chain choices** (why the hub makes H2 at the port from transmitted power, uses onshore wind and solar, ships ammonia and uses existing ports). No single source supports all four together; each choice has its own support. All entries [36]–[44] were checked on 19 Nov 2026; only the DOI of [39] is not confirmed.

36. Ben, R., Gielen, D., Jenkin, T. (2025). Shared Infrastructure for Clean Hydrogen. World Bank Live Wire 2025/145 (Energy & Extractives Global Practice), August 2025. http://hdl.handle.net/10986/43672 ; https://documents1.worldbank.org/curated/en/099959509032532569/pdf/IDU-b4fc1b4f-930e-40ca-9dfe-b6edb9c67c0f.pdf: states the siting choice directly (electrolysis near the port fed by transmission, or near the renewables with an H2 pipeline to an ammonia plant at the port); Chile case study: hubs in Antofagasta (solar) and Magallanes (significant onshore wind), hub locations chosen around existing infrastructure such as ports (LBST 2022). Checked 19 Nov 2026.
37. IRENA (2022). Global hydrogen trade to meet the 1.5°C climate goal: Part II – Technology review of hydrogen carriers. https://www.irena.org/Publications/2022/Apr/Global-hydrogen-trade-Part-II: compares pipelines with shipped ammonia, LH2 and LOHC; shipped hydrogen expected to be mainly ammonia.
38. IRENA (2022). Global hydrogen trade to meet the 1.5°C climate goal: Part III – Green hydrogen cost and potential. https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2022/May/IRENA_Global_Hydrogen_Trade_Costs_2022.pdf (Chile's onshore wind and solar resource).
39. Schuler, J., Ardone, A., Fichtner, W. (2024). A review of shipping cost projections for hydrogen-based energy carriers. *International Journal of Hydrogen Energy* 49 (Part B), 1497–1508. https://www.h2knowledgecentre.com/content/journal6312: ammonia shipping cost projections agree across studies; LH2, LOHC (and methanol, FT fuels, methane) differ, mainly through ship speed, lifetime and CAPEX. Authors, title, volume and pages checked 19 Nov 2026; DOI not confirmed.
40. KAPSARC (2024). The economics of offshore wind-based hydrogen production in Saudi Arabia. https://www.kapsarc.org/our-offerings/publications/the-economics-of-offshore-wind-based-hydrogen-production-in-saudi-arabia: offshore LCOH above onshore, driven by offshore CAPEX.
41. Singlitico, A., Østergaard, J., Chatzivasileiadis, S. (2021). Onshore, offshore or in-turbine electrolysis? Techno-economic overview of alternative integration designs for green hydrogen production into offshore wind power hubs. *Renewable and Sustainable Energy Transition* 1, 100005. https://doi.org/10.1016/j.rset.2021.100005 (preprint arXiv:2104.04151) https://arxiv.org/pdf/2104.04151: compares electrolysis onshore (power cabled to shore), offshore (H2 piped) and in-turbine. Checked 19 Nov 2026.
42. Saborit, E. et al., incl. Martínez Fondón and Abánades (2023). Alternatives for transport, storage in port and bunkering systems for offshore energy to green hydrogen. *Energies* 16(22), 7467. https://doi.org/10.3390/en16227467 ; https://doaj.org/article/91905782da85448d944cfe4e2f685c78: cables best for low capacity (100 GWh/yr); pipelines competitive only above ~750 km at TWh/yr scale. Checked 19 Nov 2026 (abstract; full text not read).
43. Leiva-Illanes, R., Amador, G., Herrera, C. (2025). Integration of non-conventional renewable energy sources into an off-grid system for the generation of green electricity and hydrogen. SWC 2025 / ISES Conference Proceedings. https://proceedings.ises.org/conference/swc2025/papers/swc2025-0186-Leiva-Illanes.pdf: Atacama PV+wind+battery lowest LCOH (7.78 USD/kg); in Magallanes abundant wind favours wind+battery. Small-scale (100 kW turbine) study: supports wind-led designs in Magallanes, not onshore vs offshore. Checked 19 Nov 2026.
44. Hydrogen Europe (2023). Clean Ammonia in the Future Energy System. https://hydrogeneurope.eu/wp-content/uploads/2023/03/2023.03_H2Europe_Clean_Ammonia_Report_DIGITAL_FINAL.pdf: ammonia as an established, shippable hydrogen carrier.

How to cite each choice: port-side electrolysis with power lines [36, 41, 42] (a recognised design; note that Geo-X itself produces at the hexagon and moves the product by road or pipeline [1], so this is a GeoStoch-X change); onshore rather than offshore [36, 38, 40, 43]; ammonia as the carrier [37, 39, 44] (mature and lower-risk rather than proven cheapest: some studies favour LH2); existing authorised ports [26] as a scope choice, backed by the port-cost sensitivity (LCOH ±€0.03/kg, Spearman ≥ 0.999).

**Ammonia terminal operations**

45. Nayak-Luke, R.M., Forbes, C., Cesaro, Z., Bañares-Alcántara, R., Rouwenhorst, K.H.R. (2021). Techno-economic aspects of production, storage and distribution of ammonia. Chapter 8 in *Techno-Economic Challenges of Green Ammonia as an Energy Vector*, Elsevier/Academic Press. https://doi.org/10.1016/B978-0-12-820560-0.00008-4 (open copy: https://ris.utwente.nl/ws/portalfiles/portal/276441421/3_s2.0_B9780128205600000084_main.pdf): handling charge 1.68 USD/t; Table 8.7 gas-carrier load rates; export storage 25–50% larger than the ship; terminal storage capex ~50% above plant storage. Checked 21 Nov 2026.
46. UN Industrial Development Organization (2010). *Fertilizer Manual*, 3rd ed. Springer, as cited by [45]: the source of the handling charge and storage operating costs in [45]; not read directly.

**Variable (per-output) O&M**

47. Danish Energy Agency and Energinet. Technology Data – Renewable fuels, version 0012 (chapter 103 Green Ammonia, unit adjustment 06/2023). https://ens.dk/media/4255/download : green ammonia plant (hydrogen to ammonia, excl. electrolyser and ASU) data sheet, p. 328–329. Read 22 Nov 2026.
48. Danish Energy Agency and Energinet. Technology Data – Generation of Electricity and District Heating, version 0017 (chapter 20 Wind turbines onshore). https://ens.dk/media/6571/download : 2023-price O&M, p. 209–210. Read 22 Nov 2026.
49. Danish Energy Agency and Energinet. Technology Data – Renewable fuels, version 0015 (electrolysis chapter). https://ens.dk/media/7823/download : AEC/PEMEC OPEX as % of investment, variable O&M not quantified, stack replacement excluded, p. 50–51, 63. Read 22 Nov 2026.

Number 21 is unused (the StochasticModel defaults are covered by [3]).
