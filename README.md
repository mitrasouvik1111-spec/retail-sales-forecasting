# UK Retail Sector Forecasting: Python · SQL · Power BI

**Where is UK retail heading in 2027?** An end-to-end forecasting project on the official ONS Retail Sales Index: 8 sectors, monthly data from 1988 to November 2026, a SQL star schema, four forecasting models tested in a rolling backtest, and a 4-page Power BI report.

![Python](https://img.shields.io/badge/Python-statsmodels-3776AB?logo=python&logoColor=white)
![SQL](https://img.shields.io/badge/SQL-DuckDB-FFF000?logo=duckdb&logoColor=black)
![Power BI](https://img.shields.io/badge/Power%20BI-PBIP%20%2B%20DAX-F2C811?logo=powerbi&logoColor=black)
![Data](https://img.shields.io/badge/Data-ONS%20Retail%20Sales%20Index-206095)

![Power BI overview](reports/powerbi/1_overview.jpg)

---

## Key findings

| | Finding |
|---|---|
| 🔮 **2027 outlook** | All-retail sales **volume** is forecast to grow **+1.7%** in 2027 (80% range +0.7% to +4.2%), and **value** (£ spent) **+5.2%**. That implies about 3.4% retail price inflation. |
| 🛒 **Winners and laggards** | Non-store (mostly online) retail leads with **+5.7%** volume and **+9.3%** value. Food (**−0.3%**) and clothing (**−0.1%**) volumes are forecast to be flat. |
| 💷 **Spending more, buying less** | From 2019 to 2025, shoppers spent **+19.9%** more but bought **2.6% less**. In food stores the gap is starkest: value **+26%**, volume **−6%**, implied prices **+34%**. |
| 📉 **Still below the peak** | All-retail volume in 2025 was **5.9%** below its 2021 peak. Household goods volume is **21%** below its 2007 high. |
| 🌐 **Online held its pandemic gains** | Online share of sales rose from **19.1%** (2019) to **30.9%** (2021), and has stayed around **27–29%** since. In November 2026, the Black Friday month, it reached **34.1%**. |
| 🎄 **Seasonality** | December clothing sales run **42%** above an average month. Online peaks in **November** (index 130), ahead of December. |
| ✅ **Forecast accuracy** | In a 13-origin rolling backtest, the ensemble had **2.86%** average error (MAPE) against **3.49%** for the seasonal-naive benchmark, **18% less error**. The best model for each sector cut error by **12–31%**. |

---

## Architecture

```
 ONS DRSI file (621 series)          DuckDB (SQL)                     Python (statsmodels)          Power BI
 ─────────────────────────   ──►   ───────────────────────   ──►   ─────────────────────   ──►   ─────────────────
 src/extract.py                     sql/01_schema.sql                 src/forecast.py                 powerbi/*.pbip
 · 24 series: value & volume        · dim_sector, dim_date            · ETS, SARIMA, Theta,           · TMDL model, 8 tables
   indices, online share,           · fact_retail_monthly (pivot)       seasonal naive, ensemble      · 27 DAX measures
   weekly £ sales                   · fact_retail_metrics             · COVID-window imputation        · 4 report pages
 · 8 sectors                          (YoY, implied price, 12m          (STL counterfactual)          · built from code:
                                      rolling growth via windows)     · 13-origin rolling backtest       src/build_pbip.py
                                    sql/02_analysis.sql               · empirical 80/95% intervals
                                    · seasonality index, online     sql/03_outlook.sql
                                      share, value-vs-volume gap     · 2027 vs 2026 growth
```

### 1. SQL layer (DuckDB)
The raw ONS file is reshaped into a **star schema**: a sector dimension, a monthly date dimension and fact tables. All derived metrics are computed in SQL:
- **implied price** = value index ÷ volume index
- **year-on-year growth** with `LAG(..., 12)` window functions
- **12-month rolling growth** with `SUM() OVER (ROWS BETWEEN 11 PRECEDING ...)`
- a **classical seasonal index** from a centred 2×12 moving average, excluding the pandemic years
- the **2027 outlook**, which joins the actuals to the forecasts and fills December 2026 with its forecast

### 2. Forecasting (Python)
| Model | What it captures |
|---|---|
| Seasonal naive | the benchmark: same month last year |
| ETS (Holt-Winters) | damped additive trend + additive seasonality on log scale |
| SARIMA (1,1,1)(0,1,1)₁₂ | "airline"-style model on log scale |
| Theta | deseasonalised theta method |
| **Ensemble** | mean of ETS, SARIMA and Theta in log space |

- **COVID handling:** March 2020 to June 2021 is replaced in the training data by an STL-based counterfactual: the trend is bridged across the gap and the seasonal pattern added back. Otherwise lockdown swings would distort the fitted seasonality.
- **Backtest:** 13 forecast origins, every 2 months from November 2023 to November 2025. Each origin forecasts 12 months ahead, scored with MAPE, MASE and bias.
- **Model selection:** the model with the lowest MASE is chosen separately for each sector and measure.
- **Prediction intervals:** taken from the empirical distribution of backtest errors at each horizon, not from model assumptions. That keeps them honest about real-world error.

![Sector forecasts](reports/figures/sector_forecasts.png)
![Accuracy by horizon](reports/figures/accuracy_by_horizon.png)

### 3. Power BI report
The report is a **Power BI Project (PBIP)**: the semantic model is in TMDL and the report in PBIR, both plain text, generated by [`src/build_pbip.py`](src/build_pbip.py). Every DAX measure and visual can be reviewed in git. A ready-to-open [`RetailForecast.pbix`](powerbi/RetailForecast.pbix) is included as well.

| Page | Contents |
|---|---|
| **Overview** | sector slicer, KPI cards (latest YoY, online share, 2027 growth), actuals + forecast + 80% band |
| **Sector outlook** | 2027 growth by sector, value vs volume vs implied price, summary table with model and backtest error |
| **Seasonality** | heatmap of seasonal index by sector × month, seasonal profile of the selected sector |
| **Model accuracy** | error by model, error by horizon, best model per sector vs benchmark |

<p float="left">
  <img src="reports/powerbi/2_sector_outlook.jpg" width="49%" />
  <img src="reports/powerbi/3_seasonality.jpg" width="49%" />
</p>
<img src="reports/powerbi/4_model_accuracy.jpg" width="49%" />

Example DAX measures:
```dax
Latest Volume YoY =
VAR m = [Latest Month]
RETURN CALCULATE(AVERAGE(fact_retail_metrics[volume_yoy_pct]), REMOVEFILTERS(dim_date), dim_date[month] = m) / 100

Error Reduction vs Naive = 1 - DIVIDE([Selected Model MAPE], [Naive MAPE])
```

---

## More charts

![Value vs volume](reports/figures/value_vs_volume.png)
![Seasonality heatmap](reports/figures/seasonality_heatmap.png)
![Online share](reports/figures/online_share.png)

---

## Run it

```bash
pip install -r requirements.txt
python run_pipeline.py        # downloads ONS data, builds DuckDB, backtests and forecasts (~10 min)
python -m src.build_pbip      # regenerates the Power BI project
```
- **To open the report:** open `powerbi/RetailForecast.pbix`. Or, for the project files, open `powerbi/RetailForecast.pbip`.
- **If you open the .pbip:** go to *Transform data → Edit parameters* and set **DataFolder** to your local `powerbi/data/` path, then *Refresh*.

```
retail-sales-forecasting/
├── run_pipeline.py          # orchestrates everything
├── src/extract.py           # ONS download + tidy
├── src/forecast.py          # models, COVID imputation, backtest, intervals
├── src/build_pbip.py        # generates the Power BI project
├── sql/                     # star schema, analysis queries, 2027 outlook
├── powerbi/                 # PBIP (TMDL + PBIR), .pbix, CSV star schema
└── reports/                 # CSV outputs, summary.json, figures, Power BI screenshots
```

## Caveats
- The indices measure **Great Britain** retail, not individual retailers. "Value" is the current-price index, "volume" is chained-volume (inflation adjusted).
- Fuel value depends on oil prices and is the hardest series to forecast (backtest error about 6%).
- The 2027 growth ranges are approximate: they average the monthly 80% bounds, which slightly overstates the width of an annual interval.
- The ONS revises recent months. Re-running the pipeline picks up the latest release.

---

**Data:** Office for National Statistics, *Retail Sales Index time series (DRSI)*, released 18 December 2026. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
**Author:** [Souvik Mitra](https://www.linkedin.com/in/mitrasouvik1111): MSc Financial Data Science, University of Surrey.
