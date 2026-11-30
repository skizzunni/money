# ruff: noqa: E501
"""Docs 205: the 4 / 5 / 6 contract option with the gold carry on the same account (fixed before running): the shipped
gold carry (bad_runs.gold_trades, first in the day) beside MNQ; gold at most 3 contracts (as built: only MNQ gets the
new steps) or scaled like MNQ; the day stop $600 x max(1, contracts / 3) across both.
Output: verification/zoo/stage197_bigger_sizes_gold.txt.

    python zoo/bigger_sizes_gold.py <gold5.pkl>   (from research/)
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
import bad_runs as R  # noqa: E402
import bench as B  # noqa: E402
import bigger_sizes as Z  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402


def account_gold():
    src = textwrap.dedent(inspect.getsource(H.account)).replace("def account(", "def account_gold(")
    reps = [("if day_stop and day_pl <= -day_stop:", "if day_stop and day_pl <= -day_stop * max(1.0, q / 3.0):"),
            ("            day_pl = 0.0\n", "            day_pl = 0.0\n            ngold = 0\n"),
            ("                g = np.concatenate([exday[d], g]) if g is not None else exday[d]\n",
             "                g = np.concatenate([exday[d], g]) if g is not None else exday[d]\n                ngold = len(exday[d])\n"),
            ("                    day_pl += usd * (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= add_from_q else q)",
             "                    day_pl += usd * min(q, GOLDCAP[0]) if k_ < ngold else usd * (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= add_from_q else q)")]
    for a, b in reps:
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(H.__dict__)
    ns["GOLDCAP"] = [3]
    exec(src, ns)
    return ns


def main(gold_path):
    ns = account_gold()
    gold = R.gold_trades(gold_path)
    fomc = set(pd.to_datetime(pd.read_csv("fomc_dates.csv").date).dt.date)
    sets = pickle.load(open(B.PK, "rb"))
    data = {}
    for n in ("dev", "unseen_nq"):
        d, s = sets[n]
        t = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        t = t[~t.d.isin(fomc)].reset_index(drop=True)
        t["add"] = (B._stretch(d, t, 1.0) >= 1.5).astype(int)
        data[n] = (d, t)
    for cap_lab, cap in (("gold at most 3", 3), ("gold scaled too", 6)):
        ns["GOLDCAP"][0] = cap
        for lab, st in Z.SCHED.items():
            top = max(q for _, q in st)
            pool = []
            for d, t in data.values():
                pool += ns["account_gold"](t, d, steps=st, day_stop=600.0, day_qty=Z.news(d, top), max_q=top, extra=gold)
            p = np.array([x[1] for x in pool])
            print(f"  {cap_lab:15s} {lab:11s}: {len(pool)} starts, lost {sum(x[0] for x in pool)}, median ${np.median(p):,.0f}, "
                  f"p25 ${np.percentile(p, 25):,.0f}, p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f}")


if __name__ == "__main__":
    main(sys.argv[1])
