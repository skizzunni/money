# ruff: noqa
"""Docs 201: the MNQ-alone lead trade and the NQ / ES pair in 4,000 synthetic 12-month accounts (5-day blocks of the
458 paired sessions). Run from research/: ZOO_DATA=<data dir> python zoo/nq_es_lead_account.py"""
import os, pickle, sys, warnings
import numpy as np, pandas as pd
sys.path.insert(0, "zoo"); warnings.filterwarnings("ignore")
import nq_es_spread as N, bench as B, harness as H, strats as S
def single(days, k, stop):
    rows = []
    for i in range(14, len(days)):
        x = days[i]; mm, sp, a = x["mm"], x["sp"], x["nq"]
        for chk in N.CHECKS:
            j = int(np.searchsorted(mm, chk - 5))
            if j >= len(mm) - 1 or mm[j] != chk - 5: continue
            sig = np.mean([abs(days[q]["sp"][j]) for q in range(i - 14, i) if j < len(days[q]["sp"])])
            if not sig or abs(sp[j]) < k * sig: continue
            side = np.sign(sp[j]); e = j + 1; n0 = a["o"][e] + side * 0.25; px = None
            for q in range(e, len(mm)):
                if stop and ((side > 0 and a["l"][q] <= n0 - stop) or (side < 0 and a["h"][q] >= n0 + stop)):
                    px = n0 - side * stop - side * 0.25; break
                if mm[q] >= 955: px = a["c"][q] - side * 0.25; break
            if px is None: px = a["c"][-1] - side * 0.25
            rows.append((x["d"], side * (px - n0) * 2 - 1.24)); break
    return pd.DataFrame(rows, columns=["d", "usd"])
days = N.paired(); dates = [x["d"] for x in days]
FOMC = set(pd.to_datetime(pd.read_csv("fomc_dates.csv").date).dt.date)
sets = pickle.load(open(B.PK, "rb")); d, s = sets["unseen_nq"]
base = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", B.BAND))); base = base[~base.d.isin(FOMC)]
a = base.groupby("d").usd.sum().reindex(dates, fill_value=0.0).to_numpy()
print("\naccount check, fixed before running: 4,000 synthetic 12-month accounts (250 sessions drawn in 5-day blocks from the")
print("458 paired sessions), $2,000 trailing floor, the shipped steps 1 / 2 / 3 contracts from +$0 / +$2,000 / +$3,500 on")
print("each day's 1-contract P/L (an approximation: no intraday floor, no day stop, no extra contract); the MNQ-alone lead")
print("trade with the 100-point stop added on the same sizes. Passes only if the breach rate is not higher and the median up.")
def sim(daily, n=4000, seed=1):
    rng = np.random.default_rng(seed); L = len(daily); out = []
    for _ in range(n):
        idx = np.concatenate([np.arange(st, st + 5) % L for st in rng.integers(0, L, 50)])
        bal, high, lost = 0.0, 0.0, False
        for v in daily[idx]:
            q = 3 if bal >= 3500 else 2 if bal >= 2000 else 1
            bal += v * q
            if bal <= min(high - 2000, 0): lost = True; break
            high = max(high, bal)
        out.append((lost, bal))
    o = np.array(out); return o[:, 0].mean(), np.median(o[:, 1]), np.percentile(o[:, 1], 10)
r = sim(a); print(f"  shipped alone: breach {r[0]:.1%}, median ${r[1]:,.0f}, p10 ${r[2]:,.0f}")
print("  the pair (docs 201, follow, no stop, 1 MNQ-notional on the same sizes), for comparison:")
for k in (1.5, 2.0):
    t = N.run(days, "follow", k, "none"); b = t.groupby("d").usd.sum().reindex(dates, fill_value=0.0).to_numpy()
    r = sim(a + b); print(f"  + pair k {k}: breach {r[0]:.1%}, median ${r[1]:,.0f}, p10 ${r[2]:,.0f}")
    r = sim(a + b / 2); print(f"  + pair k {k} at half size: breach {r[0]:.1%}, median ${r[1]:,.0f}, p10 ${r[2]:,.0f}")
