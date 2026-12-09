# ruff: noqa: E501
"""Docs 241: the order-flow "delta flip" after a morning drive (2026-12-09; a TikTok the user sent: "DeltaDynamics is so
GOATED, first ever order flow on TradingView", NQ on Nov 25 2026, the VIX at 32: a 09:30-09:50 selloff with the delta
bars black (selling), the delta turning blue (buying) at 09:55 at the low, a long that runs to the levels above).
True delta needs bid / ask trades; on bars the standard stand-in is the close location: volume x (2 (close - low) /
(high - low) - 1). Section 225 entered the drive reversal on price (a stop past the high bar, an engulf, a change of
character), section 222 on volume spikes; the delta flip as the trigger is new.

Rules fixed before running (1-minute NQ 2015-19 / 2020 - Jun 2025 and ES 2020-24 regular-hours bars with volume;
prices at today's level):
- A drive: from 09:35 to 11:30 the day's low at least D x the 14-session average day range (D 0.25 / 0.4) under the
  09:30 open (long; short the mirror; the first side met only).
- The trigger, once the drive is met: the delta stand-in summed over the last W bars (W 5 / 10) turns from below zero to
  above zero, with the close above the day's low; in at the next bar's open plus a tick (until 11:30).
- The stop a tick under the day's low so far (4-100 NQ points / 1-25 ES points, else no trade); the target the 09:30
  open (at least 1R) or 2R; out at 15:55's close; one trade a day; $0.62 a side, a tick on stops.
Grid 8: D x W x target. Pass: PF > 1 on all three sets (the live export has no volume), then the account test.

    ZOO_DATA=<data dir> python zoo/delta_flip.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage237_delta_flip.csv")


def trade(days, i, tick, D, W, tgt, cap):
    d = days[i]
    mm, o, h, lo, c, v = (np.asarray(d[k]) for k in ("mm", "o", "h", "l", "c", "v"))
    if len(mm) < 300 or mm[0] != 570 or i < 14:
        return None
    adr = np.mean([np.max(days[j]["h"]) - np.min(days[j]["l"]) for j in range(i - 14, i)])
    op = o[0]
    rng = np.where(h > lo, h - lo, np.nan)
    dl = np.nan_to_num(v * (2 * (c - lo) / rng - 1))
    cum = np.convolve(dl, np.ones(W), "full")[:len(dl)]  # the last W bars' sum at each bar
    side = 0
    lo_so, hi_so = np.minimum.accumulate(lo), np.maximum.accumulate(h)
    for k in range(5, len(mm) - 1):
        if mm[k] > 690:
            return None
        if side == 0:
            if op - lo_so[k] >= D * adr:
                side = 1
            elif hi_so[k] - op >= D * adr:
                side = -1
            continue
        ext = lo_so[k] if side > 0 else hi_so[k]
        if side * cum[k - 1] < 0 < side * cum[k] and side * (c[k] - ext) > 0:
            e = o[k + 1] + side * tick
            stp = ext - side * tick
            r = side * (e - stp)
            if not cap[0] <= r <= cap[1]:
                return None
            tp = op if tgt == "open" else e + side * 2 * r
            if tgt == "open" and side * (tp - e) < r:
                return None
            px, x, xb, why = H.walk(d, k + 1, side, stp, tp, 955, tick, entry=e)
            return side, px, x, why
    return None


def main():
    sets = pickle.load(open(os.path.join(H.DATA, "rth1_scaled.pkl"), "rb"))
    rows = []
    for D, W, tgt in itertools.product((0.25, 0.4), (5, 10), ("open", "2R")):
        row = dict(D=D, W=W, tgt=tgt)
        for n, (days, sym) in sets.items():
            tick, pv = H.SPEC[sym]
            cap = (4.0, 100.0) if sym == "MNQ" else (1.0, 25.0)
            res = []
            for i in range(len(days)):
                tr = trade(days, i, tick, D, W, tgt, cap)
                if tr:
                    res.append(((tr[2] - tr[1]) * tr[0] * pv - 2 * H.FEE))
            u = np.array(res)
            row[f"{n}_pf"] = round(float(u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)), 2) if len(u) else 0.0
            row[f"{n}_trades"] = len(u)
            row[f"{n}_win"] = round(float((u > 0).mean()), 3) if len(u) else 0.0
            row[f"{n}_net"] = round(float(u.sum())) if len(u) else 0
        rows.append(row)
        print(row, flush=True)
    df = pd.DataFrame(rows)
    df["passes"] = (df[[f"{n}_pf" for n in sets]] > 1).all(axis=1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    txt = df.to_string(index=False) + f"\npass all three: {int(df.passes.sum())} of {len(df)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
