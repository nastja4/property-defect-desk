# Data

Everything in this folder is fictional and was made for this project.

## portfolio/

Written by `python -m scripts.generate_data`. The random seed is fixed, so the files are always the same.
Format: comma-separated, UTF-8, ISO dates, decimal point, empty field = no value.

| File | One row is | Good to know |
|---|---|---|
| `property.csv` | a building or group of buildings | `property_no` is unique only within one `owner_code` |
| `unit.csv` | an apartment, commercial unit or parking space | exists from `available_from`; parking spaces have no floor area |
| `lease.csv` | a lease for one unit | `state`: active, draft or cancelled; empty `ends_on` = open-ended |
| `rent_item.csv` | a monthly amount of a lease | `kind`: base_rent, service_charge or heating; `state`: approved or draft |

The generator plants cases that go wrong if they are counted naively:

| Case | Where |
|---|---|
| Same property number, two owners | ALDER/300 and BIRCH/300 |
| Lease cancelled and entered again | ALDER/100, A03 |
| Lease starts after the reference date | ALDER/200, A07 |
| Lease has already ended | BIRCH/350, A11 |
| Lease ends exactly on the reference date | BIRCH/300, A05 |
| Lease is only a draft | BIRCH/420, C06 |
| Approved rent increase | ALDER/300 A02, BIRCH/500 A04 |
| Rent increase is only a draft | ALDER/300 A09, BIRCH/300 A08, BIRCH/350 C02 |
| Units not finished yet | BIRCH/500, A12 and A13 |

## evaluation/reports.csv

28 example reports with the expected trade, urgency, and whether a question back to the tenant is expected.
Used by `python -m scripts.evaluate`.
