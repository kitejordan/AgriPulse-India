# Reference data

## upag_apy.csv.gz

Area, production and yield of crops by state, season and crop year.

- **Source:** Department of Agriculture and Farmers Welfare, published on UPAg
  (https://upag.gov.in, report "State Profile: Crop-wise APY"). Official government statistics.
- **Pulled:** 9 December 2026, for every state and union territory plus All India.
- **Coverage:** 1966-67 to 2025-26 final figures, plus the 2026-27 first advance estimate
  (Kharif only, major states). 31 crops. Fruit, vegetables and spices are not included.
- **Checked:** every figure for All India and for Punjab matched UPAg's own CSV export exactly
  (25,203 values compared, zero differences).

| column | meaning |
| --- | --- |
| `state` | State or union territory as UPAg spells it, or `All India` |
| `year` | Crop year, for example `2024-25` (June 2024 to May 2025) |
| `season` | `Kharif`, `Rabi`, `Summer`, or `Total` for all seasons together |
| `crop` | Official crop name, for example `Rice`, `Rapeseed & Mustard` |
| `area` | Lakh hectares |
| `production` | Lakh tonnes (lakh bales for Cotton, Jute, Mesta, Jute & Mesta, Sannhemp) |
| `yield` | Kilograms per hectare |
| `estimate` | `F` final figure, `A` first advance estimate |

Group rows such as "Total Cereals" are deliberately left out because they are sums of crops.

### How often to refresh

The numbers change only when the government publishes new estimates: advance estimates during the
season and final figures after it. Refreshing once at the end of each season, or once a year, is enough.

### How to refresh

Rebuild the file from a fresh UPAg pull in the same eight columns (`agripulse.supply.build_extract`
turns UPAg's long export into this file), save it here with the same name, run `python -m pytest`,
and commit. The dashboard picks up the change on the next deploy. The test
`test_shipped_figures_match_the_official_export` pins a few known figures so a bad refresh is noticed.
