# ruff: noqa: E501
"""Docs 236: break of structure + fair value gap (2026-12-09; a TikTok the user sent, @ceejay.trades "BOS + FVG =
precision entry", "would you take this FVG entry?", "would you enter or wait for confirmation?": after a change of
character / break of structure up, a long from the gap the breaking leg left, the stop under the gap / order block,
the target the "liquidity" high). Section 220 tested a 5-minute gap / order block only toward an untaken Asia high /
low in the morning; section 235 the strong low after an inducement sweep. This is the plain version.

Rules fixed before running (bar by bar as section 235, 5-minute bars, swings of 3 bars each side):
- A break of structure up: a close above the last swing high not yet broken. The leg: from the lowest low between
  that swing high and the break (the strong low) to the break. Its fair value gap: the last 3-bar gap in the leg
  (bar m+1's low above bar m-1's high); none, no setup. A new break replaces the setup.
- From the next bar a buy limit rests at the gap's top (bar m+1's low; "top") or middle ("mid"); the stop a tick under
  the gap's bottom ("gap") or the strong low ("low"), at most 150 NQ / 30 ES / 30 gold points; the target 2R or the
  highest high since the swing high that was broken ("high", at least 1R). A close below the stop level cancels the
  setup. Shorts the mirror.
- Fills, exits, one position at a time, 16:30-18:00, out at 16:50 and costs as section 235.
Grid 8: entry top / mid x stop gap / low x target 2R / high. Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24
and the live MNQ months; gold shown. A pass goes to the account test.

    ZOO_DATA=<data dir> python zoo/fvg_bos.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import stoch_scalp as SS  # noqa: E402
from swing_inducement import CAP, NS_MIN, bars5  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage232_fvg_bos.csv")
N = 3


def run(df, mkt, tick, pv, entry, stop, tgt, n=N):
    b = bars5(df)
    o, h, lo, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    t = b.index.as_unit("ns").asi8
    mod = np.asarray(b.index.hour * 60 + b.index.minute)
    gap = np.r_[False, np.diff(t) > 60 * NS_MIN]
    out_now = ((mod >= 1010) & (mod < 1080)) | gap  # 16:50 or after a break
    no_new = (mod >= 990) & (mod < 1080)
    res = []
    swing = {1: None, -1: None}  # side 1: the last swing high (price, bar) not yet broken; -1: the last swing low
    setup = {1: None, -1: None}  # dict(lim, stop, ext, armed_from, bos)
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
                lim = s["lim"]
                if not ((lo[i] <= lim - tick) if side > 0 else (h[i] >= lim + tick)):
                    continue
                e = min(o[i], lim) if side > 0 else max(o[i], lim)
                stp = s["stop"] - side * tick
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
            if lo[p] == lo[p - n:i + 1].min():
                swing[-1] = (lo[p], p)
        for side in (1, -1):
            sw = setup[side]
            if sw is not None:
                sw["ext"] = max(sw["ext"], h[i]) if side > 0 else min(sw["ext"], lo[i])
                if (c[i] < sw["stop"]) if side > 0 else (c[i] > sw["stop"]):
                    setup[side] = None
                    continue
            last = swing[side]
            if last is not None and ((c[i] > last[0]) if side > 0 else (c[i] < last[0])):
                a = last[1]
                k = a + int(np.argmin(lo[a:i + 1])) if side > 0 else a + int(np.argmax(h[a:i + 1]))
                strong = lo[k] if side > 0 else h[k]
                ext = h[a:i + 1].max() if side > 0 else lo[a:i + 1].min()
                setup[side] = None
                for m in range(i - 1, k, -1):  # the last gap in the leg: bars m-1, m, m+1 (m+1 <= i)
                    if side > 0 and lo[m + 1] > h[m - 1]:
                        top, bot = lo[m + 1], h[m - 1]
                    elif side < 0 and h[m + 1] < lo[m - 1]:
                        top, bot = h[m + 1], lo[m - 1]
                    else:
                        continue
                    lim = top if entry == "top" else (top + bot) / 2
                    lvl = bot if stop == "gap" else strong
                    setup[side] = dict(lim=lim, stop=lvl, ext=ext, armed_from=i + 1, bos=i)
                    break
                swing[side] = None
    return pd.DataFrame(res, columns=["t", "usd"])


GRID = [dict(entry=a, stop=b, tgt=c) for a, b, c in itertools.product(("top", "mid"), ("gap", "low"), ("2R", "high"))]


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
    cols = ["entry", "stop", "tgt"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
