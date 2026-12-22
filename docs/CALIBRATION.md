# Calibration to ShopfitCo (Phase B)

The seed data is fictional and indicative. Calibration replaces it with ShopfitCo's own numbers.

## Intake templates (`data/intake/`)

| File | Content | Used for |
|---|---|---|
| `past_quotes.csv` | quoted items, quoted net and hours, actual hours and material, overrun category | backtest, reference class, rough range |
| `supplier_invoices.csv` | material, unit, price, date, supplier | catalogue prices, `verified=true` |
| `hourly_rates.csv` | role and internal cost rate | labour rates |
| `setup_hours.csv` | job, setup hours by role | setup policy |
| `revision_history.csv` | job, change, value, billed yes/no | leak estimate, revision threshold |

## Procedure

1. Fill the CSVs (the header row is the specification). Remove customer names first.
2. `make backtest` prefers `data/intake/past_quotes.csv` when it has rows, otherwise uses the seed. The report states which source it used.
3. Read `reports/backtest.json`: MAPE on price and hours, bias per overrun category, green share.
4. Adjust the template formulas whose hours bias exceeds 10 percent, raise `formula_version`, rerun.
5. Update `settings.json` (waste, setup hours, thresholds) from the interview and the setup file.
6. Run `make check`. The golden test pins formula version 1.0 of the table template; a new version needs a new hand-computed golden case.

## Current status

Backtest over fictional seed data: 15 jobs, MAPE price 5.5 %, MAPE hours 14.7 %, green share 100 %. These numbers say the pipeline runs, not that the model is accurate: the seed jobs were generated from the same templates, so low error is expected by construction.
