# ruff: noqa: E501
"""Docs 216: is docs 215's stack (C4: band + gap, gold, 4 / 5 / 6 contracts, the capped overnight-bias ORB from
+$3,500) a knife edge? Fixed before running (2026-12-07, the user: "until it's perfect, until there's 0 mistakes"):

  1. the ORB's settings one at a time around the shipped ones: start +$2,000 / +$5,000 (3,500), the stop cap 75 / 125
     points (100), ADX above 15 / 25 (20), the stop 0.25 / 0.35 ATR (0.3), the target 2.5x / 3.5x (3x);
  2. costs: every trade of every leg a tick worse on each side (MNQ $1 a contract, MGC $2 a contract a round trip),
     for the shipped strategy and the stack alike;
  3. the closest the account came to its floor (the lowest end-of-day cushion) for shipped and the stack.
  Pass: in 1 and 2, the stack (C4 on dev / unseen, C5 on 2011-14) loses no start, and its median beats the same stack
  without the ORB (C3 / C2) on every set.
  5. report only (run with "delta"): window by window, the stack with the ORB less the same stack without it.
  4. report only (104 sessions, too few for 12-month runs): 2026-06-29 to 2026-11-23 on MNQ, one path from $50,000 and
     one from $53,500 (where the ORB is on from the first day), shipped vs C5 (no gold data for 2026).

    ZOO_DATA=<data dir> python zoo/stack_stress.py   (from research/)
"""
import os
import pickle
import sys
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
import max_config as M  # noqa: E402
import orb_live as OL  # noqa: E402

OUT = os.path.join("..", "verification", "zoo", "stage213_stack_stress.txt")
LINES = []


def say(s):
    print(s, flush=True)
    LINES.append(s)


def runs_ns(partial=False):
    """max_config.runs_max, with the lowest end-of-day cushion; partial: one path from the set's first month to its end."""
    import inspect
    import textwrap
    ns = M.runs_max()
    if partial:
        rs = textwrap.dedent(inspect.getsource(M.runs_max)).replace(
            '    reps = [', '    reps = [("        if len(seg) < 200 or (idx.index[-1] < end - pd.DateOffset(days=10)):\\n            continue\\n", '
            '"        if s0 != sorted({x.to_period(\\"M\\").start_time for x in idx.index})[0]:\\n            continue\\n"),\n            ', 1)
        g = dict(M.__dict__)
        exec(rs, g)
        ns = g["runs_max"]()
    return ns


def tables(days, sym, extra_cost=0.0):
    t, st = C.tables(days, sym)
    if extra_cost:
        t = t.assign(usd=t.usd - extra_cost)
        st = st.assign(usd=st.usd - extra_cost)
    return t, st


def orb_map(days, sym, extra_cost=0.0, **p):
    ot = H.trades_of(OL.orb_live, days, sym, **p)
    ot = ot[~ot.d.isin(C.FOMC)]
    return (ot.usd - extra_cost).groupby(ot.d).sum().to_dict()


def run(ns, t, st, days, steps, dq, gold, omap, start_at=3500.0, start=50000.0):
    ns["ORB"][:] = [omap, start_at, 1.0]
    top = max(q for _, q in steps)
    return ns["runs"](t, days, steps, 600.0, dq, max_q=top, extra=gold, strong=st, guard=1500.0, strong_below=1000.0, start=start)


def line(r):
    return (f"lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
            f"worst ${r.profit.min():,.0f}, lowest cushion ${r.cush_lo.min():,.0f}")


