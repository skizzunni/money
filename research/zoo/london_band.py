# ruff: noqa: E501
"""Docs 198: the shipped noise band on MNQ's London session (03:00-09:25 New York), never tested before (2026-11-30,
the user: "need more ideas and more innovations"). Section 35 ran the band on other markets' main sessions; 176 / 177
used the overnight move and range only as filters for the New York band. A London-session band would add trades in
hours the bot now sits out, and is flat before New York opens (no overnight hold).

How: the 1-minute bars' clock is moved 6.5 hours, so 03:00-09:30 New York becomes the harness's 09:30-16:00 and the
shipped band runs unchanged on it: the band from the 03:00 open and the prior London session's close, checks every 30
minutes 03:30-07:30 (the shipped 10:00-14:00), the $200 hard stop, break-even, the 2.5x target, the trend filter, out
at 09:25 (the shipped 15:55) or 08:25, before the 08:30 releases (exit_at 895). No news rule, no gap trade.

Grid fixed before running: k 1.0 (shipped) / 0.8; out at 09:25 / 08:25. Passes only with PF > 1 on all four sets (dev
NQ 2015-19, unseen NQ 2020-25/06, ES 2020-24, live MNQ Jun-Nov 2026) and 100+ dev trades; a pass then goes to the
account test beside the shipped strategy.

    ZOO_DATA=<data dir> python research/zoo/london_band.py
"""
from __future__ import annotations

import itertools
import os
import sys
import warnings

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

SHIFT = pd.Timedelta(minutes=390)  # 03:00 New York -> the harness's 09:30
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage190_london_band.csv")


def london(df: pd.DataFrame) -> list[dict]:
    d = df.copy()
    d.index = d.index.tz_convert(H.NY) + SHIFT
    return H.rth5(d)


def sets() -> dict:
    import mnq_bars as M
    nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))
    nq = nq[nq.index < pd.Timestamp("2025-07-01", tz=H.NY)]
    nd = london(nq)
    es = pd.read_parquet(os.path.join(H.DATA, "es", "es_continuous_1m.parquet"))[["open", "high", "low", "close", "volume"]]
    sep = M.load(os.path.join(H.DATA, "MNQ_09-26.Last.txt"))
    dec = M.load(os.path.join(H.DATA, "MNQ_12-26_nt_to_1117.Last.txt"))
    mnq, _ = M.traded_series(sep, dec)
    return {"dev": ([r for r in nd if r["d"].year <= 2019], "MNQ"),
            "unseen_nq": ([r for r in nd if r["d"].year >= 2020], "MNQ"),
            "unseen_es": (london(es), "MES"),
            "live": (london(mnq), "MNQ")}


def main() -> None:
    ss = sets()
    for k, (v, _) in ss.items():
        print(f"{k}: {len(v)} London sessions, {v[0]['d']} to {v[-1]['d']}")
    rows = []
    for kk, ex in itertools.product((1.0, 0.8), (955, 895)):
        p = dict(B.BAND, k=kk, exit_at=ex)
        row = dict(k=kk, out="09:25" if ex == 955 else "08:25")
        for name, (days, sym) in ss.items():
            t = H.trades_of(S.noise, days, sym, **p)
            s = H.summary(name, t, days)
            for key in ("pf", "trades", "net", "win", "days_traded"):
                row[f"{name}_{key}"] = s.get(key, 0)
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 100)
    pd.set_option("display.width", 250)
    print(df[["k", "out"] + [f"{s}_{x}" for s in names for x in ("pf", "trades", "net")] + ["passes"]].to_string(index=False))


if __name__ == "__main__":
    main()
