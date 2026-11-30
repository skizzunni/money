# ruff: noqa: E501
"""Docs 193: the Asia / London session-sweep model from the user's short video (2026-11-30), the parts docs 17 had
not tested: the change in order flow as an inverse fair value gap (or either that or a break of structure), and
entries all day rather than only the New York morning.

The video: "Wait for London session highs / lows or Asia session highs / lows to be swept. Look for a change in order
flow: break of structure, inverse fair value gap. Look for a continuation through a fair value gap or equilibrium.
Wait for confirmation and execute. Target the other highs or lows. Every weekday." (NASDAQ and S&P 500.)

Grid, fixed before running (48 variants of research/zoo/strats.py tjr): levels "sess" (Asia and London only, as said);
cof bos / ifvg / either; continuation eq / fvg; stop at the retrace / the sweep; target liq1 / liq2 (the other session
highs / lows and swings); entries until 12:00 (end 720) or 15:00 (end 900); window 12 bars; risk cap 150 points.
A variant passes only with PF > 1 on all four sets: dev NQ 2015-19, unseen NQ 2020-25/06, unseen ES, live MNQ.

    ZOO_DATA=<data dir> python research/zoo/session_sweep_allday.py
"""
from __future__ import annotations

import itertools
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402
import strats as S  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage185_session_sweep_allday.csv")
SETS = None


def _init():
    global SETS
    with open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb") as f:
        SETS = pickle.load(f)


def run(p):
    row = dict(p)
    for name, (days, sym) in SETS.items():
        t = H.trades_of(S.tjr, days, sym, levels="sess", window=12, cap=150.0, **p)
        s = H.summary(name, t, days)
        for k in ("pf", "trades", "days_traded", "net", "win"):
            row[f"{name}_{k}"] = s.get(k, 0)
    return row


def main() -> None:
    grid = [dict(cof=a, cont=b, stop_at=c, tgt=d, end=e) for a, b, c, d, e in
            itertools.product(("bos", "ifvg", "either"), ("eq", "fvg"), ("retrace", "sweep"), ("liq1", "liq2"), (720, 900))]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_init) as ex:
        rows = list(ex.map(run, grid))
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    sets = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in sets]] > 1).all(axis=1)
    pd.set_option("display.width", 250)
    cols = ["cof", "cont", "stop_at", "tgt", "end"] + [f"{s}_{k}" for s in sets for k in ("pf", "trades")]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in sets:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all four: {int(df.passes.sum())} of {len(df)}")
    by = df.groupby("cof")[[f"{s}_pf" for s in sets]].median()
    print("\nmedian PF by change-in-order-flow trigger:\n" + by.to_string())
    print("\nmedian PF by entry window:\n" + df.groupby("end")[[f"{s}_pf" for s in sets]].median().to_string())
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
