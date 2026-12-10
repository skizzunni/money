# ruff: noqa: E501
"""Docs 243: the shipped band + gap trade by the size of the day's move (2026-12-10, a TikTok clip of a 10-NQ short
held through a -3% day). Day move = the RTH close vs the prior RTH close. usd is the harness's per-contract result
(1 MNQ, after costs); "short-first" counts traded days whose first trade was a short.

    ZOO_DATA=<data dir> python zoo/big_days.py   (from research/)
"""
import sys
import warnings

import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import combine as C  # noqa: E402
import iqcapital as IQ  # noqa: E402

BUCKETS = ((-1, -0.025, "<= -2.5%"), (-0.025, -0.015, "-2.5..-1.5%"), (-0.015, 0.015, "middle"), (0.015, 1, ">= +1.5%"))


def main():
    for k, (days, sym) in IQ.load().items():
        t, _ = C.tables(days, sym)
        closes = pd.Series({d["d"]: d["c"][-1] for d in days})
        ret = (closes / closes.shift(1) - 1).dropna()
        u = t.groupby("d").usd.sum().reindex(ret.index, fill_value=0.0)
        side = t.groupby("d").side.first().reindex(ret.index)
        for lo, hi, lab in BUCKETS:
            m = (ret > lo) & (ret <= hi)
            print(f"{k:10s} {lab:12s} days {m.sum():4d} traded {(u[m] != 0).sum():4d} short-first {(side[m] == -1).sum():4d}"
                  f"  usd/day {u[m].mean():7.1f}  total {u[m].sum():9.0f}")


if __name__ == "__main__":
    main()
