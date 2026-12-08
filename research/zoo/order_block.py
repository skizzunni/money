# ruff: noqa: E501
"""Docs 220: the order block toward the Asia high / low, from the user's clip of the "CST model" indicator
(2026-12-08: TikTok, "TJR loves viewer's indicator"). The clip shows a long from an order block / 5-minute fair value
gap below, the stop under it, the Asia high as the target ("ASIA.H", 4.8R), with 15-second to 5-minute order blocks
and gaps marked. The indicator's rules are not public; this is the standard order-block definition on the 5-minute
bars (the 15-second / 30-second blocks need tick data, not held here). Sections 16, 17 and 193 rejected the sweep /
break of structure / gap / equilibrium entries toward session levels; the order block as the entry is new here.

Rules (long; short the mirror): from 09:30, a 5-minute fair value gap up (bar k's low above bar k-2's high, bar k-1 an
up candle: the displacement); the order block is the last down candle among bars k-4 .. k-2; only toward an untaken
Asia high (above the entry, not traded through since 09:30) at least 1R away; with `sweep`, only after the session
has traded below the London, Asia or prior day's low (liquidity taken on the other side first). Entry: a limit at the
block's top ("top") or middle ("mid") within 12 bars of the gap; the stop a tick under the block's low (risk 4-150
points); target the Asia high ("asia") or 2R / 3R; out at 15:55; no entry from `end`; one trade a day.

Grid fixed before running, 24 variants: entry top / mid x target asia / 2R / 3R x sweep no / yes x entries until 11:00
(660) / 15:00 (900). A variant passes only with PF > 1 on all four sets: dev NQ 2015-19, unseen NQ 2020-25/06,
unseen ES, the live MNQ months (as sections 17 and 193).

Corrected after the first run (24 variants, 4 passed), before any pick: the limit needs a tick through to fill (the
first run filled on a touch), and a bar that reaches both the limit and the target fills (a resting order fills
before a bot can cancel it at the bar's close; the first run skipped those). Both make fills harder or more realistic.

    ZOO_DATA=<data dir> python zoo/order_block.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage216_order_block.csv")
SETS = None


def _tick(x, tick):
    return round(x / tick) * tick


def ob(days, i, tick, entry="top", tgt="asia", sweep=False, end=660, first=570, window=12, cap=150.0, min_risk=4.0):
    if i < 1:
        return []
    d = days[i]
    o, h, lo, c, mm = d["o"], d["h"], d["l"], d["c"], d["mm"]
    ss = d.get("sess", {})
    a_h, a_l = ss.get("asia", (np.nan, np.nan))
    l_h, l_l = ss.get("london", (np.nan, np.nan))
    pdh, pdl = H.prev(days, i, "h"), H.prev(days, i, "l")
    n = len(c)
    for k in range(4, n):
        if mm[k] >= end:
            return []
        for side in (1, -1):
            gap = lo[k] > h[k - 2] if side > 0 else h[k] < lo[k - 2]
            disp = c[k - 1] > o[k - 1] if side > 0 else c[k - 1] < o[k - 1]
            if not (gap and disp):
                continue
            j = next((x for x in (k - 2, k - 3, k - 4) if (c[x] < o[x] if side > 0 else c[x] > o[x])), None)
            if j is None:
                continue
            draw = a_h if side > 0 else a_l
            if np.isnan(draw):
                continue
            seen_h, seen_l = h[:k + 1].max(), lo[:k + 1].min()
            if (side > 0 and seen_h >= draw) or (side < 0 and seen_l <= draw):
                continue  # the draw already taken
            if sweep:
                other = [x for x in ((l_l, a_l, pdl) if side > 0 else (l_h, a_h, pdh)) if not np.isnan(x)]
                if not any((seen_l < x) if side > 0 else (seen_h > x) for x in other):
                    continue
            top, bot = (h[j], lo[j]) if side > 0 else (lo[j], h[j])
            e = _tick(top if entry == "top" else (h[j] + lo[j]) / 2, tick)
            stop = bot - side * tick
            risk = side * (e - stop)
            if risk < min_risk or risk > cap or side * (draw - e) < risk:
                continue
            target = _tick(draw if tgt == "asia" else e + side * float(tgt[:-1]) * risk, tick)
            for r in range(k + 1, min(n, k + 1 + window)):
                if mm[r] >= end:
                    break
                if (side > 0 and lo[r] <= e - tick) or (side < 0 and h[r] >= e + tick):  # the resting limit, traded through
                    px, x, xb, why = H.walk(d, r, side, stop, target, 955, tick, entry=e)
                    return [(side, r, px, x, why, xb)]
                if (side > 0 and h[r] >= target) or (side < 0 and lo[r] <= target):
                    break  # ran to the target without the retrace: cancelled at this bar's close
    return []


def _init():
    global SETS
    with open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb") as f:
        SETS = pickle.load(f)


def run(p):
    row = dict(p)
    for name, (days, sym) in SETS.items():
        t = H.trades_of(ob, days, sym, **p)
        s = H.summary(name, t, days)
        for k in ("pf", "trades", "days_traded", "net", "win"):
            row[f"{name}_{k}"] = s.get(k, 0)
    return row


def main() -> None:
    grid = [dict(entry=a, tgt=b, sweep=c, end=e) for a, b, c, e in
            itertools.product(("top", "mid"), ("asia", "2R", "3R"), (False, True), (660, 900))]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_init) as ex:
        rows = list(ex.map(run, grid))
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    sets = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in sets]] > 1).all(axis=1)
    pd.set_option("display.width", 250)
    cols = ["entry", "tgt", "sweep", "end"] + [f"{s}_{k}" for s in sets for k in ("pf", "trades")] + ["dev_win", "unseen_nq_net"]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in sets:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all four: {int(df.passes.sum())} of {len(df)}")
    print("\nmedian PF by target:\n" + df.groupby("tgt")[[f"{s}_pf" for s in sets]].median().to_string())
    print(f"\nwrote {OUT}")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def era_2011():
    """The 2011-14 check (docs 220, fixed before running): the Nasdaq-100 CFD's 5-minute days (iq_orb_checks.cfd_sets)
    with the Asia / London levels from the same ticks (overnight.sess_map); each variant's PF, trades, net."""
    import iq_orb_checks as Q
    import overnight as ON
    days = Q.cfd_sets()
    df = pd.read_parquet(os.path.join(H.DATA, "hf_nsx", "ticks.parquet"))
    wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)
    df = df.set_index(wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT"))[["open", "high", "low", "close", "volume"]].astype(float)
    df = df[df.index.notna()]
    f = (Q.BB.REF / df.close.groupby(df.index.tz_localize(None).to_period("M")).transform("first")).to_numpy()
    for col in ("open", "high", "low", "close"):  # cfd_sets' own scaling, so the levels match its bars
        df[col] = ((df[col].to_numpy() * f) / Q.BB.TICK).round() * Q.BB.TICK
    df["scale"] = f
    sm = ON.sess_map(df)
    for d in days:
        d["sess"] = sm.get(d["d"], {})
    rows = []
    for a, b, c, e in itertools.product(("top", "mid"), ("asia", "2R", "3R"), (False, True), (660, 900)):
        t = H.trades_of(ob, days, "MNQ", entry=a, tgt=b, sweep=c, end=e)
        s = H.summary("era", t, days)
        rows.append(dict(entry=a, tgt=b, sweep=c, end=e, pf=s.get("pf", 0), trades=s.get("trades", 0), net=s.get("net", 0)))
    out = pd.DataFrame(rows)
    print(out.to_string(index=False))
    out.to_csv(OUT.replace(".csv", "_2011_14.csv"), index=False)


if __name__ == "__main__" and "era" in sys.argv:
    era_2011()


def account_check():
    """Docs 220, fixed before running: the survivor (mid, asia, sweep, until 11:00) as a third leg beside the shipped
    band + gold (sized like them; gold skips FOMC days), on 12-month starts (bad_runs.runs with the shipped guard).
    Added only if no set loses more starts and the median rises on dev, unseen and 2011-14."""
    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import iq_orb_checks as Q
    import iqcapital as IQ
    p = dict(entry="mid", tgt="asia", sweep=True, end=660)
    with open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb") as f:
        zs = pickle.load(f)
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    era = pd.read_csv(OUT.replace(".csv", "_2011_14.csv"))
    assert len(era)  # era_2011 first
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        if n == "2011-14":
            import overnight as ON
            df = pd.read_parquet(os.path.join(H.DATA, "hf_nsx", "ticks.parquet"))
            wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)
            df = df.set_index(wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT"))[["open", "high", "low", "close", "volume"]].astype(float)
            df = df[df.index.notna()]
            f = (Q.BB.REF / df.close.groupby(df.index.tz_localize(None).to_period("M")).transform("first")).to_numpy()
            for col in ("open", "high", "low", "close"):
                df[col] = ((df[col].to_numpy() * f) / Q.BB.TICK).round() * Q.BB.TICK
            df["scale"] = f
            sm = ON.sess_map(df)
            for d in days:
                d["sess"] = sm.get(d["d"], {})
            obt = H.trades_of(ob, days, "MNQ", **p)[["d", "usd"]]
        else:
            obt = H.trades_of(ob, zs[n][0], "MNQ", **p)[["d", "usd"]]
        t, st = C.tables(days, sym)
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        g = None if n == "2011-14" else gold
        for lab, ex in (("shipped", g), ("+ order block", obt if g is None else pd.concat([g, obt]))):
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:14s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}, cushion low median ${r.cush_lo.median():,.0f}, worst 5 days median ${r.worst_5.median():,.0f}", flush=True)
        print(f"{n:9s} order block alone, 1 contract: {len(obt)} trades, ${obt.usd.sum():,.0f}", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
