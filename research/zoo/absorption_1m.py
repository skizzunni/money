# ruff: noqa: E501
"""Docs 222: "absorption bubbles" on 1-minute bars (2026-12-08; a TikTok the user sent: TradingView's community
"Absorption Bubbles" / "Pro Scalper" on NASDAQ 100 E-mini 1-minute charts, BUY at a heavy-volume bubble after a
selloff, SELL at one after a rally, "win rate 82.35%, +$5,840"). Section 203 tested absorption on 5-minute bars, where
it almost never happens; the video's charts are 1-minute, and NQ / ES 1-minute history with volume is held here (the
live MNQ export has no volume: no live check).

Rules fixed before running (16 variants): RTH 1-minute bars; a bubble: a bar from 09:35 to 15:00 with volume at least
v x (3 / 5) the average at that minute over the 14 prior sessions, at a new low (high) of the day; with r 1.0 its range
also at most the average range at that minute (absorption: heavy volume, small move), with r none any range (the
climax); long (short) against it: in at the next bar's open, or with `confirm` after the next bar closes the trade's
way (in at the open after it); the stop a tick past the bubble bar's extreme (2-40 points); target 1R / 2R; out
15:55; up to 3 trades a day, one at a time; 1 tick of slippage, $0.62 a side. Passes only with PF > 1 on dev NQ
2015-19, unseen NQ 2020-25/06 and ES 2020-24 and 100+ dev trades; a pass then goes to the account test.

    ZOO_DATA=<data dir> python zoo/absorption_1m.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage218_absorption_1m.csv")
CACHE = os.path.join(H.DATA, "rth1_sets.pkl")
SETS = None


def rth1(df):
    t = df.index.tz_convert(H.NY)
    m = np.asarray(t.hour * 60 + t.minute)
    keep = (m >= 570) & (m < 960)
    df, t, m = df[keep], t[keep], m[keep]
    out = []
    for d, idx in pd.Series(np.arange(len(df)), index=t.date).groupby(level=0):
        g = df.iloc[idx.to_numpy()]
        if len(g) < 380:
            continue
        out.append({"d": d, "mm": m[idx.to_numpy()], "o": g.open.to_numpy(float), "h": g.high.to_numpy(float),
                    "l": g.low.to_numpy(float), "c": g.close.to_numpy(float), "v": g.volume.to_numpy(float), "s": 1.0})
    # the average volume and range at each minute over the 14 prior sessions
    hist_v, hist_r = [], []
    for d in out:
        mv = dict(zip(d["mm"], d["v"], strict=True))
        mr = dict(zip(d["mm"], d["h"] - d["l"], strict=True))
        if len(hist_v) >= 14:
            d["av"] = np.array([np.mean([x.get(mm, np.nan) for x in hist_v[-14:]]) for mm in d["mm"]])
            d["ar"] = np.array([np.mean([x.get(mm, np.nan) for x in hist_r[-14:]]) for mm in d["mm"]])
        hist_v.append(mv)
        hist_r.append(mr)
    return out


def build():
    nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))
    nq = nq[nq.index < pd.Timestamp("2025-07-01", tz=H.NY)][["open", "high", "low", "close", "volume"]]
    nd = rth1(nq)
    es = pd.read_parquet(os.path.join(H.DATA, "es", "es_continuous_1m.parquet"))[["open", "high", "low", "close", "volume"]]
    es.index = es.index.tz_convert(H.NY)
    sets = {"dev": ([r for r in nd if r["d"].year <= 2019], "MNQ"), "unseen_nq": ([r for r in nd if r["d"].year >= 2020], "MNQ"),
            "unseen_es": (rth1(es), "MES")}
    with open(CACHE, "wb") as f:
        pickle.dump(sets, f)


def bubble(days, i, tick, v=3.0, r=None, confirm=False, rr=1.0, max_trades=3, first=575, end=900, cap=40.0, min_risk=2.0):
    d = days[i]
    if "av" not in d:
        return []
    o, h, lo, c, mm, vol, av, ar = d["o"], d["h"], d["l"], d["c"], d["mm"], d["v"], d["av"], d["ar"]
    n, out, k = len(c), [], 1
    lo_run, hi_run = np.minimum.accumulate(lo), np.maximum.accumulate(h)
    while k < n - 2 and len(out) < max_trades:
        if mm[k] < first:
            k += 1
            continue
        if mm[k] > end:
            break
        side = 1 if lo[k] < lo_run[k - 1] else (-1 if h[k] > hi_run[k - 1] else 0)
        ok = side != 0 and not np.isnan(av[k]) and vol[k] >= v * av[k] and (r is None or (h[k] - lo[k]) <= r * ar[k])
        if not ok:
            k += 1
            continue
        eb = k + 1
        if confirm:
            if not ((c[k + 1] > o[k + 1]) if side > 0 else (c[k + 1] < o[k + 1])):
                k += 1
                continue
            eb = k + 2
        if eb >= n or mm[eb] > end:
            break
        stop = (lo[k] - tick) if side > 0 else (h[k] + tick)
        e = o[eb] + side * tick
        risk = side * (e - stop)
        if risk < min_risk or risk > cap:
            k += 1
            continue
        target = round((e + side * rr * risk) / tick) * tick
        px, x, xb, why = H.walk(d, eb, side, stop, target, 955, tick)
        out.append((side, eb, px, x, why, xb))
        k = xb + 1
    return out


def _init():
    global SETS
    with open(CACHE, "rb") as f:
        SETS = pickle.load(f)


def run(p):
    row = dict(p)
    for name, (days, sym) in SETS.items():
        t = H.trades_of(bubble, days, sym, **p)
        s = H.summary("x" + name, t, days)
        for k in ("pf", "trades", "net", "win"):
            row[f"{name}_{k}"] = s.get(k, 0)
    return row


def main() -> None:
    if not os.path.exists(CACHE):
        build()
    grid = [dict(v=a, r=b, confirm=c, rr=e) for a, b, c, e in itertools.product((3.0, 5.0), (None, 1.0), (False, True), (1.0, 2.0))]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_init) as ex:
        rows = list(ex.map(run, grid))
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    sets = ("dev", "unseen_nq", "unseen_es")
    df["passes"] = (df[[f"{s}_pf" for s in sets]] > 1).all(axis=1) & (df.dev_trades >= 100)
    pd.set_option("display.width", 250)
    cols = ["v", "r", "confirm", "rr"] + [f"{s}_{k}" for s in sets for k in ("pf", "trades", "win")] + ["unseen_nq_net"]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in sets:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all three (and 100+ dev trades): {int(df.passes.sum())} of {len(df)}")


if __name__ == "__main__":
    main()
