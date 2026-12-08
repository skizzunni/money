# ruff: noqa: E501
"""Docs 224: the PRO account's drawdown trailing intraday (2026-12-08). Take Profit Trader's Classic plan reportedly
trails the PRO account's $2,000 drawdown intraday, open profit included, until it reaches the $50,000 start (third-party
summaries and a search snippet of TPT's own plans page; its pages refuse automated reads). Sections 1-223 used
end-of-day balances: a trade that runs +$800 open and comes back to break-even raises an intraday floor by $800, an
end-of-day one not at all.

Each trade's best open profit: the most favourable high / low from its entry bar to its exit bar (the exit bar's whole
range counted: a conservative, higher peak), gross of costs. The account loop is bad_runs.runs' (the shipped steps,
news rule, strong-break contract, the $600 day stop, gold first in the day, the shipped cushion guard), checked to
reproduce bad_runs.runs exactly in its end-of-day mode. Modes, fixed before running:
  "eod": the floor from end-of-day balances (sections 1-223);
  "intraday": the floor from the highest equity seen during any trade (lost when a trade closes at or under it); the
    guard still reads end-of-day balances (the bot as set up now: "Highest end-of-day balance");
  "intraday, guard knows": the same, the guard reading the true floor (the user enters the dashboard's highest
    balance including open profit).
12-month starts on dev 2015-19 and unseen 2020-25 (with gold) and 2011-14 (no gold). Reported: starts lost, median,
10th percentile.

    ZOO_DATA=<data dir> python zoo/pro_intraday.py   (from research/)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import bad_runs as BR  # noqa: E402
import bench as B  # noqa: E402
import bigger_sizes as Z  # noqa: E402
import combine as C  # noqa: E402
import era_2011_account as E  # noqa: E402
import harness as H  # noqa: E402
import iq_orb_checks as Q  # noqa: E402
import iqcapital as IQ  # noqa: E402
import mk_search as K  # noqa: E402
import strats as S  # noqa: E402

OUT = os.path.join("..", "verification", "zoo", "stage220_pro_intraday.txt")


def mfe_of(days, sym, legs):
    """Per trade (harness.trades_of order): the best open profit in $ a contract, gross."""
    tick, pv = H.SPEC[sym]
    out = []
    for i in range(len(days)):
        d = days[i]
        for side, eb, e, _x, _why, xb in S.everyday(days, i, tick=tick, legs=legs) or []:
            hi = d["h"][eb:xb + 1] if side > 0 else d["l"][eb:xb + 1]
            out.append(max(0.0, float(np.max(side * (hi - e)))) * pv if len(hi) else 0.0)
    return out


def tables_mfe(days, sym):
    t, st = C.tables(days, sym)
    for tab, lg in ((t, (("gap_go", B.GAP), ("noise", B.BAND))), (st, (("gap_go", B.GAP), ("noise", {**B.BAND, "min_stretch": 1.5})))):
        full = H.trades_of(S.everyday, days, sym, legs=lg)
        m = mfe_of(days, sym, lg)
        assert len(m) == len(full)
        keep = (~full.d.isin(C.FOMC)).to_numpy()
        m = [x for x, k in zip(m, keep, strict=True) if k]
        assert len(m) == len(tab) and np.allclose(full[keep].usd.to_numpy(), tab.usd.to_numpy())
        tab["mfe"] = m
    return t, st


def gold_mfe(path):
    G = pickle.load(open(path, "rb"))
    for g in G:
        for k in ("o", "h", "l", "c"):
            g[k] = np.round(np.asarray(g[k]), 1)
    rows = []
    for i in range(15, len(G)):
        d = G[i]
        for side, kb, e, x, _w, b in K.carry(G, i, 0.1):
            hi = d["h"][kb:b + 1] if side > 0 else d["l"][kb:b + 1]
            m = max(0.0, float(np.max(side * (hi - e)))) * 10 if len(hi) else 0.0
            rows.append((d["d"], (x - e) * side * 10 - 1.24, m))
    return pd.DataFrame(rows, columns=["d", "usd", "mfe"])


def runs_pro(t, all_days, steps, day_stop, day_qty, mode="eod", max_q=3, extra=None, strong=None, guard=1500.0, strong_below=1000.0, share=0.25):
    days = [r["d"] for r in all_days]
    byday = {d: (g.usd.to_numpy(), g.mfe.to_numpy()) for d, g in t.groupby("d")}
    stday = {d: (g.usd.to_numpy(), g.mfe.to_numpy()) for d, g in strong.groupby("d")}
    exday = {d: (g.usd.to_numpy(), g.mfe.to_numpy()) for d, g in extra.groupby("d")} if extra is not None else {}
    adds = {d: g["add"].to_numpy() for d, g in t.groupby("d")}
    idx = pd.Series(range(len(days)), index=pd.to_datetime(days))
    out = []
    for s0 in sorted({x.to_period("M").start_time for x in idx.index}):
        end = s0 + pd.DateOffset(months=12)
        seg = idx[(idx.index >= s0) & (idx.index < end)].to_numpy()
        if len(seg) < 200 or (idx.index[-1] < end - pd.DateOffset(days=10)):
            continue
        bal, high, high_i, lost = 50000.0, 50000.0, 50000.0, False
        cush_lo = 2000.0
        for j in seg:
            d = days[j]
            floor = min(high - 2000.0, 50000.0)
            floor_i = min(high_i - 2000.0, 50000.0)
            gfloor = floor_i if mode == "intraday, guard knows" else floor
            cush = bal - gfloor
            on = bool(guard) and cush < guard
            day_pl = 0.0
            g = stday.get(d) if on and cush < strong_below else byday.get(d)
            ds = max(100.0, min(day_stop, share * cush)) if on else day_stop
            if d in exday and bal - 50000.0 >= 0.0 and not on:
                g = (np.concatenate([exday[d][0], g[0]]), np.concatenate([exday[d][1], g[1]])) if g is not None else exday[d]
            if g is not None:
                prof = bal - 50000.0
                q = 1
                for lim, qq in steps:
                    if prof >= lim:
                        q = qq
                q = day_qty(d, q)
                if q <= 0:
                    g, q = None, 0
                q = min(q, 1) if on else q
                usd_a, mfe_a = g if g is not None else (np.zeros(0), np.zeros(0))
                ad = adds.get(d, np.zeros(0)) if not on else np.zeros(0)
                ad = np.concatenate([np.zeros(len(usd_a) - len(ad)), ad]) if len(ad) < len(usd_a) else ad
                for k_, usd in enumerate(usd_a):
                    if ds and day_pl <= -ds:
                        break
                    qq = min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= 1 else q
                    if mode != "eod":
                        high_i = max(high_i, bal + day_pl + mfe_a[k_] * qq)
                        floor_i = min(high_i - 2000.0, 50000.0)
                    day_pl += usd * qq
                    if bal + day_pl <= (floor if mode == "eod" else max(floor, floor_i)):
                        lost = True
                        break
            bal += day_pl
            if lost or bal <= floor:
                lost = True
                break
            high = max(high, bal)
            high_i = max(high_i, bal)
            cush_lo = min(cush_lo, bal - (floor if mode == "eod" else min(high_i - 2000.0, 50000.0)))
        out.append(dict(lost=lost, profit=bal - 50000.0, cush_lo=cush_lo))
    return pd.DataFrame(out)


def main():
    lines = []

    def say(s):
        print(s, flush=True)
        lines.append(s)

    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = gold_mfe(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    ref_gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    ref_gold = ref_gold[~ref_gold.d.isin(C.FOMC)]
    assert np.allclose(gold.usd.to_numpy(), ref_gold.usd.to_numpy())
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = tables_mfe(days, sym)
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        g = None if n == "2011-14" else gold
        ref = BR.runs(t, days, B.STEPS, 600.0, dq, extra=None if g is None else ref_gold, strong=st, guard=1500.0, strong_below=1000.0)
        say(f"{n}:")
        for mode in ("eod", "intraday", "intraday, guard knows"):
            r = runs_pro(t, days, B.STEPS, 600.0, dq, mode=mode, extra=g, strong=st)
            if mode == "eod":
                assert len(r) == len(ref) and (r.lost.to_numpy() == ref.lost.to_numpy()).all() and np.allclose(r.profit, ref.profit), "not as bad_runs"
            say(f"   {mode:22s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                f"worst ${r.profit.min():,.0f}, closest to the floor median ${r.cush_lo.median():,.0f}, worst ${r.cush_lo.min():,.0f}")
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
