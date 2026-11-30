"""Docs 199: the prior week's and prior month's high / low and the band trades (2026-11-30, the user: "need more ideas
and more innovations"). Never tested here (sections 75 / 76 / 189 bucketed calendar days, yesterday's trend day and
the opening half hour; prior-day levels were in section 2's families).

Each shipped band trade (FOMC days off, as shipped) is bucketed by where its entry is against the prior calendar week's
(month's) high / low in the trade's own direction: "beyond" (a long above the prior week's high, a short below its
low: new ground), or "inside". Rules fixed before running: a bucket is skipped only if PF < 1 on dev AND unseen NQ
(and live not above 1.5); one more contract only if the bucket's PF is above the set's on dev, unseen and live, and
then only after the account test.

    python research/zoo/weekly_levels.py   (from the repo root)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def levels(days, freq):
    """Per day index: the prior period's (week 'W' / month 'M') high and low in that day's price scale, or None."""
    per = pd.PeriodIndex([pd.Timestamp(r["d"]) for r in days], freq=freq)
    hi = {}
    for i in range(len(days)):
        hi.setdefault(per[i], []).append(i)
    out = [None] * len(days)
    keys = sorted(hi)
    for a, b in zip(keys, keys[1:], strict=False):
        idx = hi[a]
        for i in hi[b]:
            s = days[i]["s"]
            h = max(days[j]["h"].max() * s / days[j]["s"] for j in idx)
            lo = min(days[j]["l"].min() * s / days[j]["s"] for j in idx)
            out[i] = (h, lo)
    return out


def main():
    sets = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq", "unseen_es", "live"):
        d, s = sets[n]
        t = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        t = t[(~t.d.isin(FOMC)) & (t.bar > 1)].reset_index(drop=True)
        idx = {r["d"]: i for i, r in enumerate(d)}
        line = [f"{n}: {len(t)} band trades, PF {pf(t.usd):.2f}"]
        for freq, lab in (("W", "week"), ("M", "month")):
            lv = levels(d, freq)
            b = []
            for r in t.itertuples():
                i = idx[r.d]
                if lv[i] is None:
                    b.append("none")
                    continue
                e = d[i]["o"][r.bar]
                b.append("beyond" if (r.side > 0 and e > lv[i][0]) or (r.side < 0 and e < lv[i][1]) else "inside")
            b = np.array(b)
            for k in ("beyond", "inside"):
                u = t.usd[b == k]
                line.append(f"{lab} {k}: {len(u)} PF {pf(u):.2f} ${u.sum():,.0f}")
        print(" | ".join(line))


if __name__ == "__main__":
    main()
