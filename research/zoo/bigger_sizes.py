# ruff: noqa: E501
"""Docs 205: 4 / 5 / 6 contracts once the cushion is large (2026-11-30, the user: "more profitable"; the user keeps 3
contracts unless they change it, so this ships OFF by default as MnqCleanBand's Step4At / Step5At / Step6At).

Fixed before running: the shipped strategy (FOMC days off, the news rule, the strong-break contract), fresh 50K starts
every month, 12 months, the $2,000 trailing floor (locked at $50,000); schedules S0 shipped 1 / 2 / 3 from +$0 /
+$2,000 / +$3,500; S1 adds 4 from +$6,000; S2 also 5 from +$8,500; S3 also 6 from +$11,000. As the bot runs it: the
extra contracts (strong break, big news) up to the schedule's top, and above 3 contracts the day stop $600 x contracts
/ 3. Also: the smallest cushion at the end of any day traded at 4+ contracts. Adopted as an option only with no start
lost. Verification: verification/zoo/stage197_bigger_sizes.txt (this script's last two blocks).

    python zoo/bigger_sizes.py   (from research/)
"""
import inspect
import pickle
import sys
import textwrap
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

SCHED = {"S0 shipped": B.STEPS, "S1 4@6k": B.STEPS + ((6000, 4),), "S2 5@8.5k": B.STEPS + ((6000, 4), (8500, 5)),
         "S3 6@11k": B.STEPS + ((6000, 4), (8500, 5), (11000, 6))}


def account_fn():
    """harness.account with the day stop x max(1, contracts / 3) and a record of the cushion on 4+ contract days."""
    src = textwrap.dedent(inspect.getsource(H.account)).replace("def account(", "def account_scaled(")
    a = "if day_stop and day_pl <= -day_stop:"
    b = "            bal += day_pl\n"
    assert a in src and b in src
    src = src.replace(a, "if day_stop and day_pl <= -day_stop * max(1.0, q / 3.0):")
    src = src.replace(b, b + "            if g is not None and q >= 4: MINC[0] = min(MINC[0], bal - floor); BIG[0] += 1\n")
    ns = dict(H.__dict__)
    ns["MINC"], ns["BIG"] = [1e9], [0]
    exec(src, ns)
    return ns


def news(d, top, nw=B.NEWS):
    sp = {x["d"]: x["news"][0] for x in d}

    def f(day, q):
        v = sp.get(day, np.nan)
        if np.isnan(v):
            return q
        if nw[0] <= v < nw[1]:
            return 0
        return min(q + 1, top) if v >= nw[2] else q
    return f


def main():
    fomc = set(pd.to_datetime(pd.read_csv("fomc_dates.csv").date).dt.date)
    sets = pickle.load(open(B.PK, "rb"))
    ns = account_fn()
    data = {}
    for n in ("dev", "unseen_nq"):
        d, s = sets[n]
        t = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        t = t[~t.d.isin(fomc)].reset_index(drop=True)
        t["add"] = (B._stretch(d, t, 1.0) >= 1.5).astype(int)
        data[n] = (d, t)
    for lab, st in SCHED.items():
        top = max(q for _, q in st)
        pool, per, minc, big = [], {}, 1e9, 0
        for n, (d, t) in data.items():
            ns["MINC"][0], ns["BIG"][0] = 1e9, 0
            r = ns["account_scaled"](t, d, steps=st, day_stop=600.0, day_qty=news(d, top), max_q=top)
            per[n] = r
            pool += r
            minc, big = min(minc, ns["MINC"][0]), big + ns["BIG"][0]
        p = np.array([x[1] for x in pool])
        print(f"{lab:11s}: {len(pool)} starts, lost {sum(x[0] for x in pool)}, median ${np.median(p):,.0f}, p25 ${np.percentile(p, 25):,.0f}, "
              f"p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f} | "
              + " | ".join(f"{n} median ${np.median([x[1] for x in r]):,.0f}" for n, r in per.items())
              + (f" | {big} days at 4+ contracts, smallest cushion then ${minc:,.0f}" if big else ""))


if __name__ == "__main__":
    main()
