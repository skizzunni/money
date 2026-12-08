# ruff: noqa: E501
"""Docs 223: a day profit cap for the Classic 50K Test (2026-12-08, the user: "any new ideas?"). The Test's 50%
consistency rule (docs 219): a day of half the total profit or more raises the target to more than twice that day; with
3 contracts about half the Tests have a $1,500+ day. A cap: no new MNQ entry once MnqCleanBand's own closed P/L for
the day is +$cap (as the C# would count it: gold is a separate strategy, and trades first); the trade that crosses it
keeps its full result. (First run counted gold's P/L toward the cap too; rerun before building, the same grid and test.)

Fixed before running: caps $1,000 / $1,200 / $1,400 against none, with 3 contracts from day one (docs 219's pick) and
2 from day one, the shipped guard, MNQ + gold on dev / unseen, MNQ alone on 2011-14 (eval_pass.tests). A cap is worth
adding only if its pass rate within 60 sessions is higher than no cap on every set, with no more Tests failed.

    ZOO_DATA=<data dir> python zoo/eval_cap.py   (from research/)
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
import eval_pass as EP  # noqa: E402
import harness as H  # noqa: E402
import iq_orb_checks as Q  # noqa: E402
import iqcapital as IQ  # noqa: E402

OUT = os.path.join("..", "verification", "zoo", "stage219_eval_cap.txt")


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
    gold = gold[~gold.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    res = {}
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = C.tables(days, sym)
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        g = None if n == "2011-14" else gold
        say(f"{n}:")
        for lab, steps in (("3 from day 1", ((0, 3),)), ("2 from day 1", ((0, 2), (3500, 3)))):
            for cap in (0.0, 1000.0, 1200.0, 1400.0):
                rows = EP.tests(t, days, steps, dq, extra=g, strong=st, max_q=3, day_cap=cap)
                s, p = EP.line(rows)
                fail = np.mean([x[0] == "fail" for x in rows])
                res[(n, lab, cap)] = (p, fail)
                say(f"   {lab} {'no cap' if not cap else f'cap ${cap:,.0f}':10s}: {s}")
    say("verdict (pass within 60 sessions higher than no cap on every set, no more failed):")
    for lab in ("3 from day 1", "2 from day 1"):
        for cap in (1000.0, 1200.0, 1400.0):
            ok = all(res[(n, lab, cap)][0] > res[(n, lab, 0.0)][0] and res[(n, lab, cap)][1] <= res[(n, lab, 0.0)][1] for n in ("dev", "unseen_nq", "2011-14"))
            d = ", ".join(f"{n} {res[(n, lab, cap)][0] - res[(n, lab, 0.0)][0]:+.0%}" for n in ("dev", "unseen_nq", "2011-14"))
            say(f"   {lab} cap ${cap:,.0f}: {'ADD' if ok else 'no'} ({d})")
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
