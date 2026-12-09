# ruff: noqa: E501
"""Docs 231: the stochastic crossover scalp ("LongShort PRO v2", 2026-12-09; a TikTok screen recording the user sent:
"The best indicator that I know", TradingView's "LongShort PRO v2" on spot gold (TVC) 1-minute around 03:00 New York,
Nov 6 2026; its settings on screen: the signal on the 1-minute and 30-second timeframes, LONG when %K crosses %D
below 20, SHORT when it crosses down above 80, both directions, stop loss 0.1%, take profit 0.2%; its table:
+$2,487.79, +4.98% on $50,000). Never tested here: a stochastic oscillator (section 2 tested RSI(2) pullbacks).

Rules fixed before running (the 30-second timeframe is not held here: the 1-minute signal alone):
- Stochastic on 1-minute bars: raw %K over `n` bars (14 / 5), %K its 3-bar average, %D the 3-bar average of %K.
- LONG: %K crosses above %D with %K below 20; SHORT: crosses below with %K above 80. In at the next bar's open plus a
  tick; one position at a time.
- Stop `sl`% and target `tp`% from the entry (0.1 / 0.2 as shown, or 0.2 / 0.4); a bar reaching both: the stop; a stop
  fills there or at a worse open, a tick worse; the target needs a tick through. Out after 240 bars or at the session
  end.
- Session "all": any hour except 16:00-18:05 New York (the daily break); "day": gold 08:20-13:30, NQ / ES 09:30-15:50.
- Prices at today's level month by month (gold to $4,500, NQ the scaled series); 1 MGC $10 a point (tick 0.1), MNQ $2
  (0.25), MES $5 (0.25); $0.62 a side.
Grid 8 per market: n 14 / 5 x stop-target 0.1-0.2 / 0.2-0.4 x session all / day. Pass: PF > 1 on gold 2009-17 and
2018 - Mar 2025 (the clip's market); NQ 2015-19 / 2020 - Jun 2025, ES 2020-24 and the live MNQ export shown. A pass
goes to the account test beside band + gold.

    ZOO_DATA=<data dir> python zoo/stoch_scalp.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage227_stoch_scalp.csv")
SESS = {"gold": (500, 810), "nq": (570, 950), "es": (570, 950)}  # "day" entries from / to (minutes, New York)


def load():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import mnq_bars as M
    g = pd.read_parquet(os.path.join(H.DATA, "hf_xau", "ticks.parquet"))
    g = g.set_index(pd.to_datetime(g["ts"], utc=True))[["open", "high", "low", "close"]].astype(float)
    m = g["close"].resample("MS").mean().reindex(g.index, method="ffill")
    s = (4500.0 / m).to_numpy()
    for k in ("open", "high", "low", "close"):
        g[k] = g[k].to_numpy() * s
    g.index = g.index.tz_convert(H.NY)
    nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))[["open", "high", "low", "close"]]
    es = pd.read_parquet(os.path.join(H.DATA, "es", "es_continuous_1m.parquet"))
    es.index = es.index.tz_convert(H.NY)
    es = es[["open", "high", "low", "close", "instrument_id"]]
    sep = M.load(os.path.join(H.DATA, "MNQ_09-26.Last.txt"))
    dec = M.load(os.path.join(H.DATA, "MNQ_12-26_nt_to_1117.Last.txt"))
    live, _ = M.traded_series(sep, dec)
    live = live[live.index >= pd.Timestamp("2026-06-28 18:00", tz=H.NY)][["open", "high", "low", "close"]]
    cut = lambda df, a, b: df[(df.index >= pd.Timestamp(a, tz=H.NY)) & (df.index < pd.Timestamp(b, tz=H.NY))]  # noqa: E731
    return {"gold_2009_17": (cut(g, "2009-01-01", "2018-01-01"), "gold", 0.1, 10.0),
            "gold_2018_25": (cut(g, "2018-01-01", "2025-04-01"), "gold", 0.1, 10.0),
            "nq_2015_19": (cut(nq, "2015-01-01", "2020-01-01"), "nq", 0.25, 2.0),
            "nq_2020_25": (cut(nq, "2020-01-01", "2025-07-01"), "nq", 0.25, 2.0),
            "es_2020_24": (es, "es", 0.25, 5.0),
            "live_mnq": (live, "nq", 0.25, 2.0)}


def stoch(df, n):
    h, lo, c = df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy()
    hh = pd.Series(h).rolling(n).max().to_numpy()
    ll = pd.Series(lo).rolling(n).min().to_numpy()
    raw = 100 * (c - ll) / np.where(hh - ll > 0, hh - ll, np.nan)
    k = pd.Series(raw).rolling(3).mean().to_numpy()
    d = pd.Series(k).rolling(3).mean().to_numpy()
    return k, d


def run(df, mkt, tick, pv, n=14, sl=0.1, tp=0.2, session="all", hold=240):
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = df.index
    mm = np.asarray(t.hour * 60 + t.minute)
    ins = df["instrument_id"].to_numpy() if "instrument_id" in df else np.zeros(len(df))
    gap = np.r_[False, np.diff(t.asi8) > 30 * 60 * 1e9]  # a break of 30+ minutes starts a new stretch
    k, d = stoch(df, n)
    up = (k > d) & (np.r_[np.nan, k[:-1]] <= np.r_[np.nan, d[:-1]]) & (k < 20)
    dn = (k < d) & (np.r_[np.nan, k[:-1]] >= np.r_[np.nan, d[:-1]]) & (k > 80)
    if session == "day":
        a, b = SESS[mkt]
        ok = (mm >= a) & (mm < b)
    else:
        ok = ~((mm >= 960) & (mm < 1085))
    sig = np.flatnonzero((up | dn) & ok)
    # the bar where each stretch (no 30-minute break) ends, and the day session's end
    nxt_gap = np.r_[np.flatnonzero(gap), len(df)]
    rows, free = [], 0
    for s in sig:
        e_i = s + 1
        if e_i < free or e_i >= len(df) or gap[e_i] or ins[e_i] != ins[s]:
            continue
        side = 1 if up[s] else -1
        end = min(e_i + hold, nxt_gap[np.searchsorted(nxt_gap, e_i, side="right")] - 1, len(df) - 1)
        if session == "day":
            a, b = SESS[mkt]
            w = np.flatnonzero(mm[e_i:end + 1] >= (b + 5 if mkt != "gold" else 810))
            if len(w):
                end = e_i + w[0]
        e = o[e_i] + side * tick
        stp = round((e * (1 - side * sl / 100)) / tick) * tick
        tgt = round((e * (1 + side * tp / 100)) / tick) * tick
        hs = lo[e_i:end + 1] <= stp if side > 0 else h[e_i:end + 1] >= stp
        ht = h[e_i:end + 1] >= tgt + tick if side > 0 else lo[e_i:end + 1] <= tgt - tick
        ht[0] = False  # no target on the fill bar
        i_s = np.argmax(hs) if hs.any() else 10**9
        i_t = np.argmax(ht) if ht.any() else 10**9
        if i_s <= i_t and i_s < 10**9:
            j = e_i + i_s
            x = ((min(o[j], stp) if side > 0 else max(o[j], stp)) if i_s > 0 else stp) - side * tick
            xb = j
        elif i_t < 10**9:
            x, xb = tgt, e_i + i_t
        else:
            x, xb = c[end] - side * tick, end
        rows.append((t[e_i], side, (x - e) * side * pv - 2 * H.FEE))
        free = xb + 1
    return pd.DataFrame(rows, columns=["t", "side", "usd"])


def stats(r):
    if not len(r):
        return dict(pf=0.0, trades=0, net=0, win=0.0, per_year=0)
    gp, gl = r.usd[r.usd > 0].sum(), -r.usd[r.usd < 0].sum()
    yrs = max((r.t.iloc[-1] - r.t.iloc[0]).days / 365.25, 0.25)
    return dict(pf=round(float(gp / max(gl, 1e-9)), 3), trades=len(r), net=round(float(r.usd.sum())),
                win=round(float((r.usd > 0).mean()), 3), per_year=round(len(r) / yrs))


GRID = [dict(n=a, sl=b[0], tp=b[1], session=c) for a, b, c in itertools.product((14, 5), ((0.1, 0.2), (0.2, 0.4)), ("all", "day"))]


def main():
    data = load()
    rows = []
    for p in GRID:
        row = dict(p)
        for name, (df, mkt, tick, pv) in data.items():
            for kk, v in stats(run(df, mkt, tick, pv, **p)).items():
                row[f"{name}_{kk}"] = v
        rows.append(row)
        print({k: row[k] for k in ("n", "sl", "tp", "session")}, " ".join(f"{nm} {row[nm + '_pf']}" for nm in data), flush=True)
    out = pd.DataFrame(rows)
    out["passes_gold"] = (out.gold_2009_17_pf > 1) & (out.gold_2018_25_pf > 1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["n", "sl", "tp", "session"] + [f"{nm}_{k}" for nm in data for k in ("pf", "trades")] + ["gold_2009_17_win", "gold_2018_25_net", "gold_2018_25_per_year"]
    print(out[cols].to_string(index=False))
    print(f"pass on gold (both periods): {int(out.passes_gold.sum())} of {len(out)}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