def main():
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq", "live"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    ns = runs_ns()
    variants = [("shipped ORB", {}, 3500.0)] + [(f"start +${a:,.0f}", {}, a) for a in (2000.0, 5000.0)] + \
        [(f"cap {c:.0f}", {"cap": c}, 3500.0) for c in (75.0, 125.0)] + [(f"ADX {a:.0f}", {"adx_min": a}, 3500.0) for a in (15.0, 25.0)] + \
        [(f"stop {k} ATR", {"k": k}, 3500.0) for k in (0.25, 0.35)] + [(f"target {m}x", {"tmult": m}, 3500.0) for m in (2.5, 3.5)]
    ok = True
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        g = None if n == "2011-14" else gold
        dq = proxy if n == "2011-14" else Z.news(days, 6)
        dq3 = proxy if n == "2011-14" else Z.news(days, 3)
        say(f"{n}:")
        for cost in (0.0, 1.0):
            t, st = tables(days, sym, cost)
            gg = g.assign(usd=g.usd - 2 * cost) if g is not None else None
            base = run(ns, t, st, days, B.STEPS, dq3, None, None)
            without = run(ns, t, st, days, M.S3, dq, gg, None)
            lab0 = "C3 (gold + 4/5/6)" if g is not None else "C2 (4/5/6)"
            say(f"   costs +{cost:.0f} tick a side: C0 shipped        : {line(base)}")
            say(f"   costs +{cost:.0f} tick a side: {lab0:17s}: {line(without)}")
            for lab, p, sa in (variants if cost == 0 else variants[:1]):
                r = run(ns, t, st, days, M.S3, dq, gg, orb_map(days, sym, cost, cap=100.0, **p) if "cap" not in p else orb_map(days, sym, cost, **p), sa)
                good = r.lost.sum() <= base.lost.sum() and r.profit.median() > without.profit.median()
                ok &= bool(good)
                say(f"   costs +{cost:.0f} tick a side: + ORB {lab:12s}: {line(r)}{'' if good else '  <- FAILS'}")
    say(f"pass (1 and 2): {ok}")
    days, sym = sets["live"]
    nsp = runs_ns(partial=True)
    t, st = tables(days, sym)
    om = orb_map(days, sym, cap=100.0)
    say(f"4. 2026-06-29 to 2026-11-23 (report only; the ORB alone {len(om)} days, ${sum(om.values()):,.0f} at 1 MNQ):")
    for start in (50000.0, 53500.0):
        b = run(nsp, t, st, days, B.STEPS, Z.news(days, 3), None, None, start=start)
        s = run(nsp, t, st, days, M.S3, Z.news(days, 6), None, om, start=start)
        say(f"   from ${start:,.0f}: shipped ${b.profit.iloc[0]:,.0f} (lowest cushion ${b.cush_lo.iloc[0]:,.0f}); "
            f"4/5/6 + ORB ${s.profit.iloc[0]:,.0f} (lowest cushion ${s.cush_lo.iloc[0]:,.0f}); lost {bool(b.lost.iloc[0])} / {bool(s.lost.iloc[0])}")
    with open(OUT, "w") as fh:
        fh.write("\n".join(LINES) + "\n")


def deltas():
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    ns = runs_ns()
    say("5. window by window: the stack with the ORB less without it (C4 - C3; 2011-14 C5 - C2)")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        g = None if n == "2011-14" else gold
        dq = proxy if n == "2011-14" else Z.news(days, 6)
        for cost in (0.0, 1.0):
            t, st = tables(days, sym, cost)
            gg = g.assign(usd=g.usd - 2 * cost) if g is not None else None
            a = run(ns, t, st, days, M.S3, dq, gg, None)
            b = run(ns, t, st, days, M.S3, dq, gg, orb_map(days, sym, cost, cap=100.0))
            d = (b.profit - a.profit).to_numpy()
            say(f"   {n} costs +{cost:.0f}: the ORB helps {np.mean(d > 0):.0%} of {len(d)} windows, mean ${d.mean():+,.0f}, "
                f"median ${np.median(d):+,.0f}, worst ${d.min():+,.0f}, best ${d.max():+,.0f}")
    with open(OUT, "a") as fh:
        fh.write("\n".join(LINES) + "\n")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()
if __name__ == "__main__" and sys.argv[1:] == ["delta"]:
    deltas()
