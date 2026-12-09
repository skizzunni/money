# ruff: noqa: E501
"""Docs 237: intraday periodicity (2026-12-09, the user: "keep testing new ideas"). Heston, Korajczyk and Sadka (2010,
"Intraday patterns in the cross-section of stock returns") find a half-hour's return repeats in the same half-hour on
later days, for weeks. Never tested here: the band trades breaks, not the clock.

Rules fixed before running (the five 5-minute sets: dev NQ 2015-19, unseen NQ 2020 - Jun 2025, unseen ES 2020-24,
2011-14 NQ (CFD), the live MNQ months; prices at today's level):
- 13 half-hours 09:30-16:00; a slot's return: its last bar's close against its first bar's open, in % of the open.
- The signal for a slot today: the mean of that slot's returns over the previous L days (L 20 / 60 / 250) and its
  t-statistic; a slot trades its mean's way when |t| >= T (1 / 2). L 1: every slot trades yesterday's same slot's way.
- In at the slot's first bar open, out at its last bar's close, a tick of slippage each way, $0.62 a side, no stop;
  1 contract; slots of a day traded independently (positions can follow each other, never overlap).
Grid 7: L 1 / 20 / 60 / 250 x T 1 / 2 (L 1: none). Pass: PF > 1 on all five sets; then the account test.

    ZOO_DATA=<data dir> python zoo/slot_periodicity.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage233_slot_periodicity.csv")
SLOTS = 13


def slot_table(days):
    """(dates, open px [n, 13], return % [n, 13]) with NaN where a slot's bars are missing."""
    n = len(days)
    op = np.full((n, SLOTS), np.nan)
    ret = np.full((n, SLOTS), np.nan)
    for i, d in enumerate(days):
        mm = np.asarray(d["mm"])
        for s in range(SLOTS):
            a, b = 570 + 30 * s, 570 + 30 * s + 25
            ia, ib = np.searchsorted(mm, a), np.searchsorted(mm, b)
            if ia < len(mm) and ib < len(mm) and mm[ia] == a and mm[ib] == b:
                op[i, s] = d["o"][ia]
                ret[i, s] = d["c"][ib] / d["o"][ia] - 1
    return [d["d"] for d in days], op, ret


def trades(days, sym, L, T):
    tick, pv = H.SPEC[sym]
    dates, op, ret = slot_table(days)
    rows = []
    for i in range(max(L, 1), len(days)):
        past = ret[i - L:i] if L > 1 else ret[i - 1:i]
        for s in range(SLOTS):
            if np.isnan(ret[i, s]):
                continue
            x = past[:, s]
            x = x[~np.isnan(x)]
            if L == 1:
                if len(x) != 1 or x[0] == 0:
                    continue
                side = 1 if x[0] > 0 else -1
            else:
                if len(x) < 0.8 * L:
                    continue
                sd = x.std(ddof=1)
                if not sd > 0:
                    continue
                t = x.mean() / (sd / np.sqrt(len(x)))
                if abs(t) < T:
                    continue
                side = 1 if t > 0 else -1
            pts = side * ret[i, s] * op[i, s] - 2 * tick
            rows.append((dates[i], s, side, pts * pv - 2 * H.FEE))
    return pd.DataFrame(rows, columns=["d", "slot", "side", "usd"])


def load():
    import iq_orb_checks as Q
    sets = pickle.load(open(B.PK, "rb"))
    out = {n: sets[n] for n in ("dev", "unseen_nq", "unseen_es")}
    out["2011-14"] = (Q.cfd_sets(), "MNQ")
    out["live"] = sets["live"]
    return out


GRID = [(1, 0.0)] + [(L, T) for L in (20, 60, 250) for T in (1.0, 2.0)]


def main():
    sets = load()
    rows = []
    for L, T in GRID:
        row = dict(L=L, T=T)
        for n, (days, sym) in sets.items():
            t = trades(days, sym, L, T)
            gp, gl = t.usd[t.usd > 0].sum(), -t.usd[t.usd < 0].sum()
            row[f"{n}_pf"] = round(float(gp / max(gl, 1e-9)), 2) if len(t) else 0.0
            row[f"{n}_trades"] = len(t)
            row[f"{n}_net"] = round(float(t.usd.sum()))
        rows.append(row)
        print(row, flush=True)
    df = pd.DataFrame(rows)
    names = list(sets)
    df["passes"] = (df[[f"{n}_pf" for n in names]] > 1).all(axis=1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    txt = df.to_string(index=False) + f"\npass all five: {int(df.passes.sum())} of {len(df)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
