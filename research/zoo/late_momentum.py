"""Docs 197: late-day momentum (Baltussen, Da, Lammers & Martens 2021, "Hedging demand and market intraday momentum"):
the move from the prior close (or today's open) to 15:00 / 15:30 predicts the rest of the session, as option
dealers' hedging pushes the same way into the close. Section 2 tested only the first half hour as the signal (Gao et
al.); the afternoon after the band's last entry (14:00) is unused. 2026-11-30, the user: "need more ideas".

Grid fixed before running (24 variants of research/zoo/strats.py imom): signal to 15:00 or 15:30 (in at that bar's
open, out at the 15:55 bar's close); from the prior close or today's open; only if the move is above 0 / 0.3% / 0.6%;
stop 40 / 80 points. Passes only with PF > 1 on all four sets (dev NQ 2015-19, unseen NQ 2020-25/06, ES, live MNQ)
and 100+ dev trades.

    ZOO_DATA=<data dir> python research/zoo/late_momentum.py
"""
from __future__ import annotations

import itertools
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402
import strats as S  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage189_late_momentum.csv")


def main() -> None:
    sets = H.load_sets()
    rows = []
    for se, fc, mv, sp in itertools.product((900, 930), (True, False), (0.0, 0.003, 0.006), (40.0, 80.0)):
        p = dict(sig_end=se, enter=se, exit_m=955, from_close=fc, min_move=mv, stop_pts=sp)
        row = dict(p)
        for name, (days, sym) in sets.items():
            t = H.trades_of(S.imom, days, sym, **p)
            s = H.summary(name, t, days)
            for key in ("pf", "trades", "net"):
                row[f"{name}_{key}"] = s.get(key, 0)
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 100)
    pd.set_option("display.width", 250)
    cols = ["sig_end", "from_close", "min_move", "stop_pts"]
    cols += [f"{s}_{k}" for s in names for k in ("pf", "trades", "net")]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in names:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all four (100+ dev trades): {int(df.passes.sum())} of {len(df)}")
    print("\nmedian PF by signal end:\n" + df.groupby("sig_end")[[f"{s}_pf" for s in names]].median().to_string())


if __name__ == "__main__":
    main()
