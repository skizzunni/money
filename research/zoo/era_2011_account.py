# ruff: noqa: E501
"""Docs 212: the shipped strategy's 50K account on 2011-2014 (2026-12-04, after docs 211). histdata's Nasdaq 100 CFD as
in band_2011.py (clock fixed, scaled as the futures set; no volume, so the VWAP stop is time-weighted).

Fixed before running, each step after the last one's result:
1. bad_runs.runs (fresh 50K starts every month, 12 months, $2,000 trailing floor, the shipped steps, $600 day stop,
   the strong-break contract, the cushion guard at $1,500 / strong-only under $1,000), FOMC days off, no news rule
   (the CFD has no 08:30 volume); the same on the CFD's 2015 - Mar 2025 dates as a check; the size schedules of docs 205
   and later 2 / 3 contract steps (+$2,500 / +$4,500 ... +$4,000 / +$7,000; 1 contract always).
2. Protections until the floor locks (+$2,000): no strong-break contract; a $400 day stop; both; the guard at $2,000.
   Adopted only with fewer 2011-14 starts lost, none lost on 2015-25 and the medians at most 10% lower.
3. The news rule from a price stand-in: the 08:30-08:34 average 1-minute range against 08:20-08:29 (the futures rule
   uses volume), its 2x / 3x / 6x cut-offs mapped to the same share of days as the futures' on 2015-25.

    ZOO_DATA=<data dir> python zoo/era_2011_account.py   (from research/; needs hf_nsx/ticks.parquet)
"""
import inspect
import os
import pickle
import sys
import textwrap
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import bad_runs as BR  # noqa: E402
import band_2011 as BB  # noqa: E402
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv("fomc_dates.csv").date).dt.date)
CUT = pd.Timestamp("2015-01-01").date()


def runs_opt():
    """bad_runs.runs with OPT: ds_pre (the day stop until +$2,000) and add_from (the strong-break contract from)."""
    src = textwrap.dedent(inspect.getsource(BR.runs))
    for a, b in (("ds = max(100.0, min(day_stop, share * cush)) if on else day_stop",
                  "ds = max(100.0, min(day_stop, share * cush)) if on else (OPT['ds_pre'] if bal - 50000.0 < 2000.0 else day_stop)"),
                 ("if len(ad) and q >= 1 else q)", "if len(ad) and q >= 1 and bal - 50000.0 >= OPT['add_from'] else q)")):
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(BR.__dict__)
    ns["OPT"] = dict(ds_pre=600.0, add_from=-1e9)
    exec(src, ns)
    return ns


def tables(d, s="MNQ"):
    t = H.trades_of(S.everyday, d, s, legs=BB.LEGS)
    st = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", {**B.BAND, "min_stretch": 1.5})))
    t, st = t[~t.d.isin(FOMC)].reset_index(drop=True), st[~st.d.isin(FOMC)].reset_index(drop=True)
    t["add"] = (B._stretch(d, t, 1.0) >= 1.5).astype(int)
    return t, st


def news_proxy(sets):
    df = pd.read_parquet(os.path.join(H.DATA, "hf_nsx", "ticks.parquet"))
    wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)
    df = df.set_index(wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT"))
    df = df[df.index.notna()]
    t = df.index
    m = t.hour * 60 + t.minute
    rng = df.high - df.low
    pre = rng[(m >= 500) & (m < 510)].groupby(t[(m >= 500) & (m < 510)].date).mean()
    at = rng[(m >= 510) & (m < 515)].groupby(t[(m >= 510) & (m < 515)].date).mean()
    rs = (at / pre.replace(0, np.nan)).dropna()
    fut = {x["d"]: x["news"][0] for n in ("dev", "unseen_nq") for x in sets[n][0]}
    common = [d for d in rs.index if d in fut and fut[d] == fut[d]]
    a, b = np.array([fut[d] for d in common]), rs[common].to_numpy()
    th = np.quantile(b, [np.mean(a < v) for v in (2, 3, 6)])
    fa = np.digitize(a, [2, 3, 6])
    fb = np.digitize(b, th)
    print(f"3. news stand-in: {len(common)} days with both, Spearman {pd.Series(a).corr(pd.Series(b), method='spearman'):.2f}; "
          f"cut-offs {np.round(th, 2)}; no-trade (2-3x) days {int((fa == 1).sum())}, both flag {int(((fa == 1) & (fb == 1)).sum())}; "
          f"6x+ days {int((fa == 3).sum())}, both {int(((fa == 3) & (fb == 3)).sum())}")

    def f(day, q):
        v = rs.get(day, np.nan)
        if v != v:
            return q
        if th[0] <= v < th[1]:
            return 0
        return min(q + 1, 3) if v >= th[2] else q
    return f


def line(r):
    return f"lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}"


def main():
    sets = pickle.load(open(B.PK, "rb"))
    cfd = BB.cfd_days()
    nonews = lambda day, q: q  # noqa: E731
    eras = {"2011-14 CFD": [x for x in cfd if x["d"] < CUT]}
    for n in ("dev", "unseen_nq"):
        eras[n] = sets[n][0]
    tab = {e: tables(d) for e, d in eras.items()}
    ns = runs_opt()

    def row(steps, guard=1500.0, news=None, ds_pre=600.0, add_from=-1e9, which=eras):
        ns["OPT"].update(ds_pre=ds_pre, add_from=add_from)
        out = []
        for e, d in which.items():
            t, st = tab[e]
            dq = news if news is not None else (nonews if e.startswith("2011") else B._news(d))
            out.append(f"{e}: " + line(ns["runs"](t, d, steps, 600.0, dq, strong=st, guard=guard, strong_below=1000.0 if guard else 0.0)))
        return " | ".join(out)

    print("1. the shipped account (futures sets with their news rule; 2011-14 without one)")
    print("   shipped, no guard: " + row(B.STEPS, guard=0.0))
    print("   shipped:           " + row(B.STEPS))
    for lab, st in (("2 / 3 at +2.5k / +4.5k", ((0, 1), (2500, 2), (4500, 3))), ("2 / 3 at +3k / +5k", ((0, 1), (3000, 2), (5000, 3))),
                    ("2 / 3 at +4k / +7k", ((0, 1), (4000, 2), (7000, 3))), ("1 contract always", ((0, 1),)),
                    ("docs 205 S3 (6 at +11k)", B.STEPS + ((6000, 4), (8500, 5), (11000, 6)))):
        print(f"   {lab:22s}: " + row(st))
    print("2. until the floor locks (+$2,000)")
    for lab, kw in (("no strong-break contract", dict(add_from=2000.0)), ("day stop $400", dict(ds_pre=400.0)),
                    ("both", dict(add_from=2000.0, ds_pre=400.0)), ("guard at $2,000", dict(guard=2000.0))):
        print(f"   {lab:24s}: " + row(B.STEPS, **kw))
    f = news_proxy(sets)
    for n in ("dev", "unseen_nq"):
        have = {x["d"] for x in sets[n][0]}
        c = [x for x in cfd if x["d"] in have]
        tab["CFD " + n] = tables(c)
        print(f"   CFD {n} (check): stand-in news " + row(B.STEPS, news=f, which={"CFD " + n: c}) + " | none " + row(B.STEPS, news=nonews, which={"CFD " + n: c}))
    print("   2011-14 CFD: stand-in news " + row(B.STEPS, news=f, which={"2011-14 CFD": eras["2011-14 CFD"]}))


if __name__ == "__main__":
    main()
