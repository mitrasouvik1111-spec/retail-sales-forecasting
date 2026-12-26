"""UK retail sector forecasting: ONS Retail Sales Index -> DuckDB SQL model -> backtested
forecasts -> CSV star schema for Power BI.

Usage:
    python run_pipeline.py              # full run (~5-10 minutes, mostly backtesting)
    python run_pipeline.py --origins 6  # quicker run with fewer backtest origins
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from src import extract, forecast as fc  # noqa: E402

DATA, SQL, REPORTS = ROOT / "data", ROOT / "sql", ROOT / "reports"
FIGS, PBI_DATA = REPORTS / "figures", ROOT / "powerbi" / "data"
HORIZON = 13  # Dec 2026 - Dec 2027 from a Nov 2026 data cut

INK, MUTED, GRID = "#1f2937", "#6b7280", "#e5e7eb"
BLUE, ORANGE, TEAL, RED, PURPLE = "#2563eb", "#ea580c", "#0d9488", "#dc2626", "#7c3aed"
plt.rcParams.update({
    "figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": MUTED,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True,
    "grid.color": GRID, "axes.axisbelow": True, "font.size": 10, "axes.titleweight": "bold",
    "axes.titlesize": 12,
})


def run_named_queries(con, path: Path) -> dict[str, pd.DataFrame]:
    text = path.read_text(encoding="utf-8")
    out = {}
    for name, body in re.findall(r"-- name: (\w+)\n(.*?)(?=\n-- name: |\Z)", text, flags=re.S):
        out[name] = con.execute(body).df()
        out[name].to_csv(REPORTS / f"{name}.csv", index=False)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--origins", type=int, default=13, help="backtest origins (every 2 months)")
    args = ap.parse_args()
    for d in (DATA, REPORTS, FIGS, PBI_DATA):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Extract
    long, meta = extract.tidy(extract.download(DATA / "drsi.csv"))
    last_month = long.month.max()
    print(f"ONS data: {long.cdid.nunique()} series, latest month {last_month:%b %Y}")

    # 2. SQL model
    con = duckdb.connect(str(DATA / "retail.duckdb"))
    con.register("stg_series_df", long)
    con.register("stg_sector_df", meta)
    con.execute("CREATE OR REPLACE TABLE stg_series AS SELECT * FROM stg_series_df")
    con.execute("CREATE OR REPLACE TABLE stg_sector AS SELECT * FROM stg_sector_df")
    con.execute((SQL / "01_schema.sql").read_text(encoding="utf-8"))
    analysis = run_named_queries(con, SQL / "02_analysis.sql")
    metrics = con.execute("SELECT * FROM fact_retail_metrics ORDER BY sector_id, month").df()

    # 3. Forecasting
    origins = pd.date_range(end=last_month - pd.DateOffset(months=12), periods=args.origins, freq="2MS")
    fc_rows, acc_rows, hz_rows = [], [], []
    future = pd.date_range(last_month + pd.DateOffset(months=1), periods=HORIZON, freq="MS")
    for sid in extract.SECTORS:
        for measure in ("volume_index", "value_index"):
            y = metrics.loc[metrics.sector_id == sid].set_index("month")[measure].dropna()
            y.index = pd.DatetimeIndex(y.index, freq="MS")
            bt = fc.backtest(y, origins, h=12)
            acc = fc.accuracy(bt, y).assign(sector_id=sid, measure=measure)
            best = acc[acc.model != "seasonal_naive"].sort_values("mase").iloc[0].model
            acc["is_selected"] = acc.model == best
            acc_rows.append(acc)
            hz = bt.groupby(["model", "horizon"]).ape.mean().reset_index(name="mape")
            hz_rows.append(hz.assign(sector_id=sid, measure=measure))
            points = fc.forecast_all(y, HORIZON)
            band = fc.intervals(points[best], bt, best)
            for m, p in points.items():
                f = pd.DataFrame({"sector_id": sid, "measure": measure, "month": future, "model": m,
                                  "forecast": p.round(2), "is_selected": m == best})
                if m == best:
                    for k, v in band.items():
                        f[k] = v.round(2)
                fc_rows.append(f)
            print(f"{sid:10s} {measure:13s} best={best:8s} MAPE={acc.set_index('model').loc[best, 'mape']:.2f}%")
    fact_forecast = pd.concat(fc_rows, ignore_index=True)
    fact_accuracy = pd.concat(acc_rows, ignore_index=True)
    fact_horizon = pd.concat(hz_rows, ignore_index=True)
    for name, df in (("fact_forecast", fact_forecast), ("fact_accuracy", fact_accuracy),
                     ("fact_accuracy_horizon", fact_horizon)):
        con.register(f"{name}_df", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM {name}_df")

    # Annual outlook: 2027 forecast vs 2026 (11 actual months + December forecast), in SQL
    outlook = con.execute((SQL / "03_outlook.sql").read_text(encoding="utf-8")).df()
    outlook.to_csv(REPORTS / "outlook_2027.csv", index=False)

    # 4. Export the star schema for Power BI
    for t in ("dim_sector", "dim_date", "fact_retail_metrics", "fact_forecast", "fact_accuracy",
              "fact_accuracy_horizon"):
        con.execute(f"SELECT * FROM {t}").df().to_csv(PBI_DATA / f"{t}.csv", index=False)
    analysis["seasonality_index"].to_csv(PBI_DATA / "seasonality_index.csv", index=False)
    outlook.to_csv(PBI_DATA / "outlook_2027.csv", index=False)

    # 5. Charts and summary
    summary = charts(metrics, fact_forecast, fact_accuracy, fact_horizon, analysis, outlook, last_month)
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(json.dumps(summary, indent=2, default=str))


def charts(metrics, fcst, acc, hz, analysis, outlook, last_month) -> dict:
    s = {"latest_month": f"{last_month:%b %Y}"}
    names = {k: v[0] for k, v in extract.SECTORS.items()}

    # Headline: all-retail volume, history + forecast with bands
    fig, ax = plt.subplots(figsize=(11, 4.8))
    h = metrics[(metrics.sector_id == "ALL") & (metrics.month >= "2015-01-01")]
    ax.plot(h.month, h.volume_index, color=INK, lw=1.4, label="Actual (volume, not seasonally adjusted)")
    f = fcst[(fcst.sector_id == "ALL") & (fcst.measure == "volume_index") & fcst.is_selected]
    ax.fill_between(f.month, f.lo95, f.hi95, color=BLUE, alpha=0.12, label="95% interval")
    ax.fill_between(f.month, f.lo80, f.hi80, color=BLUE, alpha=0.25, label="80% interval")
    ax.plot(f.month, f.forecast, color=BLUE, lw=2, label=f"Forecast ({f.model.iloc[0]})")
    ax.axvspan(pd.Timestamp("2020-03-01"), pd.Timestamp("2021-06-01"), color=GRID, alpha=0.6, lw=0)
    ax.text(pd.Timestamp("2020-04-15"), ax.get_ylim()[0] + 2, "COVID\n(imputed for training)", fontsize=8,
            color=MUTED)
    ax.set_title("UK retail sales volume: history and 2027 forecast")
    ax.set_ylabel("index (ONS base year = 100)")
    ax.legend(frameon=False, loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "headline_forecast.png")
    plt.close(fig)

    # Sector small multiples (volume)
    sids = [k for k in extract.SECTORS if k != "ALL"]
    fig, axes = plt.subplots(2, 4, figsize=(14, 6), sharex=True)
    for ax, sid in zip(axes.flat, sids):
        h = metrics[(metrics.sector_id == sid) & (metrics.month >= "2019-01-01")]
        f = fcst[(fcst.sector_id == sid) & (fcst.measure == "volume_index") & fcst.is_selected]
        ax.plot(h.month, h.volume_index, color=INK, lw=1)
        ax.fill_between(f.month, f.lo80, f.hi80, color=BLUE, alpha=0.25)
        ax.plot(f.month, f.forecast, color=BLUE, lw=1.6)
        ax.set_title(names[sid], fontsize=10)
        ax.tick_params(axis="x", labelrotation=45, labelsize=8)
    fig.suptitle("Sales volume by sector, with 2027 forecasts (80% interval)", fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIGS / "sector_forecasts.png")
    plt.close(fig)

    # Value vs volume since 2019 (cost-of-living gap)
    col = analysis["cost_of_living_gap"]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    x = np.arange(len(col))
    ax.bar(x - 0.2, col.value_growth_2019_2025_pct, 0.4, color=ORANGE, label="Value (£ spent)")
    ax.bar(x + 0.2, col.volume_growth_2019_2025_pct, 0.4, color=BLUE, label="Volume (quantity bought)")
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xticks(x, col.sector_name, rotation=20, ha="right")
    ax.set_ylabel("change, 2019 to 2025 (%)")
    ax.set_title("Shoppers spend more but buy less: value vs volume, 2019 to 2025")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIGS / "value_vs_volume.png")
    plt.close(fig)
    s["value_vs_volume_2019_2025"] = col.set_index("sector_id")[
        ["value_growth_2019_2025_pct", "volume_growth_2019_2025_pct", "price_growth_2019_2025_pct"]].to_dict("index")

    # Seasonality heatmap
    si = analysis["seasonality_index"].pivot(index="sector_id", columns="month_num", values="seasonal_index")
    si = si.loc[[k for k in extract.SECTORS if k in si.index]]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    im = ax.imshow(si.values, cmap="RdBu_r", vmin=70, vmax=130, aspect="auto")
    ax.set_xticks(range(12), ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set_yticks(range(len(si)), [names[k] for k in si.index])
    ax.grid(False)
    for i in range(si.shape[0]):
        for j in range(12):
            v = si.values[i, j]
            ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8,
                    color="white" if abs(v - 100) > 18 else INK)
    fig.colorbar(im, ax=ax, label="seasonal index (100 = average month)")
    ax.set_title("Seasonality by sector: December clothing sales run far above an average month")
    fig.tight_layout()
    fig.savefig(FIGS / "seasonality_heatmap.png")
    plt.close(fig)
    s["december_index"] = si[12].to_dict()

    # Online share
    on = analysis["online_share_trend"]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    for sid, c in [("ALL", INK), ("CLOTHING", ORANGE), ("HOUSEHOLD", TEAL), ("FOOD", BLUE), ("OTHER", PURPLE)]:
        d = on[(on.sector_id == sid) & (on.year >= 2008) & (on.year <= last_month.year)]
        ax.plot(d.year, d.online_share_pct, color=c, lw=2.2 if sid == "ALL" else 1.5, label=names[sid])
    ax.set_ylabel("online share of sales (%)")
    ax.set_title("Online share of retail sales: the pandemic jump has held")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "online_share.png")
    plt.close(fig)
    s["online_share_all"] = on[on.sector_id == "ALL"].set_index("year").online_share_pct.loc[
        [2019, 2020, 2021, 2024, 2025, last_month.year]].to_dict()

    # Accuracy by model and horizon
    a = acc[acc.measure == "volume_index"].groupby("model")[["mape", "mase"]].mean().sort_values("mase")
    s["accuracy_volume_avg"] = a.round(3).to_dict("index")
    sel = acc[acc.is_selected]
    s["selected_models"] = sel.groupby(["measure", "model"]).size().to_dict()
    s["selected_mape_by_series"] = sel.set_index(["sector_id", "measure"]).mape.round(2).to_dict()
    hv = hz[hz.measure == "volume_index"].groupby(["model", "horizon"]).mape.mean().unstack(0)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    styles = {"seasonal_naive": (MUTED, "--"), "ets": (ORANGE, "-"), "sarima": (TEAL, "-"),
              "theta": (PURPLE, "-"), "ensemble": (BLUE, "-")}
    for m, (c, ls) in styles.items():
        ax.plot(hv.index, hv[m], color=c, ls=ls, lw=2.4 if m == "ensemble" else 1.5, label=m, marker="o", ms=3)
    ax.set_xlabel("months ahead")
    ax.set_ylabel("MAPE (%)")
    ax.set_title("Backtest error by horizon, averaged over 8 sectors (volume)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIGS / "accuracy_by_horizon.png")
    plt.close(fig)

    s["outlook_2027"] = outlook.set_index(["sector_id", "measure"]).growth_2027_pct.to_dict()
    s = {k: ({str(kk): vv for kk, vv in v.items()} if isinstance(v, dict) else v) for k, v in s.items()}
    return s


if __name__ == "__main__":
    main()
