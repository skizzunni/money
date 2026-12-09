# ruff: noqa: E501
"""Docs 226: the overnight drift on MNQ (2026-12-09, the user: "keep thinking of new ideas ... more, better,
everything"). Never tested here: every strategy so far trades 08:20-16:00. The New York Fed's "The Overnight Drift"
(Boyarchenko, Larsen and Whelan, 2023) finds S&P 500 futures' returns concentrated in the overnight session, most in the
hour around the European open (02:00-03:00 New York), and larger after a down day (dealers' inventory). Take Profit
Trader's trading day runs 18:00-16:55 (third-party summaries; positions may not be held from one trading day into
the next), so 18:00-09:25 is inside one trading day.

Rules (long only, MNQ; fixed before running):
- Windows (New York time, the session that starts at 18:00 the evening before day d; in at the first bar's open at or
  after the start, within 10 minutes, out at the first bar's open at or after the end): "night" 18:00-09:25,
  "euro" 02:00-03:00, "euro2" 01:30-03:30, "early" 18:00-02:00, "late" 03:00-09:25.
- Condition: "all" nights, or "down": only after day d-1's regular session (09:30-16:00) closed below its open.
- Stop: none, 50 or 100 points (today's NQ level; a stop touched fills there or at a worse open, a tick worse).
- Costs: a tick of slippage in and out, $0.62 a side.
- Nights with a jump of 0.5% between one bar's close and the next bar's open inside the window are skipped (a
  contract roll spliced into the continuous series); their count is printed.
Grid 30: window 5 x condition 2 x stop 3. Pass: PF > 1 on dev NQ 2015-19, unseen NQ 2020 - Jun 2025, unseen ES
(MES, 2020-24) and 2011-14 (the Nasdaq-100 CFD), and the live MNQ months (the user's export Jun 29 - Nov 17 2026,
Yahoo's NQ=F 5-minute bars after). Then, for the passing variant with the highest dev PF: the account test as
sections 220 and 225 (beside band + gold on 12-month starts; added only if no set loses more starts and the median
rises on dev, unseen and 2011-14).

    ZOO_DATA=<data dir> python zoo/overnight_drift.py [<yahoo NQ=F 5m pickle>]   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage222_overnight_drift.csv")
WIN = {"night": (0, 925), "euro": (480, 540), "euro2": (450, 570), "early": (0, 480), "late": (540, 925)}
RTH = (930, 1320)  # 09:30-16:00 as minutes from 18:00


def prep(df: pd.DataFrame, scale=None, inst=None) -> dict:
    """Per session (keyed by its regular-hours date): the minute offsets from 18:00 and raw prices."""
    t = df.index.tz_convert(H.NY)
    m = np.asarray(t.hour * 60 + t.minute)
    off = (m - 1080) % 1440
    sess = np.asarray((t + pd.Timedelta(hours=6)).date)
    s = np.ones(len(df)) if scale is None else np.asarray(scale, float)
    o, h, lo, c = (df[k].to_numpy(float) / s for k in ("open", "high", "low", "close"))
    ins = np.zeros(len(df)) if inst is None else np.asarray(inst)
    out = {}
    starts = np.flatnonzero(np.r_[True, sess[1:] != sess[:-1]])
    ends = np.r_[starts[1:], len(df)]
    for a, b in zip(starts, ends, strict=True):
        out[sess[a]] = (off[a:b], o[a:b], h[a:b], lo[a:b], c[a:b], s[a:b], ins[a:b])
    return out


def nights(S: dict, window: str, cond: str, stop: float, tick=0.25, pv=2.0) -> pd.DataFrame:
    st, en = WIN[window]
    keys = sorted(S)
    rows, jumps = [], 0
    for j in range(1, len(keys)):
        d, p = keys[j], keys[j - 1]
        if (d - p).days > 4:
            continue
        off, o, h, lo, c, s, ins = S[d]
        if cond == "down":
            poff, po, pc = S[p][0], S[p][1], S[p][4]
            r = np.flatnonzero((poff >= RTH[0]) & (poff < RTH[1]))
            if len(r) < 60 or not (pc[r[-1]] < po[r[0]]):  # 60: Yahoo's 5-minute bars have 78 a session
                continue
        i0 = np.searchsorted(off, st)
        i1 = np.searchsorted(off, en)
        if i0 >= len(off) or off[i0] >= st + 10 or i1 >= len(off) or off[i1] >= en + 10 or i1 <= i0:
            continue
        if ins[i0] != ins[i1]:
            jumps += 1
            continue
        seg = slice(i0 + 1, i1 + 1)
        if len(o[seg]) and np.any(np.abs(o[seg] / c[i0:i1] - 1) > 0.005):
            jumps += 1
            continue
        k = s[i0]  # today's-level points per raw point for this night
        e = o[i0] + tick / k
        x = o[i1] - tick / k
        why = "time"
        if stop:
            lvl = e - stop / k
            hit = np.flatnonzero(lo[i0:i1] <= lvl)
            if len(hit):
                q = i0 + hit[0]
                x = (min(o[q], lvl) if q > i0 else lvl) - tick / k
                why = "stop"
        pts = (x - e) * k
        rows.append((d, 1, 0, pts, pts * pv - 2 * H.FEE, why))
    t = pd.DataFrame(rows, columns=["d", "side", "bar", "pts", "usd", "why"])
    t.attrs["jumps"] = jumps
    return t


def stats(t: pd.DataFrame) -> dict:
    if not len(t):
        return {"pf": 0.0, "trades": 0, "net": 0, "win": 0.0, "yrs_up": ""}
    gp, gl = t.usd[t.usd > 0].sum(), -t.usd[t.usd < 0].sum()
    yr = t.groupby(pd.to_datetime(t.d).dt.year).usd.sum()
    return {"pf": round(float(gp / max(gl, 1e-9)), 2), "trades": len(t), "net": round(float(t.usd.sum())),
            "win": round(float((t.usd > 0).mean()), 3), "yrs_up": f"{int((yr > 0).sum())}/{len(yr)}",
            "worst": round(float(t.usd.min()))}


def load_sets(yahoo: str | None) -> dict:
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import iq_orb_checks as Q
    import mnq_bars as M
    nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))
    dev = nq[nq.index < pd.Timestamp("2019-12-31 18:00", tz=H.NY)]
    uns = nq[(nq.index >= pd.Timestamp("2019-12-31 18:00", tz=H.NY)) & (nq.index < pd.Timestamp("2025-06-30 18:00", tz=H.NY))]
    es = pd.read_parquet(os.path.join(H.DATA, "es", "es_continuous_1m.parquet"))
    es.index = es.index.tz_convert(H.NY)
    df = pd.read_parquet(os.path.join(H.DATA, "hf_nsx", "ticks.parquet"))
    wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)  # as iq_orb_checks.cfd_sets
    df = df.set_index(wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT"))[["open", "high", "low", "close"]].astype(float)
    df = df[df.index.notna() & (df.index < pd.Timestamp("2014-12-31 18:00", tz=H.NY))]
    f = (Q.BB.REF / df.close.groupby(df.index.tz_localize(None).to_period("M")).transform("first")).to_numpy()
    sep = M.load(os.path.join(H.DATA, "MNQ_09-26.Last.txt"))
    dec = M.load(os.path.join(H.DATA, "MNQ_12-26_nt_to_1117.Last.txt"))
    live, _ = M.traded_series(sep, dec)
    live = live[live.index >= pd.Timestamp("2026-06-28 18:00", tz=H.NY)]
    L = prep(live)
    last = max(k for k, v in L.items() if v[0].max() >= 925)
    L = {k: v for k, v in L.items() if k <= last}
    if yahoo:
        y = pd.read_pickle(yahoo)
        y = y[y.index.second == 0]
        Y = prep(y)
        L.update({k: v for k, v in Y.items() if k > last})
    return {"dev": (prep(dev, dev.scale), "MNQ"), "unseen_nq": (prep(uns, uns.scale), "MNQ"),
            "unseen_es": (prep(es, None, es.instrument_id), "MES"), "2011-14": (prep(df, f), "MNQ"), "live": (L, "MNQ")}


GRID = [dict(window=w, cond=c, stop=s) for w, c, s in itertools.product(WIN, ("all", "down"), (0.0, 50.0, 100.0))]
SETS = ("dev", "unseen_nq", "unseen_es", "2011-14", "live")


def main(yahoo: str | None) -> None:
    sets = load_sets(yahoo)
    for n, (S, _) in sets.items():
        ks = sorted(S)
        print(f"{n}: {len(ks)} sessions {ks[0]} - {ks[-1]}", flush=True)
    rows = []
    for p in GRID:
        row = dict(p)
        for n, (S, sym) in sets.items():
            pv = H.SPEC[sym][1]
            stop = p["stop"] * (0.2 if sym == "MES" else 1.0)  # ES points: about a fifth of NQ's at the same share
            t = nights(S, p["window"], p["cond"], stop, pv=pv)
            for k, v in stats(t).items():
                row[f"{n}_{k}"] = v
            row[f"{n}_jumps"] = t.attrs["jumps"]
        rows.append(row)
        print({k: row[k] for k in ("window", "cond", "stop")}, " ".join(f"{n} {row[f'{n}_pf']}" for n in SETS), flush=True)
    df = pd.DataFrame(rows)
    df["passes"] = (df[[f"{n}_pf" for n in SETS]] > 1).all(axis=1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["window", "cond", "stop"] + [f"{n}_{k}" for n in SETS for k in ("pf", "trades")] + ["dev_net", "unseen_nq_net", "dev_yrs_up", "unseen_nq_yrs_up", "dev_worst"]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for n in SETS:
        print(f"{n}: PF > 1 in {(df[f'{n}_pf'] > 1).sum()} of {len(df)}; nights skipped for a jump (max) {df[f'{n}_jumps'].max()}")
    print(f"pass all five: {int(df.passes.sum())} of {len(df)}")
    print("\nmedian PF by window:\n" + df.groupby("window")[[f"{n}_pf" for n in SETS]].median().to_string())
    print("\nmedian PF by condition:\n" + df.groupby("cond")[[f"{n}_pf" for n in SETS]].median().to_string())
    print(f"\nwrote {OUT}")


def account_check() -> None:
    """Docs 226, AFTER the grid (no variant passed): the NQ-only near miss (night 18:00-09:25, all nights, a 100-point
    stop; ES PF 0.88) beside band + gold on 12-month starts as section 225's test, for information only; the grid's
    rule already rejected it. Nights before a day with an 08:30 volume spike of 2x or more are skipped (Take Profit
    Trader's news rule: no position through the 08:30 release)."""
    import pickle

    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import iq_orb_checks as Q
    import iqcapital as IQ
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    ns = load_sets(None)
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        nt = nights(ns[n][0], "night", "all", 100.0)
        nt = nt[[dq(d, 1) == 1 for d in nt.d]][["d", "usd"]]
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        for lab, ex in (("shipped", g), ("+ overnight", nt if g is None else pd.concat([g, nt]))):
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:12s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}, cushion low median ${r.cush_lo.median():,.0f}", flush=True)
        print(f"{n:9s} overnight alone, 1 contract, news nights skipped: {len(nt)} trades, ${nt.usd.sum():,.0f}", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
elif __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
