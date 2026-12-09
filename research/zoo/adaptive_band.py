# ruff: noqa: E501
"""Docs 230: re-picking the band's settings every month from recent results (2026-12-09; a TikTok the user sent,
@chart.traders "I don't think there's a better indicator": the invite-only TradingView indicator "Swift Algo X" on
NAS100 1-minute in bar replay, Buy / Sell labels with target and stop boxes at about 2.5-3R). Its page is gone (404);
the listing's own words (a search result): a "Volume-Drift Model with an integrated Brute-Force Optimization Engine"
that "runs 24 parallel historical simulations in the background" to pick its settings, with volatility bands from a
Z-score drift. The shipped band is a volatility-band breakout already; the claim to test is the re-picking: does
choosing the best of 24 settings on recent history, again and again, beat fixed settings? (Sections 68 and 91 picked
once on 2015-19 and checked 2020-25; a rolling re-pick is new.)

Rules fixed before running: the 24 settings are the shipped band (with the gap trade, FOMC days out) with band width k
0.8 / 1.0 / 1.2 x hard stop $150 / $200 x target 2 / 2.5 / 3R / none (the shipped 1.0 / $200 / 2.5R is one). At each
month's start, the setting with the best net (or PF) over the prior 3 / 6 / 12 months at 1 contract (needing that much
history) trades the month. Six rules. A rule passes if its net at 1 MNQ beats the shipped fixed setting's over the same
months on dev NQ 2015-19, unseen NQ 2020 - Jun 2025, unseen ES and 2011-14; a pass goes to the account test.

    ZOO_DATA=<data dir> python zoo/adaptive_band.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage226_adaptive_band.txt")
FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)
VARIANTS = [dict(k=k, hard=h, tp_r=t) for k, h, t in itertools.product((0.8, 1.0, 1.2), (150.0, 200.0), (2.0, 2.5, 3.0, 0.0))]
SHIPPED = VARIANTS.index(dict(k=1.0, hard=200.0, tp_r=2.5))


def tables(days, sym):
    out = []
    for v in VARIANTS:
        t = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", {**B.BAND, **v})))
        t = t[~t.d.isin(FOMC)].reset_index(drop=True)
        t["m"] = pd.to_datetime(t.d).dt.to_period("M")
        out.append(t)
    return out


def adaptive(ts, months, look, crit):
    """Per month from the look-th on: the variant with the best trailing net / PF; returns its trades and the picks."""
    by = [t.groupby("m").usd for t in ts]
    net = pd.DataFrame({i: g.sum() for i, g in enumerate(by)}).reindex(months).fillna(0.0)
    gp = pd.DataFrame({i: t.usd.clip(lower=0).groupby(t.m).sum() for i, t in enumerate(ts)}).reindex(months).fillna(0.0)
    gl = pd.DataFrame({i: (-t.usd.clip(upper=0)).groupby(t.m).sum() for i, t in enumerate(ts)}).reindex(months).fillna(0.0)
    picks, rows = {}, []
    for j in range(look, len(months)):
        w = slice(j - look, j)
        score = net.iloc[w].sum() if crit == "net" else gp.iloc[w].sum() / gl.iloc[w].sum().clip(lower=1e-9)
        best = int(score.idxmax())
        picks[months[j]] = best
        t = ts[best]
        rows.append(t[t.m == months[j]])
    return (pd.concat(rows) if rows else ts[0].iloc[:0]), picks


def pf(t):
    gp, gl = t.usd[t.usd > 0].sum(), -t.usd[t.usd < 0].sum()
    return gp / max(gl, 1e-9)


def main():
    import iq_orb_checks as Q
    with open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb") as f:
        zs = pickle.load(f)
    sets = {"dev": zs["dev"], "unseen_nq": zs["unseen_nq"], "unseen_es": zs["unseen_es"], "2011-14": (Q.cfd_sets(), "MNQ")}
    lines, res = [], {}
    for n, (days, sym) in sets.items():
        ts = tables(days, sym)
        months = pd.period_range(pd.Timestamp(days[0]["d"]).to_period("M"), pd.Timestamp(days[-1]["d"]).to_period("M"), freq="M")
        lines.append(f"{n}: the 24 fixed settings' net at 1 contract: best ${max(t.usd.sum() for t in ts):,.0f}, shipped ${ts[SHIPPED].usd.sum():,.0f} (rank {1 + sorted([-t.usd.sum() for t in ts]).index(-ts[SHIPPED].usd.sum())} of 24)")
        for look, crit in itertools.product((3, 6, 12), ("net", "pf")):
            a, picks = adaptive(ts, months, look, crit)
            live_m = months[look:]
            sh = ts[SHIPPED][ts[SHIPPED].m.isin(live_m)]
            res[(n, look, crit)] = (a.usd.sum(), sh.usd.sum())
            share = np.mean([p == SHIPPED for p in picks.values()]) if picks else 0
            lines.append(f"   look {look:2d} months, by {crit:3s}: adaptive ${a.usd.sum():,.0f} (PF {pf(a):.2f}, {len(a)} trades) vs shipped fixed ${sh.usd.sum():,.0f} (PF {pf(sh):.2f}) "
                         f"over the same {len(live_m)} months; picks the shipped setting {share:.0%} of months, {len(set(picks.values()))} different settings")
        print("\n".join(lines[-7:]), flush=True)
    lines.append("")
    for look, crit in itertools.product((3, 6, 12), ("net", "pf")):
        ok = all(res[(n, look, crit)][0] > res[(n, look, crit)][1] for n in sets)
        lines.append(f"look {look:2d} by {crit:3s}: beats the shipped fixed setting on all four sets: {ok}")
    print("\n".join(lines[-6:]))
    with open(OUT, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
