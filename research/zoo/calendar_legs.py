# ruff: noqa: E501
"""Docs 228: calendar days as their own long trades on MNQ (2026-12-09, the user: "keep thinking of new ideas").
Section 75 tested calendar days only as filters on the band's trades; as standalone long trades they are new here.
The best-known calendar anomalies in US index futures:
- the pre-FOMC drift (Lucca and Moench 2015, "The Pre-FOMC Announcement Drift"): the index rises in the hours before
  the 14:00 statement. The shipped band takes no trade on FOMC days (section 180), so this leg never meets it;
  Take Profit Trader's news rule bars a position from 13:59, so out at 13:55.
- the turn of the month (Lakonishok and Smidt 1988; McConnell and Xu 2008): the last trading day and the first three
  of the month.
- the day before a market holiday (Ariel 1990).

Rules (long MNQ, fixed before running; 1-minute bars, in at the first bar's open at or after the start, out at the
first bar's open at or after the end, each within 10 minutes; a tick of slippage each way, $0.62 a side):
  "fomc_rth"   FOMC days 09:35 - 13:55        "fomc_night" FOMC days 18:00 (the evening before) - 13:55
  "tom"        the last trading day of the month and the first three, 09:35 - 15:55
  "preh"       the trading day before a weekday market holiday, 09:35 - 15:55 (an early close: no trade)
  x stop none / 100 points (at today's NQ level; ES a fifth). Grid 8.
Trading days and holidays from the complete series (NQ 1-minute 2015 - Jun 2025, the CFD 2011-14, the user's live
export 2026; ES uses NQ's calendar, its own data has gaps). Pass: PF > 1 on dev NQ 2015-19, unseen NQ 2020 - Jun 2025,
unseen ES and 2011-14 (live shown, too few FOMC days to judge). A pass goes to the account test (sections 225, 226).

    ZOO_DATA=<data dir> python zoo/calendar_legs.py [<yahoo NQ=F 5m pickle>]   (from research/)
"""
from __future__ import annotations

import datetime as dt
import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402
import overnight_drift as O  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage224_calendar_legs.csv")
FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)
WINS = {"fomc_rth": (935, 1255), "fomc_night": (0, 1255), "tom": (935, 1315), "preh": (935, 1315)}
LIVE_HOLIDAYS = {dt.date(2026, 7, 3), dt.date(2026, 9, 7), dt.date(2026, 11, 26)}  # CME equity closures in the live months


def trading_days(S: dict) -> list:
    """Sessions with 300+ regular-hours minutes (a holiday's Globex-only session is not one)."""
    out = []
    for d, v in S.items():
        off = v[0]
        if np.sum((off >= O.RTH[0]) & (off < O.RTH[1])) >= 300 or (len(off) < 400 and np.sum((off >= O.RTH[0]) & (off < O.RTH[1])) >= 60):
            out.append(d)  # (the second clause: Yahoo's 5-minute bars, 78 a session)
    return sorted(out)


def calendars(sets: dict) -> tuple[set, set]:
    tds = set()
    for n in ("dev", "unseen_nq", "2011-14", "live"):
        tds |= set(trading_days(sets[n][0]))
    tds = sorted(tds)
    first, last = tds[0], tds[-1]
    have = set(tds)
    hol = set()
    d = first
    while d <= last:
        if d.weekday() < 5 and d not in have:
            hol.add(d)
        d += dt.timedelta(days=1)
    hol = {h for h in hol if not (dt.date(2025, 6, 30) < h < dt.date(2026, 6, 29))} | LIVE_HOLIDAYS  # no data between the sets
    preh = set()
    for d in tds[:-1]:
        nxt = d + dt.timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += dt.timedelta(days=1)
        if nxt in hol:
            preh.add(d)
    tom = set()
    s = pd.Series(tds, index=pd.to_datetime(tds))
    for _, g in s.groupby(s.index.to_period("M")):
        v = list(g.values)
        if len(v) >= 15:  # a month held whole
            tom |= {v[-1]} | set(v[:3])
    return preh, tom


def legs(S, which, stop, pv, preh, tom):
    st, en = WINS[which]
    O.WIN["_cal"] = (st, en)
    t = O.nights(S, "_cal", "all", stop, pv=pv)
    keep = FOMC if which.startswith("fomc") else (tom if which == "tom" else preh)
    return t[t.d.isin(keep)].reset_index(drop=True)


GRID = [dict(which=w, stop=s) for w, s in itertools.product(WINS, (0.0, 100.0))]
SETS = ("dev", "unseen_nq", "unseen_es", "2011-14", "live")


def main(yahoo):
    sets = O.load_sets(yahoo)
    preh, tom = calendars(sets)
    print(f"pre-holiday days {len(preh)}, turn-of-month days {len(tom)}, FOMC days {len(FOMC)}", flush=True)
    rows = []
    for p in GRID:
        row = dict(p)
        for n in SETS:
            S, sym = sets[n]
            pv = H.SPEC[sym][1]
            stop = p["stop"] * (0.2 if sym == "MES" else 1.0)
            t = legs(S, p["which"], stop, pv, preh, tom)
            for k, v in O.stats(t).items():
                row[f"{n}_{k}"] = v
        rows.append(row)
    df = pd.DataFrame(rows)
    need = ("dev", "unseen_nq", "unseen_es", "2011-14")
    df["passes"] = (df[[f"{n}_pf" for n in need]] > 1).all(axis=1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["which", "stop"] + [f"{n}_{k}" for n in SETS for k in ("pf", "trades")] + [f"{n}_net" for n in SETS] + ["dev_yrs_up", "unseen_nq_yrs_up", "dev_worst"]
    print(df[cols].to_string(index=False))
    print(f"pass (dev, unseen NQ, ES, 2011-14): {int(df.passes.sum())} of {len(df)}")
    print(f"\nwrote {OUT}")




def account_check(which="fomc_night", stop=0.0):
    """Docs 228, fixed before running: the passing leg beside band + gold on 12-month starts (sized like them), FOMC
    days with an 08:30 volume spike of 2x or more skipped (the news rule); added only if no set loses more starts and
    the median rises on dev, unseen and 2011-14."""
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
    ns = O.load_sets(None)
    preh, tom = calendars(ns)
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        lt = legs(ns[n][0], which, stop, 2.0, preh, tom)
        lt = lt[[dq(d, 1) == 1 for d in lt.d]][["d", "usd"]]
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        for lab, ex in (("shipped", g), (f"+ {which}", lt if g is None else pd.concat([g, lt]))):
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:14s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}, cushion low median ${r.cush_lo.median():,.0f}", flush=True)
        print(f"{n:9s} {which} alone, 1 contract, news days skipped: {len(lt)} trades, ${lt.usd.sum():,.0f}", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
elif __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
