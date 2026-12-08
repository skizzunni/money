# ruff: noqa: E501
"""Docs 218: how much to leave in the account before taking a payout (2026-12-08, the user: "any new ideas"). 217
sections measured the account's balance; the money is what comes out. Take Profit Trader PRO (third-party summaries of
its rules; its help center refuses automated reads): payouts from day one, daily, no maximum, 80% to the trader, only
from the balance above the $52,000 buffer (50K + the $2,000 drawdown). A payout lowers the balance, so the bot's size
(from the profit over $50,000) and its cushion fall with it.

Fixed before running: at each week's last session, take out everything above $50,000 + keep, keep in $2,000 (the
buffer: the most cash soonest), $3,500 (3 contracts stay), $6,000 / $8,500 / $11,000 (4 / 5 / 6 stay, with the steps
on), $15,000, or never. Cash over a 12-month start: 80% of the payouts plus 80% of what is above the buffer at the end;
a lost account keeps its payouts and loses the rest. Setups: shipped + gold (sizes 1-3) and + the 4 / 5 / 6 steps.
Measured on dev 2015-19 and unseen 2020-25 (2011-14 without gold). Pick: the highest median cash among the keep levels
with no more starts lost than never taking a payout, on every set; its 10th percentile reported beside it.

    ZOO_DATA=<data dir> python zoo/payouts.py   (from research/)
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
import max_config as M  # noqa: E402

OUT = os.path.join("..", "verification", "zoo", "stage214_payouts.txt")
KEEPS = (2000.0, 3500.0, 6000.0, 8500.0, 11000.0, 15000.0, None)


EXTRA = [
    ("            high = max(high, bal)\n",
     "            if WD[1] is not None and n_ < len(seg) and days[seg[n_]].isocalendar()[1] != d.isocalendar()[1] and bal > 50000.0 + WD[1]:\n"
     "                WD[0] += bal - (50000.0 + WD[1])\n"
     "                bal = 50000.0 + WD[1]\n"
     "            high = max(high, bal)\n"),
    ("        TR[:] = [0, 0]\n", "        TR[:] = [0, 0]\n        WD[0] = 0.0\n"),
    ("out.append(dict(traded=", "out.append(dict(wd=WD[0], traded="),
]


def runs_pay():
    """max_config.runs_max's account loop with a weekly payout of everything above $50,000 + WD[1] (None: never)."""
    src = textwrap.dedent(inspect.getsource(M.runs_max))
    for a, b in (("def runs_max():", "def runs_max_pay():"), ("    for a, b in reps:\n", "    reps += EXTRA\n    for a, b in reps:\n"),
                 ('    ns["ORB"], ns["TR"] = [None, 0.0, 1.0], [0, 0]\n', '    ns["ORB"], ns["TR"], ns["WD"] = [None, 0.0, 1.0], [0, 0], [0.0, None]\n')):
        assert a in src, a
        src = src.replace(a, b)
    g = dict(M.__dict__)
    g["EXTRA"] = EXTRA
    exec(src, g)
    return g["runs_max_pay"]()


def cash(r):
    """80% of the payouts, plus 80% of what is above the $52,000 buffer at the end if the account is still alive."""
    left = np.where(r.lost, 0.0, np.maximum(0.0, 50000.0 + r.profit - 52000.0))
    return 0.8 * (r.wd + left)


def main():
    lines = []

    def say(s):
        print(s, flush=True)
        lines.append(s)

    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]  # docs 218: no gold trade on FOMC days
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    ns = runs_pay()
    assert "WD" in ns
    res = {}
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        say(f"{n}:")
        for lab, steps in (("sizes 1-3", B.STEPS), ("+ 4/5/6", M.S3)):
            top = max(q for _, q in steps)
            dq = proxy if n == "2011-14" else Z.news(days, top)
            for keep in KEEPS:
                if keep is not None and keep > 3500 and steps is B.STEPS and keep not in (15000.0,):
                    continue
                ns["WD"][:] = [0.0, keep]
                ns["ORB"][:] = [None, 3500.0, 1.0]
                r = ns["runs"](t, days, steps, 600.0, dq, max_q=top, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
                c = cash(r)
                res[(n, lab, keep)] = (r, c)
                kl = "never" if keep is None else f"keep ${keep:,.0f}"
                say(f"   {lab:9s} {kl:13s}: lost {int(r.lost.sum())}/{len(r)}, cash median ${np.median(c):,.0f}, p10 ${np.quantile(c, .1):,.0f}, "
                    f"worst ${c.min():,.0f}, mean ${c.mean():,.0f}; paid out in-year median ${np.median(0.8 * r.wd):,.0f}")
    say("pick (no more starts lost than never, on every set; highest dev + unseen median cash):")
    for lab in ("sizes 1-3", "+ 4/5/6"):
        ok = [k for k in KEEPS if all((n, lab, k) in res and res[(n, lab, k)][0].lost.sum() <= res[(n, lab, None)][0].lost.sum()
                                      for n in ("dev", "unseen_nq", "2011-14"))]
        best = max(ok, key=lambda k: sum(np.median(res[(n, lab, k)][1]) for n in ("dev", "unseen_nq")))
        say(f"   {lab}: {'never' if best is None else f'keep ${best:,.0f}'} (eligible: {['never' if k is None else int(k) for k in ok]})")
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
