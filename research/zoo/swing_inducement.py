# ruff: noqa: E501
"""Docs 235: the strong low after a break of structure, bought once the inducement low is swept (2026-12-09; a TikTok
the user sent, @thetradinglab: "don't sell the break of a low" (a red X on a short at a broken low); the low that made
the break of the last high (the "strong low") is the one that matters, the smaller lows above it are liquidity; price
sweeps the inducement low (white line), taps a zone at the strong low (green box) and runs past the high; a long with
the stop under the zone). Sections 16 / 17 / 193 (sweeps and breaks of structure toward session levels), 220 (the
order block) and 234 (supply / demand zones) were different entries.

Rules fixed before running (bar by bar, as a bot with resting orders; 5-minute bars from the 1-minute bars):
- Swing highs / lows: a bar's high (low) the highest (lowest) of the n bars each side (n 3 / 5), known n bars later.
- A break of structure up: a close above the last swing high not yet broken. The strong low: the lowest low from that
  swing high's bar to the break; its zone the strong-low bar's low to the higher of its open / close. A new break
  replaces the setup.
- The inducement: the latest swing low confirmed after the break, above the strong low. Once a bar trades below it
  (the sweep), a buy limit rests at the zone's top from the next bar: the stop a tick under the strong low (at most 150
  NQ / 30 ES / 30 gold points); the target 2R / 3R / the highest high since the break (at least 1R). A close below the
  strong low cancels the setup. Shorts the mirror.
- Fills: a tick through the limit; an open past it fills at the open; an open past the stop is out at once (a tick
  and fees lost). The stop first in a bar; the target a tick through, not on the fill bar. One position at a time (a
  fill cancels the other side's order). No new orders 16:30-18:00; out at 16:50 New York and setups cleared; a tick
  of slippage on stop and time exits, $0.62 a side.
Grid 6: n 3 / 5 x target 2R / 3R / high. Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ
months; gold 2009-17 / 2018 - Mar 2025 shown. A pass goes to the account test. No new fill on a bar a trade left.

    ZOO_DATA=<data dir> python zoo/swing_inducement.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import stoch_scalp as SS  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage231_swing_inducement.csv")
CAP = {"gold": 30.0, "nq": 150.0, "es": 30.0}
NS_MIN = 60_000_000_000


def bars5(df):
    b = df[["open", "high", "low", "close"]].resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return b


def run(df, mkt, tick, pv, n, tgt):
    b = bars5(df)
    o, h, lo, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    t = b.index.as_unit("ns").asi8
    mod = np.asarray(b.index.hour * 60 + b.index.minute)
    gap = np.r_[False, np.diff(t) > 60 * NS_MIN]
    out_now = ((mod >= 1010) & (mod < 1080)) | gap  # 16:50 or after a break
    no_new = (mod >= 990) & (mod < 1080)
    res = []
    swing = {1: None, -1: None}  # side 1: the last swing high (price, bar) not yet broken; -1: the last swing low
    setup = {1: None, -1: None}  # dict(strong, zone, ind, ext, armed_from)
    pos = None  # (side, e, stp, tp, i_in)
    for i in range(len(t)):
        # 1. the open position
        exited = False
        if pos is not None:
            side, e, stp, tp, i_in = pos
            x = None
            if i > i_in and out_now[i]:
                x = o[i] - side * tick
            elif (lo[i] <= stp) if side > 0 else (h[i] >= stp):
                x = ((min(o[i], stp) if side > 0 else max(o[i], stp)) if i > i_in else stp) - side * tick
            elif i > i_in and ((h[i] >= tp + tick) if side > 0 else (lo[i] <= tp - tick)):
                x = tp
            if x is not None:
                res.append((b.index[i_in], (x - e) * side * pv - 2 * 0.62))
                pos = None
                exited = True  # no new fill on the bar a trade left
        if out_now[i]:
            setup = {1: None, -1: None}
        # 2. resting orders (armed before this bar)
        if pos is None and not exited and not no_new[i] and not out_now[i]:
            for side in (1, -1):
                s = setup[side]
                if s is None or s["armed_from"] is None or i < s["armed_from"]:
                    continue
                lim = s["zone"]
                if not ((lo[i] <= lim - tick) if side > 0 else (h[i] >= lim + tick)):
                    continue
                e = min(o[i], lim) if side > 0 else max(o[i], lim)
                stp = s["strong"] - side * tick
                r = side * (e - stp)
                setup = {1: None, -1: None}
                if r <= 0:
                    res.append((b.index[i], -tick * pv - 2 * 0.62))
                    break
                if r > CAP[mkt]:
                    break
                if tgt == "high":
                    tp = s["ext"]
                    if side * (tp - e) < r:
                        break
                else:
                    tp = e + side * (2.0 if tgt == "2R" else 3.0) * r
                if (lo[i] <= stp) if side > 0 else (h[i] >= stp):
                    res.append((b.index[i], (stp - side * tick - e) * side * pv - 2 * 0.62))
                else:
                    pos = (side, e, stp, tp, i)
                break
        # 3. structure from this bar's close
        p = i - n
        if p >= n:
            if h[p] == h[p - n:i + 1].max():
                swing[1] = (h[p], p)
                s = setup[-1]  # a swing high after a break down: the short's inducement
                if s is not None and p > s["bos"] and h[p] < s["strong"]:
                    s["ind"] = h[p]
            if lo[p] == lo[p - n:i + 1].min():
                swing[-1] = (lo[p], p)
                s = setup[1]
                if s is not None and p > s["bos"] and lo[p] > s["strong"]:
                    s["ind"] = lo[p]
        for side in (1, -1):
            sw = setup[side]
            if sw is not None:
                sw["ext"] = max(sw["ext"], h[i]) if side > 0 else min(sw["ext"], lo[i])
                if (c[i] < sw["strong"]) if side > 0 else (c[i] > sw["strong"]):
                    setup[side] = None
                    continue
                if sw["armed_from"] is None and sw["ind"] is not None and ((lo[i] < sw["ind"]) if side > 0 else (h[i] > sw["ind"])) and not no_new[i]:
                    sw["armed_from"] = i + 1
            last = swing[side]
            if last is not None and ((c[i] > last[0]) if side > 0 else (c[i] < last[0])):
                a = last[1]
                k = a + int(np.argmin(lo[a:i + 1])) if side > 0 else a + int(np.argmax(h[a:i + 1]))
                strong = lo[k] if side > 0 else h[k]
                zone = max(o[k], c[k]) if side > 0 else min(o[k], c[k])
                ext = h[a:i + 1].max() if side > 0 else lo[a:i + 1].min()
                setup[side] = dict(strong=strong, zone=zone, ind=None, ext=ext, armed_from=None, bos=i)
                swing[side] = None
    return pd.DataFrame(res, columns=["t", "usd"])


GRID = [dict(n=a, tgt=b) for a, b in itertools.product((3, 5), ("2R", "3R", "high"))]


def main():
    data = SS.load()
    rows = []
    for p in GRID:
        row = dict(p)
        for name, (df, mkt, tick, pv) in data.items():
            for kk, v in SS.stats(run(df, mkt, tick, pv, **p)).items():
                row[f"{name}_{kk}"] = v
        rows.append(row)
        print(p, " ".join(f"{nm} {row[nm + '_pf']} ({row[nm + '_trades']})" for nm in data), flush=True)
    out = pd.DataFrame(rows)
    out["passes"] = (out[["nq_2015_19_pf", "nq_2020_25_pf", "es_2020_24_pf", "live_mnq_pf"]] > 1).all(axis=1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["n", "tgt"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
