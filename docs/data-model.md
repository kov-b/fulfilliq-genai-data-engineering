# Synthetic data model

All tables are synthetic. Grains:

| Table | Grain |
|---|---|
| fact_machine_event | machine event |
| fact_fulfillment_flow | facility/day/carrier package flow |
| fact_packaging_quality | inspection |
| fact_returns | returned package aggregate |
| fact_pipeline_run | dataset run |
| dims | facility, line, machine, product, calendar |

OEE = availability × performance × quality from `v_line_oee_daily`.
