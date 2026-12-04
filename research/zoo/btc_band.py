# ruff: noqa: E501
"""Docs 209: the shipped noise band on Bitcoin (2026-12-04, the user: "keep working until u find something better").
A new market for days the MNQ band sits out: CME Micro Bitcoin (MBT, 0.1 BTC, tick $5 = $0.50), traded in the same
New York hours as the bot. History: Binance BTCUSDT perpetual 1-minute bars (data.binance.vision, Jan 2020 - Nov 2026;
the perpetual tracks CME's price closely intraday), weekdays only (CME's crypto futures trade Sunday evening to Friday).

Rules fixed before running: research/zoo/strats.py noise with the shipped band settings (bench.BAND: checks every 30
minutes 10:00-14:00, the band k x the 14-session move, VWAP stop, break-even, ladder, 2.5x target, trend filter, out
15:55), pv 0.1 (MBT's dollars per point), tick 5; the hard stop $200 (shipped) or $400 a contract; costs $2.50 a side a
contract (CME + broker for MBT) and the harness's slippage. Passes only with PF > 1 in 2020-22, 2023-25 and 2026, and
then goes to an account test beside the shipped MNQ strategy.

    ZOO_DATA=<data dir> python research/zoo/btc_band.py   (needs btc_rth5.pkl in the data dir)
"""
from __future__ import annotations

import os
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

TICK, PV, FEE = 5.0, 0.1, 2.50


def load():
    days = pickle.load(open(os.path.join(H.DATA, "btc_rth5.pkl"), "rb"))
    return [d for d in days if pd.Timestamp(d["d"]).dayofweek < 5]


def trades(days, **p):
    rows = []
    for i in range(len(days)):
        for tr in S.noise(days, i, TICK, **p) or []:
            side, ib, e, x, why = tr[:5]
            rows.append((days[i]["d"], side, ib, (x - e) * side * PV - 2 * FEE, why))
    return pd.DataFrame(rows, columns=["d", "side", "bar", "usd", "why"])


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def main() -> None:
    days = load()
    print(f"BTC weekday sessions: {len(days)} ({days[0]['d']} to {days[-1]['d']})")
    for hard in (200.0, 400.0):
        p = dict(B.BAND, hard=hard, pv=PV)
        t = trades(days, **p)
        t["y"] = pd.to_datetime(t.d).dt.year
        print(f"\nhard stop ${hard:.0f} a contract: {len(t)} trades on {t.d.nunique()} days ({t.d.nunique() / len(days):.0%}), win {np.mean(t.usd > 0):.0%}, PF {pf(t.usd):.2f}, ${t.usd.sum():,.0f} (1 MBT)")
        for lab, m in (("2020-22", t.y <= 2022), ("2023-25", (t.y >= 2023) & (t.y <= 2025)), ("2026", t.y == 2026)):
            u = t.usd[m]
            print(f"  {lab}: {len(u)} trades, win {np.mean(u > 0):.0%}, PF {pf(u):.2f}, ${u.sum():,.0f}")
        print("  by year: " + ", ".join(f"{y} PF {pf(g.usd):.2f} ${g.usd.sum():,.0f}" for y, g in t.groupby("y")))


if __name__ == "__main__":
    main()
