"""Forecasting models, rolling-origin backtest and final forecasts.

All models work on log(index), so seasonality is multiplicative and forecasts stay positive.
The COVID disruption (Mar 2020 - Jun 2021) is replaced in the training data by an STL-based
counterfactual so that lockdown swings don't distort the fitted seasonality and trend.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.forecasting.theta import ThetaModel
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")

TRAIN_START = "2010-01-01"
COVID = ("2020-03-01", "2021-06-01")
MODELS = ["seasonal_naive", "ets", "sarima", "theta", "ensemble"]


def impute_covid(y: pd.Series) -> pd.Series:
    """Replace the COVID window with STL trend (linearly bridged) + seasonal, in log space."""
    ly = np.log(y)
    if ly.index.max() < pd.Timestamp(COVID[1]):
        return y
    stl = STL(ly, period=12, robust=True).fit()
    trend = stl.trend.copy()
    mask = (ly.index >= COVID[0]) & (ly.index <= COVID[1])
    trend[mask] = np.nan
    trend = trend.interpolate(method="time")
    out = ly.copy()
    out[mask] = trend[mask] + stl.seasonal[mask]
    return np.exp(out)


def _fc_log(model: str, ly: pd.Series, h: int) -> np.ndarray:
    if model == "seasonal_naive":
        last = ly.values[-12:]
        return np.array([last[i % 12] for i in range(h)])
    if model == "ets":
        m = ExponentialSmoothing(ly, trend="add", damped_trend=True, seasonal="add",
                                 seasonal_periods=12, initialization_method="estimated").fit()
        return m.forecast(h).values
    if model == "sarima":
        m = SARIMAX(ly, order=(1, 1, 1), seasonal_order=(0, 1, 1, 12),
                    enforce_stationarity=False, enforce_invertibility=False).fit(disp=False)
        return m.forecast(h).values
    if model == "theta":
        m = ThetaModel(ly, period=12, deseasonalize=True, method="additive").fit()
        return m.forecast(h).values
    raise ValueError(model)


def forecast_all(y: pd.Series, h: int) -> dict[str, np.ndarray]:
    """Point forecasts (levels) from every model, plus the ensemble of ETS, SARIMA and Theta."""
    ly = np.log(impute_covid(y[y.index >= TRAIN_START]))
    ly.index = pd.DatetimeIndex(ly.index, freq="MS")
    logs = {m: _fc_log(m, ly, h) for m in MODELS if m != "ensemble"}
    logs["ensemble"] = np.mean([logs["ets"], logs["sarima"], logs["theta"]], axis=0)
    return {m: np.exp(v) for m, v in logs.items()}


def backtest(y: pd.Series, origins: pd.DatetimeIndex, h: int = 12) -> pd.DataFrame:
    rows = []
    for o in origins:
        train = y[y.index <= o]
        test = y[(y.index > o)].iloc[:h]
        fc = forecast_all(train, len(test))
        for m, f in fc.items():
            for i, (dt, actual) in enumerate(test.items()):
                rows.append((o, dt, i + 1, m, actual, f[i]))
    df = pd.DataFrame(rows, columns=["origin", "month", "horizon", "model", "actual", "forecast"])
    df["ape"] = (df.forecast / df.actual - 1).abs() * 100
    df["log_error"] = np.log(df.actual / df.forecast)
    return df


def accuracy(bt: pd.DataFrame, y: pd.Series) -> pd.DataFrame:
    """MAPE, MASE (scaled by in-sample seasonal-naive MAE) and bias, per model."""
    ly = impute_covid(y[y.index >= TRAIN_START])
    scale = (ly - ly.shift(12)).abs().mean()
    g = bt.assign(ae=(bt.forecast - bt.actual).abs(), pe=(bt.forecast / bt.actual - 1) * 100)
    out = g.groupby("model").agg(mape=("ape", "mean"), mae=("ae", "mean"), bias_pct=("pe", "mean"),
                                 n=("ape", "size"))
    out["mase"] = out.mae / scale
    return out.drop(columns="mae").reset_index()


def intervals(point: np.ndarray, bt: pd.DataFrame, model: str) -> dict[str, np.ndarray]:
    """Empirical prediction intervals: quantiles of backtest log errors at each horizon."""
    e = bt[bt.model == model]
    q = e.groupby("horizon").log_error.quantile([0.025, 0.1, 0.9, 0.975]).unstack()
    hmax = q.index.max()
    out = {k: [] for k in ("lo95", "lo80", "hi80", "hi95")}
    for i, p in enumerate(point):
        r = q.loc[min(i + 1, hmax)]
        out["lo95"].append(p * np.exp(r[0.025]))
        out["lo80"].append(p * np.exp(r[0.1]))
        out["hi80"].append(p * np.exp(r[0.9]))
        out["hi95"].append(p * np.exp(r[0.975]))
    return {k: np.array(v) for k, v in out.items()}
