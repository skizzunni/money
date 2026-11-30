"""Docs 195: the shipped band + gap strategy on MES as well, beside MNQ on the same account (2026-11-30, the user:
"need more ideas and more innovations"). Never tested here before (section 35 tried gold / crude / the euro; 187 used
ES only as a confirmation).

Rules, fixed before running:
- MES trades: the shipped strategy (bench.GAP / bench.BAND, no FOMC days) on the unseen ES set (2020-11 to 2024-07,
  $5 a point, the same $200 hard stop and $600 day stop in dollars), sized like MNQ (the same 1 / 2 / 3 steps and the
  news rule, the day's contracts on both).
- The account: fresh 50K starts every month, 12 months, $2,000 trailing floor (harness.account), over the dates both
  sets have; MNQ alone against MNQ + MES (one day's trades in entry order, both under the one $600 day stop).
- Adopted only if: no more starts lost, the median 12 months higher, the 10th percentile not lower, AND the MES leg
  is PF > 1 on both halves of the ES window (to / from 2022-10). Also reported: the daily P/L correlation and the
  worst day.

    python research/zoo/mes_beside_mnq.py   (from the repo root)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)


def shipped(days, sym):
    t = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
    t = t[~t.d.isin(FOMC)].reset_index(drop=True)
    t["add"] = (B._stretch(days, t, 1.0) >= 1.5).astype(int)
    return t


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def stats(res):
    if not res:
        return "no 12-month window with 200+ sessions (the ES set has gaps: 458 sessions over 3.7 years)"
    p = np.array([x[1] for x in res])
    return (f"{len(res)} starts, lost {sum(x[0] for x in res)}, median ${np.median(p):,.0f}, "
            f"p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f}")


def main():
    sets = pickle.load(open(B.PK, "rb"))
    nq_days, _ = sets["unseen_nq"]
    es_days, _ = sets["unseen_es"]
    es_dates = {r["d"] for r in es_days}
    days = [r for r in nq_days if r["d"] in es_dates]
    keep = {r["d"] for r in days}
    tn = shipped(nq_days, "MNQ")
    tn = tn[tn.d.isin(keep)]
    te = shipped(es_days, "MES")
    te = te[te.d.isin(keep)]
    print(f"common sessions {len(days)} ({days[0]['d']} to {days[-1]['d']})")
    cut = pd.Timestamp("2022-10-01").date()
    for name, t in (("MNQ", tn), ("MES", te)):
        a, b = t[t.d < cut].usd, t[t.d >= cut].usd
        print(f"{name}: {len(t)} trades, PF {pf(t.usd):.2f}, net ${t.usd.sum():,.0f} (1 contract) | "
              f"to 2022-09 PF {pf(a):.2f} ${a.sum():,.0f} | from 2022-10 PF {pf(b):.2f} ${b.sum():,.0f}")
    dn = tn.groupby("d").usd.sum().reindex(sorted(keep), fill_value=0.0)
    de = te.groupby("d").usd.sum().reindex(sorted(keep), fill_value=0.0)
    both = (dn != 0) & (de != 0)
    print(f"daily P/L correlation (days both traded, {int(both.sum())}): {np.corrcoef(dn[both], de[both])[0, 1]:.2f}; "
          f"all days {np.corrcoef(dn, de)[0, 1]:.2f}")
    print(f"worst day 1 contract: MNQ ${dn.min():,.0f}, together ${(dn + de).min():,.0f}")
    tc = pd.concat([tn, te]).sort_values(["d", "bar"], kind="stable").reset_index(drop=True)
    acc = dict(steps=B.STEPS, day_stop=600.0, day_qty=B._news(days))
    print("MNQ alone:   " + stats(H.account(tn, days, **acc)))
    print("MNQ + MES:   " + stats(H.account(tc, days, **acc)))
    acc2 = dict(acc, day_stop=800.0)
    print("MNQ + MES, day stop $800: " + stats(H.account(tc, days, **acc2)))


if __name__ == "__main__":
    main()
