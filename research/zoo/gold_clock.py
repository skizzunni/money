# ruff: noqa: E501
"""Docs 238: gold's clock (2026-12-09, the user: "keep testing new ideas"). Gold's return has been found to come in
Asian / London hours and to fade in New York hours (e.g. Caminschi and Heaney 2014 on the London fix; the "gold
overnight drift"). Section 226 tested NQ's overnight drift (rejected) and section 37 ships gold's overnight move carried
into the COMEX morning; holding gold by the clock is new. Take Profit Trader's trading day runs 18:00-16:55, so a hold
from the evening into the morning is inside one day.

Rules fixed before running (spot gold 1-minute 2009 - Mar 2025 at today's $4,500 level; MGC $10 a point, tick 0.1,
$0.62 a side, a tick of slippage in and out; every trading day, 1 contract):
- Windows (New York): long 18:05-03:00 (Asia), long 03:00-08:20 (London morning), long 18:05-08:20 (both), short
  08:20-13:30 (COMEX hours), short 10:00-13:30 (after the London PM fix), long 13:30-16:50.
- In at the first bar's open at or after the start (within 10 minutes), out at the end bar's open; no stop, or a stop
  0.5% from the entry (a tick worse when hit, at the bar's open if it opens past).
Grid 12 (6 windows x 2 stops). Pass: PF > 1 on 2009-17 and 2018 - Mar 2025, and on Yahoo's GC=F 5-minute bars of the
last 60 days (shown). A pass goes to the account test beside band + gold carry.

    ZOO_DATA=<data dir> python zoo/gold_clock.py [<GC=F 5m json>]   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import stoch_scalp as SS  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage234_gold_clock.csv")
WINDOWS = {"asia_long": (1, 1085, 180), "london_long": (1, 180, 500), "night_long": (1, 1085, 500),
           "comex_short": (-1, 500, 810), "postfix_short": (-1, 600, 810), "late_long": (1, 810, 1010)}


def run(df, side, a, b, stop, tick=0.1, pv=10.0):
    ix = df.index
    m = np.asarray(ix.hour * 60 + ix.minute)
    day = np.asarray((ix + pd.Timedelta(hours=6)).date)  # the trading day (18:00 the evening before)
    o, h, lo = (df[k].to_numpy() for k in ("open", "high", "low"))
    rel = (m - 1080) % 1440  # minutes since 18:00
    ra, rb = (a - 1080) % 1440, (b - 1080) % 1440
    rows = []
    starts = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    ends = np.r_[starts[1:], len(day)]
    for s0, s1 in zip(starts, ends, strict=True):
        r = rel[s0:s1]
        i = np.searchsorted(r, ra)
        j = np.searchsorted(r, rb)
        if i >= len(r) or r[i] >= ra + 10 or j >= len(r) or r[j] >= rb + 10 or j <= i:
            continue
        i, j = s0 + i, s0 + j
        e = o[i] + side * tick
        x = o[j] - side * tick
        if stop:
            st = e * (1 - side * stop)
            hit = (lo[i:j] <= st) if side > 0 else (h[i:j] >= st)
            if hit.any():
                k = i + int(np.argmax(hit))
                x = ((min(o[k], st) if side > 0 else max(o[k], st)) if k > i else st) - side * tick
        rows.append((day[s0], ix[i], (x - e) * side * pv - 2 * 0.62))
    return pd.DataFrame(rows, columns=["d", "t", "usd"])


def main(yahoo=None):
    data = SS.load()
    sets = {"gold_2009_17": data["gold_2009_17"][0], "gold_2018_25": data["gold_2018_25"][0]}
    if yahoo:
        import supply_demand_checks as C
        sets["gc_yahoo_60d"] = C.yj(yahoo)
    rows = []
    for (w, (side, a, b)), stop in itertools.product(WINDOWS.items(), (0.0, 0.005)):
        row = dict(window=w, stop=stop)
        for n, df in sets.items():
            r = run(df, side, a, b, stop)
            for k, v in SS.stats(r.assign(t=r.t)).items():
                row[f"{n}_{k}"] = v
            if n.startswith("gold"):
                yr = r.groupby(r.t.map(lambda x: x.year)).usd.sum()
                row[f"{n}_years_up"] = f"{int((yr > 0).sum())}/{len(yr)}"
        rows.append(row)
        print(row, flush=True)
    df = pd.DataFrame(rows)
    df["passes"] = (df.gold_2009_17_pf > 1) & (df.gold_2018_25_pf > 1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["window", "stop"] + [c for c in df.columns if c.endswith(("_pf", "_trades", "_net", "_years_up"))] + ["passes"]
    txt = df[cols].to_string(index=False) + f"\npass (both gold periods): {int(df.passes.sum())} of {len(df)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


def account_check():
    """Docs 238, fixed before running (3 of 12 passed on both gold periods; the pick by the usual rule, the highest
    2009-17 PF: asia_long, no stop): beside band + gold carry on 12-month starts, sized like the gold leg (the profit
    steps); no overlap with the carry (it ends at 03:00); 2011-14 with this as the only extra. Added only if no set
    loses more starts and the median rises on dev, unseen and 2011-14."""
    import pickle

    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import harness as H
    import iq_orb_checks as Q
    import iqcapital as IQ
    data = SS.load()
    side, a, b = WINDOWS["asia_long"]
    z = pd.concat([run(data[k][0], side, a, b, 0.0) for k in ("gold_2009_17", "gold_2018_25")])
    print(f"asia_long trades: {len(z)}, ${z.usd.sum():,.0f} at 1 MGC", flush=True)
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        dset = {x["d"] for x in days}
        lt = z[z.d.isin(dset)][["d", "usd"]]
        for lab, ex in (("shipped", g), ("+ asia_long", lt if g is None else pd.concat([g, lt]))):
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:12s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}  (asia alone: {len(lt)} days, ${lt.usd.sum():,.0f} at 1 MGC)", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
elif __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
