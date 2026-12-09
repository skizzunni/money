# ruff: noqa: E501
"""Docs 229: Toby Crabel's narrow-range days (2026-12-09, the user: "keep thinking of new ideas"). Never tested here.
Crabel ("Day Trading with Short Term Price Patterns and Opening Range Breakout", 1990): after the narrowest daily
range of the last 7 (NR7) or 4 (NR4) sessions, or an inside day, the next session tends to expand, so an
opening-range breakout on those days should do better than on every day. Opening-range breakouts on all days were
tested before (sections 2, 202, 213); the narrow-range condition is new.

Rules (fixed before running; 5-minute regular-hours bars): the condition on day i-1's range (high - low, 09:30-16:00):
"nr7" narrower than each of the 6 before, "nr4" than each of the 3 before, "inside" its high below and low above day
i-2's, "all" every day (the control). The opening range: the first 15 / 30 minutes; a stop order a tick past its high
(low), resting until 12:00, filled at the order or a worse open, plus a tick; a bar crossing both sides: no trade.
The stop a tick past the other side, at most 100 points from the entry; target none (out 15:55) or 2R; one a day.
Grid 16: condition 4 x range 15 / 30 x target none / 2R. Pass: a narrow-range variant with PF > 1 on dev NQ 2015-19,
unseen NQ 2020 - Jun 2025, unseen ES, the live MNQ months and 2011-14, AND a PF above its "all" twin on dev and unseen
NQ (else the condition adds nothing). A pass goes to the account test (sections 225, 228).

    ZOO_DATA=<data dir> python zoo/narrow_range.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage225_narrow_range.csv")


def _rng(days, i, j):
    return H.prev(days, i, "h", j) - H.prev(days, i, "l", j)


def cond_ok(days, i, cond):
    if cond == "all":
        return i >= 7
    if i < 8:
        return False
    if cond == "inside":
        return H.prev(days, i, "h", 1) < H.prev(days, i, "h", 2) and H.prev(days, i, "l", 1) > H.prev(days, i, "l", 2)
    k = 7 if cond == "nr7" else 4
    r1 = _rng(days, i, 1)
    return all(r1 < _rng(days, i, j) for j in range(2, k + 1))


def nr(days, i, tick, cond="nr7", n=30, tgt="none", last=720, cap=100.0):
    if not cond_ok(days, i, cond):
        return []
    d = days[i]
    o, h, lo, mm = d["o"], d["h"], d["l"], d["mm"]
    rng = mm < 570 + n
    if rng.sum() < n // 5:
        return []
    hi, lw = h[rng].max(), lo[rng].min()
    up, dn = hi + tick, lw - tick
    for b in np.flatnonzero(~rng):
        if mm[b] >= last:
            return []
        a, z = h[b] >= up, lo[b] <= dn
        if a and z:
            return []
        if not (a or z):
            continue
        side = 1 if a else -1
        lvl = up if a else dn
        e = (max(o[b], lvl) if side > 0 else min(o[b], lvl)) + side * tick
        stop = (lw - tick) if side > 0 else (hi + tick)
        if side * (e - stop) > cap:
            stop = e - side * cap
        stop = round(stop / tick) * tick
        risk = side * (e - stop)
        target = e + side * 2 * risk if tgt == "2R" else np.nan
        _, x, xb, why = H.walk(d, b, side, stop, target, 955, tick, entry=e)
        return [(side, b, e, x, why, xb)]
    return []


GRID = [dict(cond=c, n=n, tgt=t) for c, n, t in itertools.product(("nr7", "nr4", "inside", "all"), (15, 30), ("none", "2R"))]
SETS = ("dev", "unseen_nq", "unseen_es", "live", "2011-14")


def load():
    import iq_orb_checks as Q
    with open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb") as f:
        sets = pickle.load(f)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    return sets


def main():
    sets = load()
    rows = []
    for p in GRID:
        row = dict(p)
        for n in SETS:
            days, sym = sets[n]
            t = H.trades_of(nr, days, sym, **p)
            s = H.summary("live", t, days)
            for k in ("pf", "trades", "net", "win"):
                row[f"{n}_{k}"] = s.get(k, 0)
        rows.append(row)
    df = pd.DataFrame(rows)
    base = df[df.cond == "all"].set_index(["n", "tgt"])
    df["beats_all"] = [(r.cond != "all") and all(r[f"{s}_pf"] > base.loc[(r.n, r.tgt), f"{s}_pf"] for s in ("dev", "unseen_nq")) for _, r in df.iterrows()]
    df["passes"] = (df[[f"{s}_pf" for s in SETS]] > 1).all(axis=1) & df.beats_all
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["cond", "n", "tgt"] + [f"{s}_{k}" for s in SETS for k in ("pf", "trades")] + ["dev_net", "unseen_nq_net", "beats_all"]
    print(df[cols].to_string(index=False))
    print(f"pass: {int(df.passes.sum())} of {int((df.cond != 'all').sum())} narrow-range variants")
    print(f"\nwrote {OUT}")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


PASSED = [dict(cond="inside", n=30, tgt="2R"), dict(cond="nr4", n=30, tgt="none"), dict(cond="nr4", n=30, tgt="2R"),
          dict(cond="nr7", n=30, tgt="none")]  # the 4 passing variants (stage225 csv); the first has the highest dev PF


def account_check():
    """Docs 229, fixed before running: each passing variant beside band + gold on 12-month starts (sized like them;
    no trade on FOMC days or the news rule's no-trade days, as the band); added only if no set loses more starts and
    the median rises on dev, unseen and 2011-14. The pick by the usual rule: the highest dev PF (inside, 30, 2R)."""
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
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
        print(f"{n:9s} shipped              : lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, worst ${r.profit.min():,.0f}", flush=True)
        for p in PASSED:
            lt = H.trades_of(nr, days, sym, **p)
            lt = lt[~lt.d.isin(C.FOMC)]
            lt = lt[[dq(d, 1) != 0 for d in lt.d]][["d", "usd"]]
            ex = lt if g is None else pd.concat([g, lt])
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            lab = f"+ {p['cond']} {p['n']} {p['tgt']}"
            print(f"{n:9s} {lab:21s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}  (alone, 1 contract: {len(lt)} trades, ${lt.usd.sum():,.0f})", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()


def follow_up(gate=3500.0, p=None):
    """Docs 229 follow-up, fixed before running (after the account test: nr4 30 none raised the median +80% / +51% on
    dev / unseen with no start lost, but lowered 2011-14's): the same leg traded only once the account is +$3,500 over
    $50,000 (the band on 3 contracts; section 213's follow-up gate), gold unchanged from +$0. Same pass rule: no set
    loses more starts, and the median rises on dev, unseen and 2011-14."""
    import inspect
    import pickle
    import textwrap

    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import iq_orb_checks as Q
    import iqcapital as IQ
    p = p or dict(cond="nr4", n=30, tgt="none")
    src = textwrap.dedent(inspect.getsource(BR.runs))
    a = "            if g is not None:\n                prof = bal - 50000.0\n"
    b = ("            if d in NRX[0] and bal - 50000.0 >= NRX[1] and not on:\n"
         "                g = np.concatenate([g, NRX[0][d]]) if g is not None else NRX[0][d]\n" + a)
    assert src.count(a) == 1
    ns = dict(BR.__dict__)
    ns["NRX"] = [{}, gate]
    exec(src.replace(a, b), ns)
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
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        lt = H.trades_of(nr, days, sym, **p)
        lt = lt[~lt.d.isin(C.FOMC)]
        lt = lt[[dq(d, 1) != 0 for d in lt.d]]
        for lab, x in (("shipped", {}), (f"+ {p['cond']} {p['n']} {p['tgt']} from +${gate:,.0f}", {d: q.usd.to_numpy() for d, q in lt.groupby("d")})):
            ns["NRX"][0] = x
            r = ns["runs"](t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:30s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}, cushion low median ${r.cush_lo.median():,.0f}", flush=True)


if __name__ == "__main__" and "follow" in sys.argv and "follow2" not in sys.argv:
    follow_up()


def no_overlap(days, lt, p):
    """The leg's trades less those overlapping a band trade in time (always the same side in 2015-25): the account then
    never holds more MNQ than the band's own size (the user's 3-contract cap)."""
    import bench as B
    import strats as S
    by = {x["d"]: i for i, x in enumerate(days)}
    keep = []
    for d in lt.d:
        i = by[d]
        s_, eb, *_r, xb = nr(days, i, 0.25, **p)[0]
        bt = S.everyday(days, i, tick=0.25, legs=(("gap_go", B.GAP), ("noise", B.BAND))) or []
        keep.append(not any(len(b) >= 6 and b[1] <= xb and eb <= b[5] for b in bt))
    return lt[keep]


def follow_up2(gate=3500.0):
    """Docs 229 follow-up 2, fixed before running: follow_up's leg without the trades that overlap a band trade."""
    import inspect

    src = inspect.getsource(follow_up)
    a = "        lt = lt[[dq(d, 1) != 0 for d in lt.d]]\n"
    assert src.count(a) == 1
    src = src.replace(a, a + "        lt = no_overlap(days, lt, p)\n").replace("def follow_up(", "def _fu2(")
    ns = dict(globals())
    exec(src, ns)
    ns["_fu2"](gate)


if __name__ == "__main__" and "follow2" in sys.argv:
    follow_up2()
