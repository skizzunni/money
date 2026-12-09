# ruff: noqa: E501
"""Docs 234: fresh supply / demand zones on gold (2026-12-09; a TikTok screen recording the user sent, @salmanxaulab
"Xau_lab": MT5, XAUUSD 12-minute, Nov 23-24; a "BUY ZONE" drawn at the base the price rallied from, a "SELL ZONE" at
the base it fell from; the price comes back to the buy zone, a "BUY 0.5" fills there and runs about $50 to the sell
zone, a "SELL 0.5" fills there and falls about $60). The zones are drawn by hand; this tests the standard rule for
them. Section 220 tested a 5-minute order block on NQ toward the Asia levels; 12-minute zones on gold, both sides,
the first return, are new.

Rules fixed before running:
- 12-minute bars from the 1-minute bars (empty ones dropped); ATR the mean range of the previous 50 bars.
- A leg out: a bar whose body is at least 1.5 ATR (up for demand, down for supply); the base the bar before it (both
  inside one 24-minute stretch, no gap), the zone the base's low to high, at most 1.5 ATR tall.
- The zone is live once a close within 6 bars of the leg out is k ATR (3 / 5) past the zone without the price coming
  back into it; then for 5 days, the first touch only (a touch while a trade is open uses it up).
- The trade, on 1-minute bars: a limit at the zone's near edge (a tick through to fill; an open through it fills at
  the open); the stop a tick past the far edge (at most 30 gold / 150 NQ / 30 ES points, else no trade); the target 2R
  / 3R / the leg's extreme (the furthest the price went from the zone before the touch, at least 1R); one position at a
  time; no entries 16:30-18:00 and out at 16:50 New York (TPT's flat-by rule); a bar reaching the stop: the stop, a
  tick worse; the target needs a tick through and not on the fill bar.
- Prices at today's level (gold to $4,500, NQ the scaled series); 1 MGC $10 a point (tick 0.1), MNQ $2, MES $5; $0.62 a
  side. Grid 6: k 3 / 5 x target 2R / 3R / leg extreme.
Pass: PF > 1 on gold 2009-17 and 2018 - Mar 2025 (the clip's market); NQ 2015-19 / 2020 - Jun 2025, ES 2020-24 and the
live MNQ months shown. A pass goes to the account test beside band + gold.

Correction (the same day): run() first booked a stop on the fill bar at the stop price even when the fill (an open
through the whole zone) was already past it, a sure "profit"; that made the first run's pass (docs 234). Fixed in
run(); run_live() trades the zones bar by bar as a bot would. Both fail.

    ZOO_DATA=<data dir> python zoo/supply_demand.py [v2] [account | follow]   (from research/; v2: run_live)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import stoch_scalp as SS  # noqa: E402

V2 = "v2" in sys.argv  # docs 234 follow-up: bar by bar (run_live), as the bot trades
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage230_supply_demand" + ("_v2" if V2 else "") + ".csv")
CAP = {"gold": 30.0, "nq": 150.0, "es": 30.0}
NS_MIN = 60_000_000_000


def zones(df, k):
    """[(t_live_ns, side, near, far, extreme_so_far)] from 12-minute bars."""
    b = df[["open", "high", "low", "close"]].resample("12min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    o, h, lo, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    t = b.index.as_unit("ns").asi8
    atr = pd.Series(h - lo).shift(1).rolling(50).mean().to_numpy()
    out = []
    for j in range(51, len(b) - 1):
        a = atr[j]
        if not a > 0 or t[j] - t[j - 1] != 12 * NS_MIN:
            continue
        body = c[j] - o[j]
        if abs(body) < 1.5 * a:
            continue
        zl, zh = lo[j - 1], h[j - 1]
        if zh - zl > 1.5 * a or zh <= zl:
            continue
        side = 1 if body > 0 else -1
        for q in range(j, min(j + 6, len(b))):
            back = (lo[j + 1:q + 1] <= zh).any() if side > 0 else (h[j + 1:q + 1] >= zl).any()
            if back:
                break
            if (c[q] >= zh + k * a) if side > 0 else (c[q] <= zl - k * a):
                ext = h[j:q + 1].max() if side > 0 else lo[j:q + 1].min()
                out.append((t[q] + 12 * NS_MIN, side, zh if side > 0 else zl, zl if side > 0 else zh, ext))
                break
    return out


def run(df, mkt, tick, pv, k, tgt):
    ix = df.index
    t = ix.as_unit("ns").asi8
    o, h, lo, c = (df[x].to_numpy() for x in ("open", "high", "low", "close"))
    mod = ix.hour * 60 + ix.minute
    mod = np.asarray(mod)
    no_entry = (mod >= 990) & (mod < 1080)
    gap = np.r_[False, np.diff(t) > 60 * NS_MIN]
    stop_here = (mod >= 1010) & (mod < 1080) | gap  # 16:50 or a break: out at this bar's open
    stops = np.flatnonzero(stop_here)
    res = []
    free = 0  # first 1-minute index a new trade may fill at
    for tl, side, near, far, ext in sorted(zones(df, k)):
        i0 = max(int(np.searchsorted(t, tl)), free)
        i1 = int(np.searchsorted(t, tl + 5 * 1440 * NS_MIN))
        if i0 >= i1:
            continue
        seg = (lo[i0:i1] <= near - tick) if side > 0 else (h[i0:i1] >= near + tick)
        if not seg.any():
            continue
        i = i0 + int(np.argmax(seg))
        # the extreme counts up to the touch
        ext = max(ext, h[int(np.searchsorted(t, tl)):i].max(initial=ext)) if side > 0 else min(ext, lo[int(np.searchsorted(t, tl)):i].min(initial=ext))
        if no_entry[i] or stop_here[i]:
            continue
        e = min(o[i], near) if side > 0 else max(o[i], near)
        stp = far - side * tick
        r = side * (e - stp)
        if r <= 0:  # (fixed 2026-12-09) opened through the whole zone: the limit fills at the open, the stop at once
            res.append((ix[i], -tick * pv - 2 * 0.62, ix[i]))
            free = i + 1
            continue
        if r > CAP[mkt]:
            continue
        if tgt == "ext":
            tp = ext
            if side * (tp - e) < r:
                continue
        else:
            tp = e + side * (2.0 if tgt == "2R" else 3.0) * r
        xe = stops[np.searchsorted(stops, i + 1)] if np.searchsorted(stops, i + 1) < len(stops) else len(t) - 1
        hs = (lo[i:xe] <= stp) if side > 0 else (h[i:xe] >= stp)
        ht = (h[i:xe] >= tp + tick) if side > 0 else (lo[i:xe] <= tp - tick)
        ht[:1] = False
        js = int(np.argmax(hs)) if hs.any() else 10**9
        jt = int(np.argmax(ht)) if ht.any() else 10**9
        if js <= jt and js < 10**9:
            j = i + js
            x = (min(o[j], stp) if side > 0 else max(o[j], stp)) if js > 0 else stp
            x -= side * tick
        elif jt < 10**9:
            j = i + jt
            x = tp
        else:
            j = xe
            x = o[xe] - side * tick
        res.append((ix[i], (x - e) * side * pv - 2 * 0.62, ix[min(j, len(ix) - 1)]))
        free = j + 1
    return pd.DataFrame(res, columns=["t", "usd", "tx"])


def run_live(df, mkt, tick, pv, k, tgt):
    """Docs 234 follow-up: the same rules bar by bar, as a bot with resting orders trades them (run() took the zones in
    the order they went live). Each 1-minute bar while flat: the live zones whose near edge the bar trades through are
    touched; one touched zone takes the trade (the one nearest the bar's open: the price reaches it first); every other
    zone touched on that bar, and every zone touched while a trade is open or in the no-entry window, is used up; a bar
    touching zones on both sides takes no trade. Zones live 5 days. The trade as run()."""
    ix = df.index
    t = ix.as_unit("ns").asi8
    o, h, lo, c = (df[x].to_numpy() for x in ("open", "high", "low", "close"))
    mod = np.asarray(ix.hour * 60 + ix.minute)
    gap = np.r_[False, np.diff(t) > 60 * NS_MIN]
    stop_here = (mod >= 1010) & (mod < 1080) | gap
    no_entry = (mod >= 990) & (mod < 1080)
    zs = sorted(zones(df, k))
    zi = 0
    live = []  # [t_live, side, near, far, ext]
    res = []
    pos = None  # (side, e, stp, tp, i)
    for i in range(len(t)):
        while zi < len(zs) and zs[zi][0] <= t[i]:
            live.append(list(zs[zi]))
            zi += 1
        live = [z for z in live if t[i] < z[0] + 5 * 1440 * NS_MIN]
        if pos is not None:
            side, e, stp, tp, i_in = pos
            x = None
            if i > i_in and stop_here[i]:  # 16:50 or a break: out at the open
                x = o[i] - side * tick
            elif (lo[i] <= stp) if side > 0 else (h[i] >= stp):
                x = ((min(o[i], stp) if i > i_in else stp) if side > 0 else (max(o[i], stp) if i > i_in else stp)) - side * tick
            elif i > i_in and ((h[i] >= tp + tick) if side > 0 else (lo[i] <= tp - tick)):
                x = tp
            if x is not None:
                res.append((ix[i_in], (x - e) * side * pv - 2 * 0.62, ix[i]))
                pos = None
            touched = [z for z in live if ((lo[i] <= z[2] - tick) if z[1] > 0 else (h[i] >= z[2] + tick))]
            live = [z for z in live if z not in touched]
            if pos is not None or x is not None:
                for z in live:
                    z[4] = max(z[4], h[i]) if z[1] > 0 else min(z[4], lo[i])
                continue
        touched = [z for z in live if ((lo[i] <= z[2] - tick) if z[1] > 0 else (h[i] >= z[2] + tick))]
        if touched:
            live = [z for z in live if z not in touched]
            sides = {z[1] for z in touched}
            if len(sides) == 1 and not no_entry[i] and not stop_here[i]:
                z = min(touched, key=lambda z: abs(o[i] - z[2]))
                side, near, far, ext = z[1], z[2], z[3], z[4]
                e = min(o[i], near) if side > 0 else max(o[i], near)
                stp = far - side * tick
                r = side * (e - stp)
                ok = 0 < r <= CAP[mkt]
                if tgt == "ext":
                    tp = ext
                    ok = ok and side * (tp - e) >= r
                else:
                    tp = e + side * (2.0 if tgt == "2R" else 3.0) * r
                if ok:
                    pos = (side, e, stp, tp, i)
                    if (lo[i] <= stp) if side > 0 else (h[i] >= stp):  # stopped on the fill bar
                        res.append((ix[i], (stp - side * tick - e) * side * pv - 2 * 0.62, ix[i]))
                        pos = None
                elif r <= 0:  # opened through the whole zone: the limit fills at the open, the stop at once
                    res.append((ix[i], -tick * pv - 2 * 0.62, ix[i]))
        for z in live:
            z[4] = max(z[4], h[i]) if z[1] > 0 else min(z[4], lo[i])
    return pd.DataFrame(res, columns=["t", "usd", "tx"])


GRID = [dict(k=a, tgt=b) for a, b in itertools.product((3.0, 5.0), ("2R", "3R", "ext"))]


def main():
    data = SS.load()
    rows = []
    for p in GRID:
        row = dict(p)
        for name, (df, mkt, tick, pv) in data.items():
            for kk, v in SS.stats((run_live if V2 else run)(df, mkt, tick, pv, **p)).items():
                row[f"{name}_{kk}"] = v
        rows.append(row)
        print(p, " ".join(f"{nm} {row[nm + '_pf']} ({row[nm + '_trades']})" for nm in data), flush=True)
    out = pd.DataFrame(rows)
    out["passes_gold"] = (out.gold_2009_17_pf > 1) & (out.gold_2018_25_pf > 1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["k", "tgt"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")] + ["gold_2018_25_net", "gold_2018_25_per_year"]
    txt = out[cols].to_string(index=False) + f"\npass on gold (both periods): {int(out.passes_gold.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


def account_check():
    """Docs 234, fixed before running (6 of 6 passed on gold; the pick by the usual rule, the highest gold 2009-17 PF:
    k 3, 2R): the zone trades on 1 MGC (as the gold leg) beside band + gold on 12-month starts; none on FOMC days or the
    news rule's no-trade days (as the band); none held while the gold carry is in (08:20-14:15 on its days: one MGC
    position at a time); 2011-14 (no gold in the shipped test) with the zone trades alone as the extra leg. Added only if
    no set loses more starts and the median rises on dev, unseen and 2011-14. For information: 2 and 3 MGC."""
    import pickle

    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import harness as H
    import iq_orb_checks as Q
    import iqcapital as IQ
    data = SS.load()
    g1 = pd.concat([data["gold_2009_17"][0], data["gold_2018_25"][0]])
    z = (run_live if V2 else run)(g1, "gold", 0.1, 10.0, 3.0, "2R")
    z["d"] = [(t + pd.Timedelta(hours=6)).date() for t in z.t]
    print(f"zone trades 1 MGC: {len(z)}, ${z.usd.sum():,.0f}", flush=True)
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    cd = set(gold.d)
    win = lambda d: (pd.Timestamp(d, tz=H.NY) + pd.Timedelta(minutes=500), pd.Timestamp(d, tz=H.NY) + pd.Timedelta(minutes=855))  # noqa: E731
    keep = [not (r.d in cd and r.t < win(r.d)[1] and r.tx > win(r.d)[0]) for r in z.itertuples()]
    print(f"dropped as held over a carry trade: {len(z) - sum(keep)}", flush=True)
    z = z[keep]
    z = z[~z.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        dset = {x["d"] for x in days}
        r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
        print(f"{n:9s} shipped       : lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, worst ${r.profit.min():,.0f}", flush=True)
        lt = z[z.d.isin(dset)]
        lt = lt[[dq(d, 1) != 0 for d in lt.d]][["d", "usd"]]
        for q in (1, 2, 3):
            lq = lt.assign(usd=(lt.usd + 1.24) * q - 1.24 * q)
            ex = lq if g is None else pd.concat([g, lq])
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} + zones {q} MGC : lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}  (zones alone: {len(lq)} trades, ${lq.usd.sum():,.0f})", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()


def follow_up(gate=3500.0):
    """Docs 234 follow-up, fixed before running (after the account test: 1 MGC of zones from +$0 raised the median on
    all three sets, dev +$11,212, unseen +$8,528, 2011-14 +$13,067, but lost 2 of 49 dev starts against none): the same
    zone trades taken only once the account is +$3,500 over $50,000 (sections 213 / 229's gate, not re-picked), gold's
    carry unchanged from +$0. Same pass rule. For information: 2 MGC behind the same gate."""
    import inspect
    import pickle
    import textwrap

    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import harness as H
    import iq_orb_checks as Q
    import iqcapital as IQ
    src = textwrap.dedent(inspect.getsource(BR.runs))
    a = "            if g is not None:\n                prof = bal - 50000.0\n"
    b = ("            if d in NRX[0] and bal - 50000.0 >= NRX[1] and not on:\n"
         "                g = np.concatenate([g, NRX[0][d]]) if g is not None else NRX[0][d]\n" + a)
    assert src.count(a) == 1
    ns = dict(BR.__dict__)
    ns["NRX"] = [{}, gate]
    exec(src.replace(a, b), ns)
    data = SS.load()
    z = (run_live if V2 else run)(pd.concat([data["gold_2009_17"][0], data["gold_2018_25"][0]]), "gold", 0.1, 10.0, 3.0, "2R")
    z["d"] = [(t + pd.Timedelta(hours=6)).date() for t in z.t]
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    cd = set(gold.d)
    win = lambda d: (pd.Timestamp(d, tz=H.NY) + pd.Timedelta(minutes=500), pd.Timestamp(d, tz=H.NY) + pd.Timedelta(minutes=855))  # noqa: E731
    z = z[[not (r.d in cd and r.t < win(r.d)[1] and r.tx > win(r.d)[0]) for r in z.itertuples()]]
    z = z[~z.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        dset = {x["d"] for x in days}
        lt = z[z.d.isin(dset)]
        lt = lt[[dq(d, 1) != 0 for d in lt.d]]
        for lab, q in (("shipped", 0), (f"+ zones 1 MGC from +${gate:,.0f}", 1), (f"+ zones 2 MGC from +${gate:,.0f}", 2)):
            ns["NRX"][0] = {d: x.usd.to_numpy() * q for d, x in lt.groupby("d")} if q else {}
            r = ns["runs"](t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:28s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}, cushion low median ${r.cush_lo.median():,.0f}", flush=True)


if __name__ == "__main__" and "follow" in sys.argv:
    follow_up()
elif __name__ == "__main__" and len([a for a in sys.argv[1:] if a != "v2"]) == 0:
    main()
