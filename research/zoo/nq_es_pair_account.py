# ruff: noqa: E501
"""Docs 201: the real account test for the NQ / ES lead pair, ready for the user's MES 1-minute export.

Pre-registered (2026-11-30, before any MES history arrives): the pair "follow" (research/zoo/nq_es_spread.py run(), k
2.0 and 1.5, no stop, one pair a day, out 15:55) at half and full size of 1 MNQ-notional per shipped contract, added to
the shipped strategy (FOMC days off) in harness.account (fresh 50K starts every month, 12 months, $2,000 trailing floor,
the shipped steps, the $600 day stop, the news rule) on the sessions where both NQ and MES exist. Adopted only if, on
every set with 12-month windows: no more starts lost than shipped, the median higher and the 10th percentile not lower,
AND the pair alone PF > 1 in each half of the MES history.

Inputs: NinjaTrader exports ("yyyyMMdd HHmmss;open;high;low;close;volume", UTC bar ends, as research/mnq_bars.py), one
or more MES files (per contract or continuous; per session the file with the most 09:30-16:00 volume is used, so a
roll never mixes contracts within a day). Use real (unadjusted) prices: a back-adjusted continuous series shifts the
price level, which distorts the percentage spread and the MES leg's size (a dry run on back-adjusted ES gave $90k
instead of $5,730). NQ comes from the scratchpad NQ set (to 2025-06) and the MNQ exports after.

    ZOO_DATA=<data dir> python research/zoo/nq_es_pair_account.py MES_*.txt

Dry run (2026-11-30) on the ES set written out in NinjaTrader's format: reproduces docs 201 (k 2.0: 132 trades,
PF 1.83, $5,730; k 1.5: 215, PF 1.34, $4,961); no account windows yet (the ES set's gaps).
"""
from __future__ import annotations

import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import mnq_bars as M  # noqa: E402
import nq_es_spread as N  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)


def mes_days(paths: list[str]) -> dict:
    """Per session the RTH 5-minute day record from the file with the most RTH volume that session."""
    best = {}
    for p in paths:
        df = M.load(p)
        for r in H.rth5(df):
            v = float(np.nansum(r["v"]))
            if r["d"] not in best or v > best[r["d"]][0]:
                best[r["d"]] = (v, r)
    return {d: r for d, (_, r) in best.items()}


def pair_days(nq_days: list, es: dict) -> list:
    out = []
    for a in nq_days:
        b = es.get(a["d"])
        if b is None or len(a["mm"]) != len(b["mm"]) or (a["mm"] != b["mm"]).any():
            continue
        out.append(dict(d=a["d"], mm=a["mm"], nq=a, es=b, sp=np.log(a["c"] / a["o"][0]) - np.log(b["c"] / b["o"][0])))
    return out


def stats(res):
    if not res:
        return "no 12-month window with 200+ sessions"
    p = np.array([x[1] for x in res])
    return f"{len(res)} starts, lost {sum(x[0] for x in res)}, median ${np.median(p):,.0f}, p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f}"


def main(paths: list[str]) -> None:
    es = mes_days(paths)
    print(f"MES sessions: {len(es)} ({min(es)} to {max(es)})")
    sets = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq", "live"):
        d_all, s = sets[n]
        pdays = pair_days(d_all, es)
        if len(pdays) < 60:
            print(f"{n}: {len(pdays)} paired sessions, too few")
            continue
        keep = {x["d"] for x in pdays}
        d = [r for r in d_all if r["d"] in keep]
        base = H.trades_of(S.everyday, d, s, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        base = base[~base.d.isin(FOMC)].reset_index(drop=True)
        base["add"] = (B._stretch(d, base, 1.0) >= 1.5).astype(int)
        print(f"{n}: {len(pdays)} paired sessions ({pdays[0]['d']} to {pdays[-1]['d']})")
        acc = dict(steps=B.STEPS, day_stop=600.0, day_qty=B._news(d))
        print(f"  shipped: {stats(H.account(base, d, **acc))}")
        for k in (2.0, 1.5):
            t = N.run(pdays, "follow", k, "none")
            half = len(t) // 2
            a_, b_ = t.usd.iloc[:half], t.usd.iloc[half:]
            print(f"  pair k {k}: {len(t)} trades PF {N.pf(t.usd):.2f} (halves {N.pf(a_):.2f} / {N.pf(b_):.2f}), ${t.usd.sum():,.0f}")
            for size in (0.5, 1.0):
                x = t.copy()
                x["usd"] *= size
                x["bar"], x["side"], x["pts"], x["why"], x["add"] = 99, 0, 0.0, "pair", 0
                both = pd.concat([base, x[base.columns]]).sort_values(["d", "bar"], kind="stable").reset_index(drop=True)
                print(f"    + pair at {size:g}x: {stats(H.account(both, d, **acc))}")


if __name__ == "__main__":
    main(sys.argv[1:])
