# ruff: noqa: E501
"""Docs 210: the NQ / ES lead pair (docs 201) on 14 years of history (2026-12-04, the user: "keep working until u find
something better"). Docs 201's pair was the one real new edge, but only on 3.9 years (2020-11 to 2024-07) and it waited
on more MES history. histdata's 1-minute Nasdaq 100 (NSXUSD) and S&P 500 (SPXUSD) index CFDs (Hugging Face
elthariel/histdata_fx_1m, UTC, Nov 2010 - Mar 2025) follow the futures intraday, so they give 2011-2019 the pair has
never seen.

Fixed before running:
- the data: 09:30-16:00 New York 5-minute bars (harness.rth5), days both have with the same bars; check first that the
  CFDs match the futures set on the overlap (5-minute returns' correlation with NQ / ES, and docs 201's rules on the
  overlap dates giving about the same trades and PF as on the futures);
- the rules: docs 201 unchanged (nq_es_spread.run: follow the lead, k 1.5 and 2.0, no stop, out at the 15:55 bar's
  open as the NinjaTrader strategy; both legs' fees and a tick of slippage a side);
- the test: 2011-2015 and 2016-2019 (never seen), 2020-11 to 2024-07 (the overlap), 2024-08 to 2025-03 (after the
  futures set); passes only with PF > 1 in both unseen stretches, then years and months for the account test.

    ZOO_DATA=<data dir> python research/zoo/nq_es_pair_long.py   (needs hf_nsx/ and hf_spx/ ticks.parquet, zoo_days.pkl)
"""
from __future__ import annotations

import os
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402
import nq_es_spread as P  # noqa: E402


def cfd_days(sub, scale=False):
    df = pd.read_parquet(os.path.join(H.DATA, sub, "ticks.parquet"))
    # The stamps are New York wall time stored as UTC-5 all year (found on the overlap: summer bars sit 60 minutes late,
    # correlation with the futures 0.999 after the fix); back to wall time, then to New York with its DST.
    wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)
    idx = wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT")
    df = df.set_index(idx)[["open", "high", "low", "close", "volume"]].astype(float)
    df = df[df.index.notna()]
    if scale:  # as the futures set (band_2011.cfd_days): each month x 30,661 / its first close
        f = (30661.0 / df.close.groupby(df.index.tz_localize(None).to_period("M")).transform("first")).to_numpy()
        for col in ("open", "high", "low", "close"):
            df[col] = ((df[col].to_numpy() * f) / 0.25).round() * 0.25
    return H.rth5(df)


def pair(nq, es):
    nq, es = {r["d"]: r for r in nq}, {r["d"]: r for r in es}
    out = []
    for d in sorted(set(nq) & set(es)):
        a, b = nq[d], es[d]
        if len(a["mm"]) != len(b["mm"]) or (a["mm"] != b["mm"]).any():
            continue
        sp = np.log(a["c"] / a["o"][0]) - np.log(b["c"] / b["o"][0])
        out.append(dict(d=d, mm=a["mm"], nq=a, es=b, sp=sp))
    return out


def check_match(cfd, fut):
    f = {x["d"]: x for x in fut}
    for key in ("nq", "es"):
        ra, rb = [], []
        for x in cfd:
            y = f.get(x["d"])
            if y is None or len(y["mm"]) != len(x["mm"]) or (y["mm"] != x["mm"]).any():
                continue
            ra.append(np.diff(np.log(x[key]["c"])))
            rb.append(np.diff(np.log(y[key]["c"])))
        ra, rb = np.concatenate(ra), np.concatenate(rb)
        print(f"  {key}: 5-minute returns on {len(ra)} common bars, correlation {np.corrcoef(ra, rb)[0, 1]:.3f}")


def stats(lab, u):
    return f"{lab}: {len(u)} pairs, win {np.mean(u > 0):.0%}, PF {P.pf(u):.2f}, ${u.sum():,.0f}"


def main() -> None:
    raw = pair(cfd_days("hf_nsx"), cfd_days("hf_spx"))
    cfd = pair(cfd_days("hf_nsx", scale=True), cfd_days("hf_spx"))  # NQ scaled, ES raw: as the futures set
    fut = P.paired()
    print(f"CFD paired sessions: {len(cfd)} ({cfd[0]['d']} to {cfd[-1]['d']}); futures paired: {len(fut)} ({fut[0]['d']} to {fut[-1]['d']})")
    print("Does the CFD data match the futures on the overlap?")
    check_match(raw, fut)
    lo, hi = fut[0]["d"], fut[-1]["d"]
    cut = [pd.Timestamp(s).date() for s in ("2016-01-01", "2020-01-01")]
    # First run (kept for the record): raw index prices, costs on 201's MES count. Raw 2011 prices are about an eighth
    # of today's, so the fixed costs weigh about eight times as much: not a fair test of the early years.
    # The fair runs: NQ scaled to today's level as the futures set; costs on a fixed 1.5 MES a MNQ (2 MNQ / 3 MES, the
    # strategy's default) on every year; and before costs (scale-free).
    for lab, kw, days in (("raw prices, 201's costs (unfair to old years)", {}, raw),
                          ("NQ scaled, costs at 1.5 MES a MNQ", dict(cost_mes=1.5), cfd),
                          ("before costs", dict(gross=True), cfd)):
        print(f"\n=== {lab} ===")
        for k in (1.5, 2.0):
            tf = P.run(fut, "follow", k, "none", exit_open=True, **kw)
            tc = P.run(days, "follow", k, "none", exit_open=True, **kw)
            ov = tc[(tc.d >= lo) & (tc.d <= hi)]
            both = tf.merge(ov, on="d", how="outer", suffixes=("_f", "_c"))
            same = both.usd_f.notna() & both.usd_c.notna()
            print(f"follow k {k}: futures {stats('2020-11..2024-07', tf.usd)}")
            print(f"   CFD same dates {stats('', ov.usd)}; same trade days {int(same.sum())} of {len(tf)} futures / {len(ov)} CFD, "
                  f"$ correlation {np.corrcoef(both.usd_f[same], both.usd_c[same])[0, 1]:.2f}")
            for lab2, m in (("2011-2015 (unseen)", tc.d < cut[0]), ("2016-2019 (unseen)", (tc.d >= cut[0]) & (tc.d < cut[1])),
                            ("2020-01..2020-10", (tc.d >= cut[1]) & (tc.d < lo)), ("2024-08..2025-03", tc.d > hi)):
                print("   " + stats(lab2, tc.usd[m]))
            tc["y"] = pd.to_datetime(tc.d).dt.year
            print("   by year: " + ", ".join(f"{y} {P.pf(g.usd):.2f} ${g.usd.sum():,.0f}" for y, g in tc.groupby("y")))
    with open(os.path.join(H.DATA, "pair_long_days.pkl"), "wb") as fh:
        pickle.dump(cfd, fh)


if __name__ == "__main__":
    main()
