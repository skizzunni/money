# ruff: noqa: E501
"""Docs 227: fading the first touch of a high-volume node (2026-12-09; a TikTok screen recording the user sent,
@orderflow.sniper "pov: you bully NQ with orderflow": NQ 15-second chart, a short of 1 NQ at a level marked "HVN
LEVEL" with resting sell orders on the heatmap and an "ABSORPTION" bubble, +$1,290; a second short at the same level
("LIQUIDITY AT HVN") +$1,135; a long at the next level down +$545). Section 194 rejected the prior day's point of
control and value-area edges, section 222 the 1-minute absorption bubble alone; new here: every high-volume node (the
local peaks of the volume profile, not only the largest), and the touch with heavy volume at the node. The heatmap
(resting orders) needs order-book data, not held here.

Rules fixed before running (short at a node above; long the mirror):
- The profile: the prior `n` sessions' regular-hours 1-minute bars (n = 1 / 5), each bar's volume spread evenly over
  its range in bins of 0.02% of the day's open, smoothed over 5 bins; a node: a bin that is the highest within 10
  bins either side and above the 70th percentile of the profile's bins; its price the bin's middle.
- A touch: a bar from 09:45 to 15:00 reaching within a tick of a node, after 15 bars all at least a tick away on the
  same side; each node once a day per side.
- Entry: "limit" a resting limit at the node, filled when traded a tick through; "reject" the touch bar closing back
  on its side of the node in the far half of its range, in at the next open; "absorb" the touch bar with volume at
  least 2x the 14-session average at that minute, closing back on its side, in at the next open.
- The stop `stop` points past the node (15 / 30 at NQ 26,000, scaled to the price; ES by its price), risk at most 60
  points; target 2R or the next node beyond the entry (at least 1R away, else 2R); out 15:55; up to 3 trades a day,
  one at a time; a tick of slippage on market and stop fills, $0.62 a side.
Grid 24: n 1 / 5 x entry limit / reject / absorb x stop 15 / 30 x target 2R / next. Pass: PF > 1 on dev NQ 2015-19,
unseen NQ 2020 - Jun 2025 and ES 2020-24 (1-minute with volume; the live export and 2011-14 CFD have none) and 100+
dev trades; a pass goes to the account test (section 225's).

    ZOO_DATA=<data dir> python zoo/hvn_fade.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage223_hvn_fade.csv")
CACHE = os.path.join(H.DATA, "rth1_scaled.pkl")
REF = 26000.0
SETS = None


def rth1(df, scale=None, inst=None):
    """1-minute regular-hours days with each day's scale (today's-level points per raw point) and contract id."""
    t = df.index.tz_convert(H.NY)
    m = np.asarray(t.hour * 60 + t.minute)
    keep = (m >= 570) & (m < 960)
    sc = np.ones(len(df)) if scale is None else np.asarray(scale, float)
    ins = np.zeros(len(df)) if inst is None else np.asarray(inst)
    df, t, m, sc, ins = df[keep], t[keep], m[keep], sc[keep], ins[keep]
    out = []
    for d, idx in pd.Series(np.arange(len(df)), index=t.date).groupby(level=0):
        ix = idx.to_numpy()
        if len(ix) < 380:
            continue
        g = df.iloc[ix]
        k = sc[ix]
        out.append({"d": d, "mm": m[ix], "o": g.open.to_numpy(float) / k * k[-1], "h": g.high.to_numpy(float) / k * k[-1],
                    "l": g.low.to_numpy(float) / k * k[-1], "c": g.close.to_numpy(float) / k * k[-1],
                    "v": g.volume.to_numpy(float), "s": float(k[-1]), "ins": ins[ix][-1]})
    hist = []
    for d in out:
        mv = dict(zip(d["mm"], d["v"], strict=True))
        if len(hist) >= 14:
            d["av"] = np.array([np.nanmean([x.get(mm, np.nan) for x in hist[-14:]]) for mm in d["mm"]])
        hist.append(mv)
    return out


def build():
    nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))
    nq = nq[nq.index < pd.Timestamp("2025-07-01", tz=H.NY)]
    days = rth1(nq, nq.scale)
    es = pd.read_parquet(os.path.join(H.DATA, "es", "es_continuous_1m.parquet"))
    es.index = es.index.tz_convert(H.NY)
    sets = {"dev": ([x for x in days if x["d"].year <= 2019], "MNQ"),
            "unseen_nq": ([x for x in days if x["d"].year >= 2020], "MNQ"),
            "unseen_es": (rth1(es, None, es.instrument_id), "MES")}
    with open(CACHE, "wb") as f:
        pickle.dump(sets, f)


def nodes(days, i, n):
    """High-volume nodes of the prior n sessions' profile, in day i's price scale."""
    if i < n:
        return np.zeros(0)
    d = days[i]
    w = 0.0002 * d["o"][0]
    base = d["o"][0] - 400 * w
    prof = np.zeros(801)
    for j in range(1, n + 1):
        p = days[i - j]
        if p.get("ins", 0) != d.get("ins", 0):
            return np.zeros(0)  # a contract roll between: the old prices are not today's
        f = d["s"] / p["s"]
        lo = np.floor((p["l"] * f - base) / w).astype(int)
        hi = np.floor((p["h"] * f - base) / w).astype(int)
        ok = (lo >= 0) & (hi < 800)
        lo, hi, v = lo[ok], hi[ok], p["v"][ok]
        per = v / (hi - lo + 1)
        diff = np.zeros(802)
        np.add.at(diff, lo, per)
        np.add.at(diff, hi + 1, -per)
        prof += np.cumsum(diff)[:801]
    sm = np.convolve(prof, np.ones(5) / 5, mode="same")
    nz = sm[sm > 0]
    if not len(nz):
        return np.zeros(0)
    th = np.quantile(nz, 0.7)
    out = [base + (j + 0.5) * w for j in range(10, 791) if sm[j] > th and sm[j] >= sm[j - 10:j + 11].max()]
    return np.array(out)


def hvn(days, i, tick, n=1, entry="limit", stop=15.0, tgt="2R", first=585, last=900, max_trades=3, cap=60.0):
    lv = nodes(days, i, n)
    if not len(lv):
        return []
    d = days[i]
    o, h, lo, c, mm, v = d["o"], d["h"], d["l"], d["c"], d["mm"], d["v"]
    av = d.get("av")
    if entry == "absorb" and av is None:
        return []
    sp = max(tick, round(stop * o[0] / REF / tick) * tick)
    cp = cap * o[0] / REF
    used = set()
    out, k, nb = [], 15, len(c)
    hw = np.lib.stride_tricks.sliding_window_view(h, 15)
    lw = np.lib.stride_tricks.sliding_window_view(lo, 15)
    pmax = np.r_[np.full(15, np.inf), hw.max(axis=1)[:-1]]  # the prior 15 bars' high, for bar k
    pmin = np.r_[np.full(15, -np.inf), lw.min(axis=1)[:-1]]
    while k < nb and len(out) < max_trades:
        if mm[k] >= last:
            break
        if mm[k] < first:
            k += 1
            continue
        done = False
        cand = [(L, -1) for L in lv[(lv - tick > pmax[k]) & (lv - tick <= h[k])]] + \
               [(L, 1) for L in lv[(lv + tick < pmin[k]) & (lv + tick >= lo[k])]]
        for L, side in cand:  # side -1: short at a node above; a touch after 15 bars a tick or more away
            if (L, side) in used:
                continue
            used.add((L, side))
            stp = L - side * sp
            beyond = lv[(lv < L - tick) if side < 0 else (lv > L + tick)]
            if entry == "limit":
                if not ((side < 0 and h[k] >= L + tick) or (side > 0 and lo[k] <= L - tick)):
                    continue
                e, r = L, k
            else:
                back = (c[k] < L) if side < 0 else (c[k] > L)
                far = (c[k] <= (h[k] + lo[k]) / 2) if side < 0 else (c[k] >= (h[k] + lo[k]) / 2)
                if entry == "reject" and not (back and far):
                    continue
                if entry == "absorb" and not (back and v[k] >= 2 * av[k]):
                    continue
                if k + 1 >= nb or mm[k + 1] >= last:
                    continue
                e, r = o[k + 1] + side * tick, k + 1
            risk = side * (e - stp)
            if risk < 4 * tick or risk > cp:
                continue
            target = e + side * 2 * risk
            if tgt == "next":
                nxt = beyond[side * (beyond - e) >= risk]
                if len(nxt):
                    target = nxt.max() if side < 0 else nxt.min()
            target = round(target / tick) * tick
            _, x, xb, why = H.walk(d, r, side, stp, target, 955, tick, entry=e)
            out.append((side, r, e, x, why, xb))
            k = xb + 1
            done = True
            break
        if not done:
            k += 1
    return out


def _init():
    global SETS
    with open(CACHE, "rb") as f:
        SETS = pickle.load(f)


def run(p):
    row = dict(p)
    for name, (days, sym) in SETS.items():
        t = H.trades_of(hvn, days, sym, **p)
        s = H.summary("live", t, days)  # "live": PF and trade stats only (the account test is separate)
        for k in ("pf", "trades", "days_traded", "net", "win"):
            row[f"{name}_{k}"] = s.get(k, 0)
    return row


GRID = [dict(n=a, entry=b, stop=c, tgt=e) for a, b, c, e in
        itertools.product((1, 5), ("limit", "reject", "absorb"), (15.0, 30.0), ("2R", "next"))]


def main() -> None:
    if not os.path.exists(CACHE):
        build()
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_init) as ex:
        rows = list(ex.map(run, GRID))
    df = pd.DataFrame(rows)
    sets = ("dev", "unseen_nq", "unseen_es")
    df["passes"] = (df[[f"{s}_pf" for s in sets]] > 1).all(axis=1) & (df.dev_trades >= 100)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 250)
    cols = ["n", "entry", "stop", "tgt"] + [f"{s}_{k}" for s in sets for k in ("pf", "trades")] + ["dev_win", "unseen_nq_win", "dev_net", "unseen_nq_net"]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in sets:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all three: {int(df.passes.sum())} of {len(df)}")
    print("\nmedian PF by entry:\n" + df.groupby("entry")[[f"{s}_pf" for s in sets]].median().to_string())
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
