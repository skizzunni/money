# ruff: noqa: E501
"""Docs 204: the docs-201 lead pair out of sample (Jul 2024 - Nov 2026, after the ES set ends) and on more index pairs
(2026-11-30, the user: "more profitable, better trades and more trades"). Yahoo's hourly (2 years) and 5-minute (60
days) bars for NQ=F, ES=F, YM=F, RTY=F; Yahoo's data stays outside the repo (pass its directory).

Rules fixed before running:
- Hourly version (Yahoo's hourly bars start on the hour, so the 09:30 open is not a bar edge): the reference is the
  close of the 09:00-10:00 bar (about 10:00); checks at the closes of the 10:00, 11:00, 12:00 and 13:00 bars (11:00-
  14:00); the lead = ln(A / A ref) - ln(B / B ref); sigma its mean absolute value at that check over the 14 prior
  sessions; past k x sigma (k 1.5 / 2.0): follow (long the leader, short the laggard), one pair a day, in at that
  close (an hourly bar's close is the next one's open), out at the close of the 15:00-16:00 bar.
- 5-minute version: exactly research/zoo/nq_es_spread.py run() (09:30 open, checks every 30 minutes 10:00-14:00, in at
  the next open, out 15:55), on the last 60 days.
- Sizes: leg A one micro of A when A is NQ, else $50,000 of A; leg B the same dollars. Micros: MNQ $2 / point (tick
  0.25), MES $5 (0.25), MYM $0.50 (1), M2K $5 (0.1). Costs: $0.62 a side a contract, one tick of slippage a side, both
  legs (fractional contracts, as the research's dollar-neutral sizing).
- NQ-ES (docs 201's candidate) is confirmed out of sample if follow PF > 1 on the hourly 2024-26 data. A new pair
  counts only with follow PF > 1 in both halves of the hourly data AND on the 5-minute 60 days.

    python research/zoo/index_pairs_hourly.py <yahoo dir>
"""
from __future__ import annotations

import itertools
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import nq_es_spread as N  # noqa: E402

SPEC = {"NQ": (2.0, 0.25), "ES": (5.0, 0.25), "YM": (0.5, 1.0), "RTY": (5.0, 0.1)}  # $ / point, tick
NY = "America/New_York"


def load(d, sym, iv):
    r = json.load(open(os.path.join(d, f"{sym}=F_{iv}.json")))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    idx = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(NY)
    return pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close")}, index=idx).dropna()


def hourly_days(df):
    out = {}
    for d, g in df.groupby(df.index.date):
        h = g.index.hour
        if g.index.dayofweek[0] >= 5:
            continue
        need = {9, 10, 11, 12, 13, 15}
        if not need <= set(h):
            continue
        out[d] = {hh: float(g.close[h == hh].iloc[-1]) for hh in range(9, 16) if (h == hh).any()}
    return out


def legs(a, b, pa, pb):
    pva, ta = SPEC[a]
    pvb, tb = SPEC[b]
    qa = 1.0 if a == "NQ" else 50000.0 / (pva * pa)
    qb = qa * pva * pa / (pvb * pb)
    cost = 2 * 0.62 * (qa + qb) + 2 * (qa * ta * pva + qb * tb * pvb)
    return qa, qb, cost


def run_hourly(A, B, k):
    da, db = A, B
    dates = sorted(set(da) & set(db))
    hist = {c: [] for c in (10, 11, 12, 13)}
    rows = []
    for d in dates:
        x, y = da[d], db[d]
        sp = {c: np.log(x[c] / x[9]) - np.log(y[c] / y[9]) for c in (10, 11, 12, 13) if c in x and c in y}
        done = False
        for c in (10, 11, 12, 13):
            if done or c not in sp or len(hist[c]) < 14:
                continue
            sig = np.mean(np.abs(hist[c][-14:]))
            if sig and abs(sp[c]) >= k * sig and 15 in x and 15 in y:
                side = np.sign(sp[c])
                rows.append((d, side, x[c], y[c], x[15], y[15]))
                done = True
        for c, v in sp.items():
            hist[c].append(v)
    return rows


