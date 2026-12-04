# ruff: noqa: E501
"""Docs 211: the shipped strategy on 2011-2014, before the dev set (2026-12-04). histdata's Nasdaq 100 CFD (docs 210:
5-minute returns match the NQ futures at 0.999 once its clock is fixed) reaches back to Nov 2010; the shipped band
was built on 2015-19 and checked on 2020-25 and live, so 2011-14 is four years it has never seen.

Fixed before running: the shipped legs (gap trade bench.GAP, band bench.BAND, FOMC days off), 1 MNQ, the harness's
costs. The CFD has no volume, so the VWAP stop becomes the time-weighted average (strats._vwap's v = 1 fallback); how
much that changes the strategy is measured first on the futures 2015-25 (real volume against volume set to 1), and
the CFD is compared with the futures on 2015-25 day by day. Prices scaled as the futures set (research/nq_rolls.py
scaled: each New York calendar month x 30,661 / its first close, rounded to the tick), so the $200 stop means the same. No news rule (it needs the futures' 08:30 move). Passes
(the edge holds before 2015) if 2011-14 has PF > 1 and at least 3 of its 4 years up.

    ZOO_DATA=<data dir> python research/zoo/band_2011.py   (needs hf_nsx/ticks.parquet, as nq_es_pair_long.py)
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
import strats as S  # noqa: E402

REF, TICK = 30661.0, 0.25


def cfd_days():
    """histdata's NSXUSD on New York wall time (docs 210's clock fix), scaled month by month as the futures set."""
    df = pd.read_parquet(os.path.join(H.DATA, "hf_nsx", "ticks.parquet"))
    wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)
    df = df.set_index(wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT"))[["open", "high", "low", "close", "volume"]].astype(float)
    df = df[df.index.notna()]
    f = (REF / df.close.groupby(df.index.tz_localize(None).to_period("M")).transform("first")).to_numpy()
    for col in ("open", "high", "low", "close"):
        df[col] = ((df[col].to_numpy() * f) / TICK).round() * TICK
    df["volume"] = 0.0
    df["scale"] = f
    return H.rth5(df)

LEGS = (("gap_go", B.GAP), ("noise", B.BAND))
FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)


def run(days):
    t = H.trades_of(S.everyday, days, "MNQ", legs=LEGS)
    return t[~t.d.isin(FOMC)].reset_index(drop=True)


def line(lab, t, ndays):
    u = t.usd
    gp, gl = u[u > 0].sum(), -u[u < 0].sum()
    return f"{lab}: {len(u)} trades on {t.d.nunique()} of {ndays} days, win {np.mean(u > 0):.0%}, PF {gp / max(gl, 1e-9):.2f}, ${u.sum():,.0f}"


def by_year(t):
    t = t.assign(y=pd.to_datetime(t.d).dt.year)
    return ", ".join(f"{y} {g.usd[g.usd > 0].sum() / max(-g.usd[g.usd < 0].sum(), 1e-9):.2f} ${g.usd.sum():,.0f}" for y, g in t.groupby("y"))


def main() -> None:
    sets = pickle.load(open(B.PK, "rb"))
    fut = sets["dev"][0] + sets["unseen_nq"][0]
    flat = [dict(x, v=np.zeros_like(x["v"])) for x in fut]
    tf, tw = run(fut), run(flat)
    print("1. The futures 2015 - Jun 2025, real volume against none (the VWAP stop time-weighted):")
    print("   " + line("real volume", tf, len(fut)))
    print("   " + line("no volume  ", tw, len(fut)))
    m = tf.groupby("d").usd.sum().to_frame("a").join(tw.groupby("d").usd.sum().to_frame("b"), how="outer").fillna(0)
    print(f"   daily P/L correlation {np.corrcoef(m.a, m.b)[0, 1]:.2f}")
    cfd = cfd_days()
    tc = run(cfd)
    dates = {x["d"] for x in fut}
    ov = tc[tc.d.isin(dates)]
    print("2. The CFD on the futures' dates (2015 - Mar 2025):")
    print("   " + line("CFD    ", ov, len(dates)))
    print("   " + line("futures", tw[tw.d <= max(ov.d)], len(dates)))
    m = ov.groupby("d").usd.sum().to_frame("a").join(tw[tw.d <= max(ov.d)].groupby("d").usd.sum().to_frame("b"), how="outer").fillna(0)
    print(f"   daily P/L correlation {np.corrcoef(m.a, m.b)[0, 1]:.2f}")
    early = tc[pd.to_datetime(tc.d) < pd.Timestamp("2015-01-01")]
    nearly = sum(1 for x in cfd if x["d"] < pd.Timestamp("2015-01-01").date())
    print("3. Never seen, 2010-11 to 2014 (CFD):")
    print("   " + line("2011-2014", early, nearly))
    print("   by year: " + by_year(early))
    print("   (the CFD on all years: " + by_year(tc) + ")")


if __name__ == "__main__":
    main()
