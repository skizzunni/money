# ruff: noqa: E501
"""Docs 215: the whole toolbox on one 50K account (2026-12-07, the user: "there are more ways than one ... add multiple
ideas into one strategy ... work towards that goal"). Not one idea at a time: every piece that has an edge, stacked.

Pieces (all built or tested before): the shipped MNQ band + gap trade (FOMC days off, news rule, strong-break contract,
cushion guard, $600 day stop); the gold carry (MgcOvernightCarry, docs 37, at most 3 MGC); docs 205's 4 / 5 / 6
contract steps (+$6,000 / +$8,500 / +$11,000, the day stop x contracts / 3); docs 213's capped overnight-bias ORB at a
fixed 1 MNQ once the account is +$3,500 (not while guarded).
Configurations, fixed before running: C0 shipped; C1 + gold; C2 + 4/5/6; C3 + gold + 4/5/6; C4 C3 + ORB; C5 C2 + ORB.
Measured on dev 2015-19 and unseen 2020 - Jun 2025 (and 2011-14 on the CFD with docs 212's news stand-in, no gold):
starts lost, median, 10th percentile, worst, and the share of sessions traded / green. The recommendation is the
configuration with the highest median among those with no more starts lost than shipped on every set.

    ZOO_DATA=<data dir> python zoo/max_config.py   (from research/)
"""
import inspect
import os
import pickle
import sys
import textwrap
import warnings

import numpy as np

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import bad_runs as BR  # noqa: E402
import bench as B  # noqa: E402
import bigger_sizes as Z  # noqa: E402
import combine as C  # noqa: E402
import era_2011_account as E  # noqa: E402
import harness as H  # noqa: E402
import iq_orb_checks as Q  # noqa: E402
import iqcapital as IQ  # noqa: E402

S3 = B.STEPS + ((6000, 4), (8500, 5), (11000, 6))


def runs_max():
    src = textwrap.dedent(inspect.getsource(BR.runs))
    reps = [("        bal, high, lost = start, max(50000.0, start), False\n",
             "        bal, high, lost = start, max(50000.0, start), False\n        TR[:] = [0, 0]\n"),
            ("            day_pl, g = 0.0, (stday", "            ngold = 0\n            day_pl, g = 0.0, (stday"),
            ("                g = np.concatenate([exday[d], g]) if g is not None else exday[d]\n",
             "                g = np.concatenate([exday[d], g]) if g is not None else exday[d]\n                ngold = len(exday[d])\n"),
            ("if ds and day_pl <= -ds:", "if ds and day_pl <= -(ds if on else ds * max(1.0, q / 3.0)):"),
            ("day_pl += usd * (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= 1 else q)",
             "day_pl += usd * min(q, 3) if k_ < ngold else usd * (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= 1 else q)"),
            ("            bal += day_pl\n",
             "            if not lost and ORB[0] is not None and d in ORB[0] and bal - 50000.0 >= ORB[1] and not on:\n"
             "                day_pl += ORB[0][d] * ORB[2]\n"
             "                lost = lost or bal + day_pl <= floor\n"
             "            if day_pl != 0:\n                TR[0] += 1\n                TR[1] += day_pl > 0\n"
             "            bal += day_pl\n"),
            ("out.append(dict(lost=lost,", "out.append(dict(traded=TR[0] / max(1, len(seg)), green=TR[1] / max(1, len(seg)), lost=lost,")]
    for a, b in reps:
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(BR.__dict__)
    ns["ORB"], ns["TR"] = [None, 0.0, 1.0], [0, 0]
    exec(src, ns)
    return ns


def line(r):
    return (f"lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
            f"worst ${r.profit.min():,.0f}, traded {r.traded.mean():.0%} / green {r.green.mean():.0%} of sessions")


def main():
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    print(f"gold carry trades: {len(gold)} ({gold.d.min()} to {gold.d.max()})")
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    ns = runs_max()
    cfgs = (("C0 shipped", B.STEPS, False, False), ("C1 + gold", B.STEPS, True, False), ("C2 + 4/5/6", S3, False, False),
            ("C3 + gold + 4/5/6", S3, True, False), ("C4 + gold + 4/5/6 + ORB", S3, True, True), ("C5 + 4/5/6 + ORB", S3, False, True))
    res = {}
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = C.tables(days, sym)
        o = Q.orb.__wrapped__ if hasattr(Q.orb, "__wrapped__") else Q.orb
        ot = H.trades_of(o, days, sym, cap=100.0)
        ot = ot[~ot.d.isin(C.FOMC)]
        omap = ot.groupby("d").usd.sum().to_dict()
        print(f"{n}:")
        for lab, steps, g, orb in cfgs:
            if n == "2011-14" and g:
                continue
            top = max(q for _, q in steps)
            dq = proxy if n == "2011-14" else Z.news(days, top)
            ns["ORB"][:] = [omap if orb else None, 3500.0, 1.0]
            r = ns["runs"](t, days, steps, 600.0, dq, max_q=top, extra=gold if g else None, strong=st, guard=1500.0, strong_below=1000.0)
            res[(n, lab)] = r
            print(f"   {lab:24s}: {line(r)}", flush=True)
    base = {n: res[(n, "C0 shipped")].lost.sum() for n in ("dev", "unseen_nq", "2011-14")}
    ok = [lab for lab, *_ in cfgs if all(res.get((n, lab)) is None or res[(n, lab)].lost.sum() <= base[n] for n in base)]
    best = max(ok, key=lambda lab: res[("dev", lab)].profit.median() + res[("unseen_nq", lab)].profit.median())
    print(f"no more starts lost than shipped: {ok}\nhighest median among them (dev + unseen): {best}")


if __name__ == "__main__":
    main()