def pnl(rows, a, b):
    out = []
    for d, side, a0, b0, a1, b1 in rows:
        qa, qb, cost = legs(a, b, a0, b0)
        usd = side * (qa * SPEC[a][0] * (a1 - a0) - qb * SPEC[b][0] * (b1 - b0)) - cost
        out.append((d, usd))
    return pd.DataFrame(out, columns=["d", "usd"])


def five_min(d5, a, b, k):
    def days_of(df):
        m = df.index.hour * 60 + df.index.minute
        df = df[(m >= 570) & (m < 960)]
        o = {}
        for dd, g in df.groupby(df.index.date):
            if len(g) >= 76:
                o[dd] = {"d": dd, "mm": (g.index.hour * 60 + g.index.minute).to_numpy(), "o": g.open.to_numpy(),
                         "h": g.high.to_numpy(), "l": g.low.to_numpy(), "c": g.close.to_numpy()}
        return o
    A, B = days_of(d5[a]), days_of(d5[b])
    days = []
    for dd in sorted(set(A) & set(B)):
        x, y = A[dd], B[dd]
        if len(x["mm"]) == len(y["mm"]) and (x["mm"] == y["mm"]).all():
            days.append(dict(d=dd, mm=x["mm"], nq=x, es=y, sp=np.log(x["c"] / x["o"][0]) - np.log(y["c"] / y["o"][0])))
    rows = []
    for i in range(14, len(days)):
        x = days[i]
        for chk in N.CHECKS:
            j = int(np.searchsorted(x["mm"], chk - 5))
            if j >= len(x["mm"]) - 1 or x["mm"][j] != chk - 5:
                continue
            sig = np.mean([abs(days[q]["sp"][j]) for q in range(i - 14, i) if j < len(days[q]["sp"])])
            if not sig or abs(x["sp"][j]) < k * sig:
                continue
            side = np.sign(x["sp"][j])
            e = j + 1
            last = len(x["mm"]) - 1
            rows.append((x["d"], side, x["nq"]["o"][e], x["es"]["o"][e], x["nq"]["c"][last], x["es"]["c"][last]))
            break
    return pnl(rows, a, b)


def main(ydir: str) -> None:
    syms = ("NQ", "ES", "YM", "RTY")
    h = {s: hourly_days(load(ydir, s, "60m")) for s in syms}
    m5 = {s: load(ydir, s, "5m") for s in syms}
    print("hourly sessions: " + ", ".join(f"{s} {len(v)}" for s, v in h.items()) + f" ({min(h['NQ'])} to {max(h['NQ'])})")
    pairs = [("NQ", "ES"), ("NQ", "YM"), ("NQ", "RTY"), ("ES", "RTY"), ("ES", "YM"), ("YM", "RTY")]
    rows = []
    for (a, b), k in itertools.product(pairs, (1.5, 2.0)):
        t = pnl(run_hourly(h[a], h[b], k), a, b)
        cut = t.d.iloc[len(t) // 2] if len(t) else None
        x, y = (t[t.d < cut].usd, t[t.d >= cut].usd) if len(t) else (t.usd, t.usd)
        f = five_min(m5, a, b, k)
        rows.append(dict(pair=f"{a}-{b}", k=k, h_trades=len(t), h_pf=round(N.pf(t.usd), 2), h_net=round(t.usd.sum()),
                         h1_pf=round(N.pf(x), 2), h2_pf=round(N.pf(y), 2), h_worst=round(t.usd.min()) if len(t) else 0,
                         m5_trades=len(f), m5_pf=round(N.pf(f.usd), 2) if len(f) else np.nan, m5_net=round(f.usd.sum())))
    df = pd.DataFrame(rows)
    df["counts"] = (df.h1_pf > 1) & (df.h2_pf > 1) & (df.m5_pf > 1)
    pd.set_option("display.width", 250)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1])
