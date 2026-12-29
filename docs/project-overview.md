# Meridian

[Repository guide](../README.md) · [All projects](https://github.com/RevianThomas06/data-analytics-portfolio)

**When is a reorder already too late?**

I built a Python forecasting pipeline and a planning dashboard backed by SQLite. I kept missing observations separate from zero sales and excluded stock-limited days. Planners can change lead times or promotions, isolate the orders that change and export the differences against the baseline.

Python · SQLite · Forecasting · Time series

## Which items will run out before the next delivery can arrive?

Identifying which stockouts a new order could still prevent.

## Project tour

Application screenshots.

### Planning desk

The baseline ranks 24 store and product combinations. Select an item to see current stock, confirmed receipts and the demand path behind the recommendation.

[![Planning desk](workspace.jpg)](workspace.jpg)

### Supply delay

A four-day supplier delay and 20% promotion lift change the recommended quantities. The filtered queue separates changed orders from the original plan.

[![Supply delay](supply-delay.jpg)](supply-delay.jpg)

### Model validation

The validation view compares forecasts against later observations. It reports absolute error and signed bias so a consistent tendency to underforecast stays visible.

[![Model validation](model-validation.jpg)](model-validation.jpg)

## Reconstructing what was known

A zero-sale day with inventory available can be useful evidence. A missing record means something different, and selling the last item hides any further demand. I kept those cases separate and excluded stock-limited observations from model fitting and evaluation. That decision changes which dates a forecast can fairly be judged against.

## Turning a forecast into an order

The planning view rolls stock forward using daily demand and confirmed arrivals. It then applies supplier lead time, a safety buffer and pack-size constraints. If a product will run out before a new order could arrive, a larger order alone cannot prevent that first shortage. The planner can investigate a transfer or an expedited receipt.

## What the holdout showed

Across 883 eligible product, store and day combinations in the synthetic holdout, weighted absolute percentage error fell from 18.54% to 13.46%. Both models still underestimated demand overall. I kept signed bias beside the aggregate error because systematic underordering is the operational risk.

## Exploring a decision

The comparison retains the original quantity, the scenario quantity and the difference in the CSV. A planner can trace a change to the assumption that caused it. Promotion lift and supplier delay are scenario inputs. They are not measured effects from a live retailer.
