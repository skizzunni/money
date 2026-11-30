# ruff: noqa: E501
"""Docs 202: the "81% win rate" opening-range breakout from the user's video (2026-11-30): mark the high and low of
the first two 15-minute candles (09:30-10:00); when a 15-minute candle closes above (below) that range, buy (sell);
the stop at the range's other end; take profit 10 points; "the wins are small but the win rate is high". The video's
chart and fills are S&P futures (about 7,600; 4 contracts, +$170-180 wins, -$545-565 losses: MES).

Rules fixed before running (8 variants; one trade a day; 5-minute bars grouped into 15-minute candles; in at the next
5-minute open; the stop first when a bar reaches both; 1 tick of slippage; $0.62 a side; out 15:55):
- target 10 points literally (ES-sized, a small fraction of NQ's range) or 0.13% of price (10 ES points at 7,600, so
  the same size on NQ);
- the stop at the range's other end as shown, or capped at 100 points (the shipped $200 hard stop on 1 MNQ);
- entries on 15-minute closes until 12:00 or until 15:45.
Passes only with PF > 1 on all four sets (dev NQ 2015-19, unseen NQ 2020-25/06, ES 2020-24, live MNQ) with 100+ dev
trades; then the account test beside the shipped strategy.

    ZOO_DATA=<data dir> python research/zoo/orb_small_target.py
"""
from __future__ import annotations

import itertools
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage194_orb_small_target.csv")


def orb15(days, i, tick, tgt="pts", cap=0.0, end=720):
    d = days[i]
    o, h, lo, c, mm = d["o"], d["h"], d["l"], d["c"], d["mm"]
    first = mm < 600
    if first.sum() < 6:
        return []
    hi, low = h[first].max(), lo[first].min()
    for b in range(len(mm) - 1):
        if mm[b] < 600 or (mm[b] + 5) % 15 or mm[b] + 5 > end:  # a 15-minute candle closes at the end of this 5-minute bar
            if mm[b] + 5 > end:
                return []
            continue
        side = 1 if c[b] > hi else -1 if c[b] < low else 0
        if not side:
            continue
        e = b + 1
        stop = low - tick if side > 0 else hi + tick
        if cap and side * (o[e] - stop) > cap:
            stop = o[e] - side * cap
        dist = 10.0 if tgt == "pts" else 0.0013 * o[e]
        target = round((o[e] + side * dist) / tick) * tick
        px, x, xb, why = H.walk(d, e, side, stop, target, 955, tick, at_open=True)
        return [(side, e, px, x, why, xb)]
    return []


def main() -> None:
    sets = H.load_sets()
    rows = []
    for tgt, cap, end in itertools.product(("pts", "pct"), (0.0, 100.0), (720, 945)):
        row = dict(target="10 points" if tgt == "pts" else "0.13%", stop="range" if not cap else "range, cap 100", until="12:00" if end == 720 else "15:45")
        for name, (days, sym) in sets.items():
            t = H.trades_of(orb15, days, sym, tgt=tgt, cap=cap, end=end)
            s = H.summary(name, t, days)
            for key in ("pf", "trades", "net", "win"):
                row[f"{name}_{key}"] = s.get(key, 0)
            row[f"{name}_worst"] = round(float(t.usd.min())) if len(t) else 0
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 100)
    pd.set_option("display.width", 300)
    for s in names:
        print(f"== {s}")
        print(df[["target", "stop", "until", f"{s}_trades", f"{s}_win", f"{s}_pf", f"{s}_net", f"{s}_worst"]].to_string(index=False))
    print(f"\npass all four (100+ dev trades): {int(df.passes.sum())} of {len(df)}")


if __name__ == "__main__":
    main()
