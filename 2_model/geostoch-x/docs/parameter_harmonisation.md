# Parameter Harmonisation

## Electrolyser efficiency

Geo-X:
- efficiency = 0.59
- HHV basis
- H2 HHV = 39.4 kWh/kg

Cameron:
- H2 energy basis = 120 MJ/kg
- approximately LHV basis

GeoStoch-X converts the Geo-X HHV efficiency to the equivalent
Cameron LHV-basis coefficient so that electricity consumption per
kg H2 remains unchanged.

eta_LHV = eta_HHV * LHV / HHV

## Financial assumptions

- discount rate: 6%
- plant lifetime: 20 years

## Installed CAPEX

- wind: EUR 1,580,000/MW
- solar: EUR 1,470,000/MW
- electrolyser: EUR 1,250,000/MW
- gaseous H2 storage: EUR 21,700/MWh-H2
- compressor: USD 9.8 M per t-H2/h of throughput (StochasticModel), 15-year life
- NH3 synthesis incl. ASU: USD 770 per t-NH3/yr (IEA GHR 2025 midpoint)

## Fixed O&M per year (Geo-X has none)

- wind: EUR 39,768/MW (NREL, USD 43/kW)
- solar: EUR 9,500/MW (Danish Energy Agency)
- electrolyser: 3% of CAPEX (IEA GHR 2025)
- gaseous H2 storage: 4% of CAPEX (StochasticModel ratio)
- NH3 synthesis: 2.9% of CAPEX (IEA GHR 2025)

## Electrolyser stack

- replacement fraction: 20%
- stack lifetime: 80,000 active operating hours
