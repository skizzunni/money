# ruff: noqa: E501
"""Docs 210: docs 201's pre-registered account test for the NQ / ES lead pair, run on the 14-year index history in
place of the MES export it waited for (2026-12-04).

As pre-registered in nq_es_pair_account.py (2026-11-30): the pair "follow" (nq_es_spread.run, k 2.0 and 1.5, no stop,
one pair a day) at half and full size of 1 MNQ-notional per shipped contract, added to the shipped strategy (FOMC days
off) in harness.account (fresh 50K starts every month, 12 months, the $2,000 trailing floor, the shipped steps, the
$600 day stop, the news rule); adopted only if on every set: no more starts lost than shipped, the median higher and
the 10th percentile not lower, AND the pair alone PF > 1 in each half.
Changed, and why (fixed before running): the pair's prices are histdata's index CFDs (docs 210: clock fixed, NQ scaled
month by month as the futures set, ES raw as the ES set), the shipped strategy's are the futures sets themselves (dev
2015-19, unseen 2020 - Mar 2025, the CFD's end); out at the 15:55 bar's open (MnqMesLeadPair.cs); the costs on 1.5 MES
a MNQ (the strategy's 2 MNQ / 3 MES whole contracts) as 201's own MES count on a scaled NQ against a raw ES runs to 6-9
MES a MNQ in 2015 prices and would charge each pair three times its real costs.

Result: fails (unseen 2020-25: 2-15 of 37 starts lost against 0). A follow-up fixed before running (docs 210): the
pair as its own strategy beside the bot (as MnqMesLeadPair.cs runs), at a fixed 1 or 2 MNQ-notional (not times the
bot's contracts), only once the account is +$3,500 or +$6,000 (the band's day stop and news rule do not stop it); k
1.5 / 2.0; 8 variants, adopted only if on both sets no start is lost, the median is higher and the 10th percentile not
lower.

    ZOO_DATA=<data dir> python research/zoo/nq_es_pair_account_long.py   (after nq_es_pair_long.py: pair_long_days.pkl)
"""
from __future__ import annotations

import inspect
import os
import pickle
import sys
import textwrap
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import nq_es_spread as N  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)


def account_pair():
    """harness.account with PAIR = [{date: $ of a 1-MNQ pair}, profit gate, fixed size] added after the bot's day."""
    src = textwrap.dedent(inspect.getsource(H.account)).replace("def account(", "def account_pair(")
    a = "            bal += day_pl\n"
    assert a in src
    src = src.replace(a, "            if not lost and PAIR[0] is not None and d in PAIR[0] and bal - 50000.0 >= PAIR[1]:\n"
                      "                day_pl += PAIR[0][d] * PAIR[2]\n"
                      "                lost = lost or bal + day_pl <= floor\n" + a)
    ns = dict(H.__dict__)
    ns["PAIR"] = [None, 0.0, 1.0]
    exec(src, ns)
    return ns


def stats(res):
    p = np.array([x[1] for x in res])
    return f"{len(res)} starts, lost {sum(x[0] for x in res)}, median ${np.median(p):,.0f}, p25 ${np.percentile(p, 25):,.0f}, p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f}"


def main() -> None:
    pdays_all = pickle.load(open(os.path.join(H.DATA, "pair_long_days.pkl"), "rb"))
    sets = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        d_all, s = sets[n]
        have = {x["d"] for x in pdays_all}
        d = [r for r in d_all if r["d"] in have]
        keep = {r["d"] for r in d}
        # the pair's 14-session average needs the sessions before the set: run on all CFD days, keep the set's dates
        t_all = {k: N.run(pdays_all, "follow", k, "none", exit_open=True, cost_mes=1.5) for k in (2.0, 1.5)}
        base = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        base = base[~base.d.isin(FOMC)].reset_index(drop=True)
        base["add"] = (B._stretch(d, base, 1.0) >= 1.5).astype(int)
        print(f"{n}: {len(d)} sessions with the pair's data ({d[0]['d']} to {d[-1]['d']})")
        acc = dict(steps=B.STEPS, day_stop=600.0, day_qty=B._news(d))
        print(f"  shipped:          {stats(H.account(base, d, **acc))}")
        for k, t in t_all.items():
            t = t[t.d.isin(keep)].reset_index(drop=True)
            half = len(t) // 2
            a_, b_ = t.usd.iloc[:half], t.usd.iloc[half:]
            daily = base.groupby("d").usd.sum().to_frame("b").join(t.groupby("d").usd.sum().to_frame("p"), how="outer").fillna(0)
            print(f"  pair k {k}: {len(t)} pairs, PF {N.pf(t.usd):.2f} (halves {N.pf(a_):.2f} / {N.pf(b_):.2f}), ${t.usd.sum():,.0f} a 1-MNQ pair, "
                  f"daily correlation with shipped {np.corrcoef(daily.b, daily.p)[0, 1]:.2f}")
            for size in (0.5, 1.0):
                x = t.copy()
                x["usd"] *= size
                x["bar"], x["side"], x["pts"], x["why"], x["add"] = 99, 0, 0.0, "pair", 0
                both = pd.concat([base, x[base.columns]]).sort_values(["d", "bar"], kind="stable").reset_index(drop=True)
                print(f"    + pair at {size:g}x: {stats(H.account(both, d, **acc))}")
        ns = account_pair()
        print("  follow-up: the pair on its own, fixed size, only once the account is ahead")
        for k, t in t_all.items():
            pd_ = t[t.d.isin(keep)].groupby("d").usd.sum().to_dict()
            for gate in (3500.0, 6000.0):
                for size in (1.0, 2.0):
                    ns["PAIR"][:] = [pd_, gate, size]
                    print(f"    k {k}, from +${gate:,.0f}, {size:g} MNQ pair: {stats(ns['account_pair'](base, d, **acc))}")


if __name__ == "__main__":
    main()
