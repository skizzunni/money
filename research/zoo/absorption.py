# ruff: noqa: E501
"""Docs 203: "absorption" (order flow, from the user's video, 2026-11-30) as far as bars can show it. True absorption
needs bid / ask volume (tick data with the aggressor side), which this repo does not have; the proxy here is a 5-minute
bar with heavy volume but a small range at a new high / low of the day: big orders trading without moving the price.

Rules fixed before running (8 variants; one trade a day; 10:00-15:00; in at the next open; stop a tick past the bar's
extreme, at most 100 points; out 15:55; 1 tick of slippage, $0.62 a side): the bar's volume at least v x (2.0 / 3.0)
and its range at most r x (0.6 / 0.8) the average at that time of day over the 14 prior sessions; the bar makes a new
high (low) of the day: short (long) against it; target 1R or 2R. Passes only with PF > 1 on all four sets (dev NQ
2015-19, unseen NQ 2020-25/06, ES 2020-24, live MNQ) and 100+ dev trades.

    ZOO_DATA=<data dir> python research/zoo/absorption.py
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage195_absorption.csv")


def absorb(days, i, tick, v=2.0, r=0.6, rr=1.0):
    if i < 14:
        return []
    d = days[i]
    o, h, lo, mm, vol = d["o"], d["h"], d["l"], d["mm"], d["v"]
    prev = [days[j] for j in range(i - 14, i) if len(days[j]["mm"]) == len(mm) and (days[j]["mm"] == mm).all()]
    if len(prev) < 10 or np.nansum(vol) <= 0:
        return []
    av = np.nanmean([p["v"] for p in prev], axis=0)
    ar = np.nanmean([(p["h"] - p["l"]) * d["s"] / p["s"] for p in prev], axis=0)
    for b in range(1, len(mm) - 1):
        if mm[b] < 600:
            continue
        if mm[b] + 5 > 900:
            return []
        if not (av[b] > 0 and vol[b] >= v * av[b] and (h[b] - lo[b]) <= r * ar[b]):
            continue
        side = -1 if h[b] > h[:b].max() else 1 if lo[b] < lo[:b].min() else 0
        if not side:
            continue
        e = b + 1
        stop = (h[b] + tick) if side < 0 else (lo[b] - tick)
        risk = side * (o[e] - stop)
        if risk <= 0:
            continue
        if risk > 100:
            stop, risk = o[e] - side * 100, 100.0
        target = round((o[e] + side * rr * risk) / tick) * tick
        px, x, xb, why = H.walk(d, e, side, stop, target, 955, tick, at_open=True)
        return [(side, e, px, x, why, xb)]
    return []


def main() -> None:
    sets = H.load_sets()
    rows = []
    for v, r, rr in itertools.product((2.0, 3.0), (0.6, 0.8), (1.0, 2.0)):
        row = dict(v=v, r=r, rr=rr)
        for name, (days, sym) in sets.items():
            t = H.trades_of(absorb, days, sym, v=v, r=r, rr=rr)
            s = H.summary(name, t, days)
            for key in ("pf", "trades", "net", "win"):
                row[f"{name}_{key}"] = s.get(key, 0)
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 100)
    pd.set_option("display.width", 300)
    print(df[["v", "r", "rr"] + [f"{s}_{k}" for s in names for k in ("trades", "pf", "net")] + ["passes"]].to_string(index=False))
    print(f"pass all four (100+ dev trades): {int(df.passes.sum())} of {len(df)}")


if __name__ == "__main__":
    main()
