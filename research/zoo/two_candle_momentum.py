# ruff: noqa: E501
"""Docs 207: Gianluca Bruni's "prop firm" momentum trigger from the IQCapital video "Ex-Hedge Fund Manager VS. World
Champion (Live Trading)" (2026-10-30, sent by the user 2026-12-04), as he states it on camera:
- a directional session (his "actual and peripheral structure" both broken the same way);
- two consecutive candles the trade's way, each at least 60 ticks (15 NQ points) open to close ("value of the candle");
  his timeframe is 15 minutes (5 minutes on the day of the video "to get more setups");
- in at the second candle's close, stop beyond the first candle's far end (the high for a short), target 1.5R, fixed
  risk; his own backtest: expectancy 0.12R, about 55-60% winners, "made for prop firms, will not beat the benchmark".

Rules fixed before running (the structure filter is discretionary in places, so two mechanical stand-ins):
- candles: 15-minute or 5-minute, regular hours only (09:30-16:00), the signal on a candle closing 09:45 (09:35) to
  15:00; both candles closing the same way with |close - open| >= 15 points (also 0.06% of price, the same size at
  2015 price levels); in at the next bar's open, stop a tick beyond the first candle's high (short) / low (long),
  target 1.5x the risk, out at 15:55; one position at a time, no pyramiding; 1 tick of slippage, $0.62 a side.
- direction filter: none, or "directional session" = the trade's way from the 09:30 open (short only below the open,
  long only above), the simplest mechanical reading of "the session broke its structure that way".
- risk: research money per 1 MNQ; R = the stop distance.
Passes only with PF > 1 on dev NQ 2015-19, unseen NQ 2020-25/06 and live MNQ, and 100+ dev trades.

    ZOO_DATA=<data dir> python research/zoo/two_candle_momentum.py
"""
from __future__ import annotations

import itertools
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage199_two_candle_momentum.csv")


def bars(d, minutes):
    """The day's 5-minute bars grouped into `minutes` candles (o, h, l, c, end minute)."""
    k = minutes // 5
    o, h, lo, c, mm = d["o"], d["h"], d["l"], d["c"], d["mm"]
    out = []
    for s in range(0, len(mm) - k + 1, k):
        if mm[s] % minutes != 570 % minutes or mm[s + k - 1] != mm[s] + 5 * (k - 1):
            continue
        out.append((o[s], h[s:s + k].max(), lo[s:s + k].min(), c[s + k - 1], mm[s] + minutes, s + k))
    return out


def two_candle(days, i, tick, tf=15, size="pts", trend="none", last=900, first=0, cap=0.0, max_n=0):
    d = days[i]
    b = bars(d, tf)
    if len(b) < 3:
        return []
    o0 = d["o"][0]
    out, busy_until = [], -1
    for j in range(1, len(b)):
        (o1, h1, l1, c1, _e1, _x1), (o2, _h2, _l2, c2, e2, nxt) = b[j - 1], b[j]
        if e2 > last or nxt >= len(d["mm"]) or nxt <= busy_until or e2 < first:
            continue
        if max_n and len(out) >= max_n:
            break
        need = 15.0 if size == "pts" else 0.0006 * o0
        up = c1 - o1 >= need and c2 - o2 >= need
        dn = o1 - c1 >= need and o2 - c2 >= need
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        if trend == "open" and side * (c2 - o0) <= 0:
            continue
        stop = (l1 - tick) if side > 0 else (h1 + tick)
        e = d["o"][nxt]
        risk = side * (e - stop)
        if risk <= 0:
            continue
        if cap and risk > cap:  # docs 208: the stop capped (the shipped $200 hard stop = 100 points on 1 MNQ)
            stop, risk = e - side * cap, cap
        target = round((e + side * 1.5 * risk) / tick) * tick
        px, x, xb, why = H.walk(d, nxt, side, stop, target, 955, tick, at_open=True)
        out.append((side, nxt, px, x, why, xb, risk))
        busy_until = xb
    return [t[:6] for t in out]


def main() -> None:
    sets = H.load_sets()
    sets = {k: v for k, v in sets.items() if k in ("dev", "unseen_nq", "live")}
    rows = []
    for tf, size, trend in itertools.product((15, 5), ("pts", "pct"), ("none", "open")):
        row = dict(tf=tf, size="15 pts" if size == "pts" else "0.06%", filter=trend)
        for name, (days, sym) in sets.items():
            t = H.trades_of(two_candle, days, sym, tf=tf, size=size, trend=trend)
            s = H.summary(name, t, days)
            for key in ("trades", "win", "pf", "net"):
                row[f"{name}_{key}"] = s.get(key, 0)
            row[f"{name}_per_day"] = round(len(t) / len(days), 2)
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 100)
    pd.set_option("display.width", 250)
    print(df[["tf", "size", "filter"] + [f"{s}_{k}" for s in names for k in ("trades", "per_day", "win", "pf", "net")] + ["passes"]].to_string(index=False))
    print(f"pass all three: {int(df.passes.sum())} of {len(df)}")


if __name__ == "__main__":
    main()
