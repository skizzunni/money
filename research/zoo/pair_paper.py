# ruff: noqa: E501
"""Docs 201: forward paper-trading of the NQ / ES lead pair, rules frozen 2026-11-30 (follow, k 2.0 and 1.5, no stop,
out 15:55; research/zoo/nq_es_spread.py run()). Each run fetches Yahoo's NQ=F / ES=F 5-minute bars (the last 60 days),
adds new sessions to a local store (kept out of the repo: Yahoo's data), and prints every paper trade from 2026-11-30
on, so a true out-of-sample record builds day by day.

    python research/zoo/pair_paper.py <store dir>
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import nq_es_spread as N  # noqa: E402

START = pd.Timestamp("2026-11-30").date()  # rules frozen before this session
NY = "America/New_York"


def fetch(sym: str) -> pd.DataFrame:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=5m&range=60d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    r = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    idx = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(NY)
    return pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close")}, index=idx).dropna()


def store(path: str, new: pd.DataFrame) -> pd.DataFrame:
    if os.path.exists(path):
        old = pd.read_pickle(path)
        new = pd.concat([old, new[~new.index.isin(old.index)]]).sort_index()
    new.to_pickle(path)
    return new


def days_of(df: pd.DataFrame) -> dict:
    m = df.index.hour * 60 + df.index.minute
    df = df[(m >= 570) & (m < 960)]
    out = {}
    for d, g in df.groupby(df.index.date):
        if len(g) >= 76:
            out[d] = {"d": d, "mm": (g.index.hour * 60 + g.index.minute).to_numpy(), "o": g.open.to_numpy(),
                      "h": g.high.to_numpy(), "l": g.low.to_numpy(), "c": g.close.to_numpy()}
    return out


def main(sd: str) -> None:
    os.makedirs(sd, exist_ok=True)
    nq = days_of(store(os.path.join(sd, "nq5.pkl"), fetch("NQ=F")))
    es = days_of(store(os.path.join(sd, "es5.pkl"), fetch("ES=F")))
    days = []
    for d in sorted(set(nq) & set(es)):
        a, b = nq[d], es[d]
        if len(a["mm"]) == len(b["mm"]) and (a["mm"] == b["mm"]).all():
            days.append(dict(d=d, mm=a["mm"], nq=a, es=b, sp=np.log(a["c"] / a["o"][0]) - np.log(b["c"] / b["o"][0])))
    print(f"stored paired sessions: {len(days)} ({days[0]['d']} to {days[-1]['d']})")
    for k in (2.0, 1.5):
        t = N.run(days, "follow", k, "none")
        f = t[t.d >= START]
        print(f"k {k}: paper trades since {START}: {len(f)}, net ${f.usd.sum():,.0f} (1 MNQ-notional), "
              f"PF {N.pf(f.usd) if len(f) else float('nan'):.2f}" + "".join(f"\n   {r.d} ${r.usd:+,.0f}" for r in f.itertuples()))


if __name__ == "__main__":
    main(sys.argv[1])
