# ruff: noqa: E501
"""Docs 201: an intraday NQ / ES spread (relative value), never tested here (2026-11-30, the user: "need more ideas and
more innovations"). Section 187 used ES only to confirm band entries.

The spread at a check: ln(NQ / NQ's 09:30 open) - ln(ES / ES's 09:30 open), NQ's lead over ES since the open; sigma:
its average absolute value at the same check over the 14 prior sessions both have.
Rules, fixed before running (12 variants; one pair a day): checks every 30 minutes 10:00-14:00 (the band's); when the
spread is past k sigma (k 1.0 / 1.5 / 2.0): "fade" (short the leader, long the laggard) or "follow" (the other way),
in at the next bar's open, both legs the same dollar size (1 MNQ against 2 x NQ / (5 x ES) MES, P/L in dollars of 1
MNQ's notional); out at 15:55, at the spread back to 0 (fade only), or with a stop once the spread moves 1 sigma
further against the trade ("1s") or never ("none"). Costs: $0.62 a side a contract and 1 tick of slippage a side on
both legs. Sets: the dates with both NQ and ES (2020-11 to 2024-07), halves to / from 2022-10; no live MES data.
Passes only with PF > 1 in both halves and 40+ trades in each.

    ZOO_DATA=<data dir> python research/zoo/nq_es_spread.py
"""
from __future__ import annotations

import itertools
import os
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

CHECKS = list(range(600, 841, 30))
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage193_nq_es_spread.csv")


def paired():
    with open(os.path.join(H.DATA, "zoo_days.pkl"), "rb") as f:
        s = pickle.load(f)
    nq = {r["d"]: r for r in s["unseen_nq"][0]}
    es = {r["d"]: r for r in s["unseen_es"][0]}
    out = []
    for d in sorted(set(nq) & set(es)):
        a, b = nq[d], es[d]
        if len(a["mm"]) != len(b["mm"]) or (a["mm"] != b["mm"]).any():
            continue
        sp = np.log(a["c"] / a["o"][0]) - np.log(b["c"] / b["o"][0])
        out.append(dict(d=d, mm=a["mm"], nq=a, es=b, sp=sp))
    return out


def run(days, mode, k, stop, exit_open=False, detail=None, cost_mes=None, gross=False):
    """One pair a day by the rules above; rows (date, $ after costs). exit_open (the NinjaTrader strategy's rule,
    ninjatrader/Strategies/MnqMesLeadPair.cs: flat BY 15:55): out at the 15:55 bar's open instead of its close. detail: a
    list that gets each pair's bars and both legs' prices (tests/test_ninjatrader_pair.py)."""
    rows = []
    for i in range(14, len(days)):
        x = days[i]
        mm, sp, a, b = x["mm"], x["sp"], x["nq"], x["es"]
        for chk in CHECKS:
            j = int(np.searchsorted(mm, chk - 5))  # the bar ending at the check
            if j >= len(mm) - 1 or mm[j] != chk - 5:
                continue
            sig = np.mean([abs(days[q]["sp"][j]) for q in range(i - 14, i) if j < len(days[q]["sp"])])
            if not sig or abs(sp[j]) < k * sig:
                continue
            side = -np.sign(sp[j]) if mode == "fade" else np.sign(sp[j])  # side on the spread (long NQ / short ES = +1)
            e = j + 1
            n0, e0 = a["o"][e], b["o"][e]
            mes = 2 * n0 / (5 * e0)
            s_in = np.log(n0 / a["o"][0]) - np.log(e0 / b["o"][0])
            xk = len(mm) - 1
            for q in range(e, len(mm)):
                s_now = sp[q]
                if mm[q] >= 955:
                    xk = q
                    break
                if mode == "fade" and side * s_now >= 0:
                    xk = q
                    break
                if stop == "1s" and side * (s_now - s_in) <= -sig:
                    xk = q
                    break
            if exit_open and mm[xk] >= 955:
                n1, e1 = a["o"][xk], b["o"][xk]
            else:
                n1 = a["o"][xk + 1] if xk + 1 < len(mm) else a["c"][xk]
                e1 = b["o"][xk + 1] if xk + 1 < len(mm) else b["c"][xk]
            if detail is not None:
                detail.append(dict(d=x["d"], side=int(side), check=int(mm[j] + 5), entry_mm=int(mm[e]), exit_mm=int(mm[xk]),
                                   n0=float(n0), e0=float(e0), n1=float(n1), e1=float(e1)))
            usd = side * ((n1 - n0) * 2 - (e1 - e0) * 5 * mes)
            cm = mes if cost_mes is None else cost_mes  # docs 210: a fixed MES count for the costs (whole contracts today)
            cost = 0.0 if gross else 2 * 0.62 * (1 + cm) + 2 * 0.25 * (2 + 5 * cm)
            rows.append((x["d"], usd - cost))
            break
    return pd.DataFrame(rows, columns=["d", "usd"])


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def main() -> None:
    days = paired()
    print(f"paired sessions: {len(days)} ({days[0]['d']} to {days[-1]['d']})")
    cut = pd.Timestamp("2022-10-01").date()
    rows = []
    for mode, k, stop in itertools.product(("fade", "follow"), (1.0, 1.5, 2.0), ("none", "1s")):
        t = run(days, mode, k, stop)
        a, b = t[t.d < cut].usd, t[t.d >= cut].usd
        rows.append(dict(mode=mode, k=k, stop=stop, trades=len(t), pf=round(pf(t.usd), 2), net=round(t.usd.sum()),
                         h1_n=len(a), h1_pf=round(pf(a), 2), h1_net=round(a.sum()), h2_n=len(b), h2_pf=round(pf(b), 2),
                         h2_net=round(b.sum()), win=round(float((t.usd > 0).mean()), 2)))
    df = pd.DataFrame(rows)
    df["passes"] = (df.h1_pf > 1) & (df.h2_pf > 1) & (df.h1_n >= 40) & (df.h2_n >= 40)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 250)
    print(df.to_string(index=False))
    print(f"pass both halves (40+ trades each): {int(df.passes.sum())} of {len(df)}")


if __name__ == "__main__":
    main()
