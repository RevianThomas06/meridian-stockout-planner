# <picture><source media="(prefers-color-scheme: dark)" srcset="docs/logo-on-dark.svg"><img src="docs/logo-on-light.svg" alt="" width="34" height="34" align="absmiddle"></picture> Meridian · Demand Forecast & Stockout Planner

<!-- release -->
**Test a stockout forecast.** Change lead time or promotion lift to find orders that become urgent. Compare the recommended units with the original plan before exporting.

[Read the full project overview](docs/project-overview.md) · [Planning desk](docs/workspace.jpg) · [Supply delay](docs/supply-delay.jpg) · [Model validation](docs/model-validation.jpg)

[![Planning desk](docs/workspace.jpg)](docs/workspace.jpg)

The baseline ranks 24 store and product combinations. Select an item to see current stock, confirmed receipts and the demand path behind the recommendation.

| Supply delay | Model validation |
| --- | --- |
| [![Supply delay](docs/supply-delay.jpg)](docs/supply-delay.jpg) | [![Model validation](docs/model-validation.jpg)](docs/model-validation.jpg) |
| A four-day supplier delay and 20% promotion lift change the recommended quantities. The filtered queue separates changed orders from the original plan. | The validation view compares forecasts against later observations. It reports absolute error and signed bias so a consistent tendency to underforecast stays visible. |

**Try it locally**  
Add four days of delay and 20% promotion lift. Filter to changed recommendations. The CSV includes the baseline and order differences for the current selection.

Meridian is an end-to-end retail analytics project that answers three practical questions: **What is likely to run out? Can a new order arrive in time? Which actions change the outcome?** It combines a constrained SQLite data model, a reproducible Python forecast and planning pipeline, and an operator-facing browser dashboard on fully synthetic data. It does not track inventory transactions or place orders; it helps decide what to do before an inventory problem happens.

## Run locally

Requires Python 3.10+ and a modern browser. No API keys, third-party packages, or app account.

```sh
python3 planner.py
python3 -m unittest discover -s tests -v
python3 -m http.server 8000 --directory dist
```

Open http://localhost:8000. You can also open `dist/index.html` directly to use the checked-in scenario snapshot. The browser UI is static; forecasts and policy scenarios are rebuilt in Python, not trained in the browser.

To produce a restorable SQLite snapshot and metrics CSV:

```sh
python3 planner.py --seed 360 --audit-dir audit
sqlite3 meridian.sqlite < audit/retail.sql
sqlite3 meridian.sqlite < audit-queries.sql
```

## Architecture and workflow

```text
Seeded generator → SQLite facts, dimensions and constraints
                → acquisition checks, temporal split and censor flags
                → seasonal-naive / adaptive forecasts → rolling backtest
                → per-series model selection and residual bounds
                → stockout and pack-size scenarios → static snapshot
                → filtered planner dashboard + validation + CSV export
```

Data grain: 3 fictional stores × 8 SKUs × 210 expected historical days, followed by a 21-day planning horizon. Some historical rows are deliberately missing, and some recorded sales are constrained by stock. The generator seeds coherent holdout patterns for the demo; it is not a historical dataset from a retailer.

### Data dictionary

| SQLite relation | Grain | Key fields and constraints |
| --- | --- | --- |
| `store` | One row per store | Stable ID and unique label. |
| `supplier` | One row per supplier | Standard lead time in whole days; 1–10. |
| `sku` | One row per product | Supplier foreign key, department, pack size > 0 and sparse indicator. |
| `assortment` | One SKU at one store | Composite key and dimension foreign keys. |
| `daily_stock` | One day per assortment | Canonical date, integer available/sold quantities, sold ≤ available, promotion flag. Duplicate days and orphan assortment keys fail. |
| `snapshot` | One current position per assortment | On-hand units and one nonnegative confirmed inbound quantity with ETA. Missing snapshots stop the run rather than turning into phantom zero stock. |
| `signal` | One recorded observation | Marks a stock-capped day when units sold hit available stock, including zero available. |
| `planning_keys` | One joined SKU/store | Joins supplier, SKU, store and stock snapshot for the planner. |

## Forecasting and evaluation

- **Baseline:** Last uncensored, non-promoted observation for the same weekday strictly before the origin. Falls back to mean recent valid observations if that weekday is absent. Forecasts stay fixed across the two weeks.
- **Adaptive candidate:** Recency-weighted weekday estimates shrunk toward the series level, with an estimated promotion multiplier for regularly selling items. The sparse cohort uses a Croston/Syntetos–Boylan-style smoother for separate event sizes and intervals; this cohort ignores historical promotion lift.
- **Missing vs. zero:** A missing record is unknown. Zero sales with stock available is a valid zero. Stock-capped days cannot reveal latent demand and are excluded from fitting and evaluation. This avoids treating stockouts as zero demand but doesn't eliminate censoring or selection bias.
- **Temporal validation:** Five fixed development origins choose one model per SKU/store by MAE and estimate residual bounds. Three non-overlapping later holdout origins report final scores. Each fold only trains on prior observations; no future actual is used to generate forecasts. Historical promotion flags are treated as predetermined calendar inputs; the planner adds user-selected future lift only on days 3–7.
- **Uncertainty:** The shaded range is the central estimate plus the development 10th and 90th percentile signed residuals, constrained to nonnegative values and to include the central line. It is a rough stress envelope, not a probabilistically calibrated prediction interval or inventory service level.
- **Signed bias:** Sum(forecast minus actual) / sum(actual); negative means underforecast. **WAPE** is the equivalent absolute error ratio, **MAE** is mean units of absolute error. Ratio metrics are blank when the denominator is zero.

