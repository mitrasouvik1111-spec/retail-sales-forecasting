"""Download the ONS Retail Sales Index (DRSI) time-series file and reshape the
series we need into a tidy long table: one row per (series, month)."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import pandas as pd

DRSI_URL = ("https://www.ons.gov.uk/file?uri=/businessindustryandtrade/retailindustry/"
            "datasets/retailsales/current/drsi.csv")

# sector_id -> (name, value index NSA, volume index NSA, online share %)
SECTORS = {
    "ALL":      ("All retailing",              "J5AH", "J5DD", "J4MC"),
    "FOOD":     ("Food stores",                "EAFS", "EAGW", "KQ77"),
    "NONFOOD":  ("Non-food stores (total)",    "EAFT", "EAGX", "KQ78"),
    "CLOTHING": ("Clothing & footwear",        "EAFU", "EAGY", "KQ7B"),
    "HOUSEHOLD": ("Household goods",           "EAFV", "EAGZ", "KQ7C"),
    "OTHER":    ("Other non-food",             "EAFW", "EAHA", "KQ79"),
    "NONSTORE": ("Non-store (mostly online)",  "J596", "J5CL", "KQ7A"),
    "FUEL":     ("Automotive fuel",            "J43H", "J43V", None),
}
WEEKLY_SALES = "JE4W"  # average weekly value of all retailing, £ million


def download(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        req = urllib.request.Request(DRSI_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req) as r, open(dest, "wb") as f:
            f.write(r.read())
    return dest


def tidy(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = pd.read_csv(path, header=None, low_memory=False, encoding="latin1")
    titles = dict(zip(raw.iloc[1, 1:], raw.iloc[0, 1:]))
    body = raw.iloc[7:].set_index(0)
    body.columns = raw.iloc[1, 1:].values
    monthly = body[body.index.str.match(r"^\d{4} [A-Z]{3}$", na=False)]
    monthly.index = pd.to_datetime(monthly.index, format="%Y %b")

    rows = []
    for sid, (_, val, vol, online) in SECTORS.items():
        for measure, code in (("value_index", val), ("volume_index", vol), ("online_share_pct", online)):
            if code is None:
                continue
            s = pd.to_numeric(monthly[code], errors="coerce").dropna()
            rows.append(pd.DataFrame({"sector_id": sid, "measure": measure, "cdid": code,
                                      "month": s.index, "value": s.values}))
    s = pd.to_numeric(monthly[WEEKLY_SALES], errors="coerce").dropna()
    rows.append(pd.DataFrame({"sector_id": "ALL", "measure": "avg_weekly_sales_gbp_m", "cdid": WEEKLY_SALES,
                              "month": s.index, "value": s.values}))
    long = pd.concat(rows, ignore_index=True)

    meta = pd.DataFrame(
        [(sid, name, val, vol, online, titles.get(val), titles.get(vol))
         for sid, (name, val, vol, online) in SECTORS.items()],
        columns=["sector_id", "sector_name", "value_cdid", "volume_cdid", "online_cdid",
                 "value_title", "volume_title"])
    return long, meta