### Seed 360 holdout

| Model | MAE (units) | WAPE | Signed bias | Eligible SKU/store-days |
| --- | ---: | ---: | ---: | ---: |
| Seasonal naive | 2.549 | 18.54% | −6.68% | 883 |
| Adaptive | 1.852 | 13.46% | −6.77% | 883 |
| Development-selected per series | 1.855 | 13.49% | −6.86% | 883 |

The adaptive candidate reduced WAPE by **5.08 percentage points** but still underestimated demand overall. The development-selected strategy did slightly worse than always-adaptive on this holdout; the UI does not retroactively pick a winner from holdout labels. Residual coverage was **710/883** on reviewed uncensored days using the unclipped development offsets with a zero floor. This is not evidence of real-world lift or coverage.

## Inventory policy

- Confirmed inbound arrives before demand on its ETA day. Negative demand is not modeled. The simulation is lost sales, not backorders. Charted risk is without the proposed order, so an optimistic purchase suggestion does not hide a pre-arrival gap.
- **Urgent:** central demand creates unmet sales on or before the last day of replenishment lead time. A new order can first arrive on day lead + 1.
- **Watch:** central shortage after lead time but by lead + 7 days, or upper-range demand creates a shortage within lead time. **Stable** means neither trigger fires; it does not promise 21 shortage-free days.
- **Reorder:** round up max(0, projected demand through lead + 7 plus buffer minus eligible inventory position) to a whole supplier pack. Confirmed inbound only counts toward position when due within the target window. Buffer uses the mean of the first seven projected days.
- **Scenarios:** 0/2/4 days delay on new orders × 0/20/40% assumed promotion lift on days 3–7 × 0/2/5 days of buffer. Existing confirmed inbound retains its original ETA.

## Verification and limitations

16 unit and integration tests cover holdout isolation, capped observations and missing dates, sparse demand, zero denominators, stock arrival timing, inclusive lead-time risk thresholds, pack rounding, foreign keys and duplicate rows, missing stock snapshots, reproducibility, full assortment coverage and valid uncertainty bands. Browser-tested the filter, scenario controls, visible recommendation, CSV download/content and model validation view.

This is a planning portfolio demo, not a production procurement system. It assumes fixed lead-time scenarios and a single inbound lot per item/store, excludes stock-constrained targets, does not attach commercial cost to shortage or overstock, and models synthetic rather than actual demand. Production work should use validated promotion and availability feeds, carry forward open purchase orders, estimate unconstrained demand, calibrate distributions by cohort, test cost/service tradeoffs, and add approvals and access control before connecting any ordering system.

## File map

- `schema.sql`, `audit-queries.sql`: SQLite model and data quality queries.
- `planner.py`: Synthetic generation, SQL extraction, model fit, backtesting and simulator.
- `tests/test_planner.py`: Unit and pipeline verification.
- `dist/`: Browser-ready UI, styling and deterministic generated snapshot.
- `demo/`: Three actual browser screenshots and an actual exported CSV.

<details>
<summary>Archive · Previous interface and walkthrough</summary>

| Planning desk | Stress test | Model validation |
| --- | --- | --- |
| [Ranked reorder queue and item explanations](demo/planning-desk.jpg) | [Velachery under delay and promotion](demo/stress-scenario.jpg) | [Holdout results and per-item diagnostics](demo/model-validation.jpg) |

![Working dashboard in the cloud browser](demo/stress-scenario.jpg)

### Walkthrough: an order alone is not enough

1. Open **Planning desk**. The default view uses standard lead times, no upcoming promotion and two days of buffer.
2. Select **Velachery**, then **Sparkling Water**. It has 37 units on hand and no confirmed inbound. Expected demand causes loss on day 2; a new order cannot land until day 9.
3. Set **+4 days supplier delay**, **+40% promotion**, and **5 days safety stock**. The recommendation increases from 552 to 924 units, and the new order cannot land until day 13. The operator should evaluate an expedited shipment or a store transfer for the near-term gap. The project does not assume either action is feasible or send it anywhere.
4. Use **Export CSV** to hand off your filtered scenario. An [actual exported example](demo/scenario-export.csv) is included.
5. Open **Model validation** to see aggregate and individual SKU/store performance, the percentage bias, and what the backtest excluded.

</details>
