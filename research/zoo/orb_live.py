# ruff: noqa: E501
"""Docs 215: the capped overnight-bias ORB (docs 213, iq_orb_checks.orb with cap=100) as a NinjaTrader strategy can
trade it, and the Python reference tests/test_ninjatrader_orb.py holds MnqOvernightOrb.cs to.

What changes from the research rule (the fill price is not known when the order goes in):
  * the stop and target from the signal candle's close (not the next bar's open), on the tick grid: stop = close less
    min(0.3 x the 15-session RTH ATR, 100 points), target = close plus 3x that, set with the entry;
  * the target may fill on the entry bar (NinjaTrader's take-profit works from the fill), the stop first in a bar
    reaching both, a stop gapped through fills at the open;
  * out at market at the 15:25 bar's close (filled at the 15:30 open).
Fixed before running: the live rule ships only if, in the full stack (max_config C4 / C5), it loses no more starts
than shipped on dev / unseen / 2011-14 and its medians stay above the stack without the ORB (C3 / C2).

    ZOO_DATA=<data dir> python zoo/orb_live.py   (from research/)
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iqcapital as IQ  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "verification", "zoo", "stage212_orb_live.txt")


def walk_live(day, i, side, stop, target, exit_m, tick, slip=1):
    """Entry at bar i's open + a tick; each bar: the stop (gapped through: at the open), then the target (a tick
    through it, at the target, the entry bar included); out at the next open after the first bar starting at or after
    exit_m. Returns (entry px, exit px, exit bar, why)."""
    o, h, lo, c, mm = day["o"], day["h"], day["l"], day["c"], day["mm"]
    px = o[i] + side * slip * tick
    for k in range(i, len(o)):
        if (side > 0 and lo[k] <= stop) or (side < 0 and h[k] >= stop):
            fill = min(o[k], stop) if side > 0 else max(o[k], stop)
            return px, fill - side * slip * tick, k, "stop"
        if (side > 0 and h[k] >= target + tick) or (side < 0 and lo[k] <= target - tick):
            return px, target, k, "target"
        if mm[k] >= exit_m:
            if k + 1 < len(o):
                return px, o[k + 1] - side * slip * tick, k + 1, "time"
            return px, c[k] - side * slip * tick, k, "time"
    return px, c[-1] - side * slip * tick, len(o) - 1, "time"


def orb_live(days, i, tick, k=0.3, adx_min=20.0, tmult=3.0, cap=100.0, exit_m=925, **_):
    d = days[i]
    a = IQ.atr15(days, i)
    oh, ol = d["on"]
    if np.isnan(a) or not oh > ol:
        return []
    pos = (d["o"][0] - ol) / (oh - ol)
    bias = 1 if pos >= 2 / 3 else -1 if pos <= 1 / 3 else 0
    b = IQ.bars(d, 15)
    if not bias or len(b) < 3:
        return []
    orh, orl = b[0][1], b[0][2]
    for j in range(1, len(b)):
        c, e, nxt = b[j][3], b[j][4], b[j][5]
        if e > 915 or nxt >= len(d["mm"]):
            break
        if bias * (c - (orh if bias > 0 else orl)) > 0 and (adx_min <= 0 or d["adx15"][j] > adx_min):
            r = min(k * a, cap) if cap else k * a
            stop = round((c - bias * r) / tick) * tick
            target = round((c + bias * tmult * r) / tick) * tick
            px, x, xb, why = walk_live(d, nxt, bias, stop, target, exit_m, tick)
            return [(bias, nxt, px, x, why, xb)]
    return []


def main():
    import pickle
    import warnings

    warnings.filterwarnings("ignore")
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import harness as H
    import iq_orb_checks as Q
    import max_config as M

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
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    say("1. trades, research rule (iq_orb_checks.orb cap 100) vs the live rule (FOMC days off):")
    tabs = {}
    for n, (days, sym) in sets.items():
        for lab, f in (("research", Q.orb), ("live", orb_live)):
            t = H.trades_of(f, days, sym, cap=100.0)
            t = t[~t.d.isin(C.FOMC)]
            tabs[(n, lab)] = t
            say(f"   {n:9s} {lab:8s}: {Q.line(t)}")
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    proxy = E.news_proxy(nw)
    ns = M.runs_max()
    say("2. the full stack (max_config), the ORB by the live rule:")
    cfgs = (("C0 shipped", B.STEPS, False, False), ("C2 + 4/5/6", M.S3, False, False), ("C3 + gold + 4/5/6", M.S3, True, False),
            ("C4 + gold + 4/5/6 + ORB", M.S3, True, True), ("C5 + 4/5/6 + ORB", M.S3, False, True))
    res = {}
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = C.tables(days, sym)
        omap = tabs[(n, "live")].groupby("d").usd.sum().to_dict()
        say(f"   {n}:")
        for lab, steps, g, orb in cfgs:
            if n == "2011-14" and g:
                continue
            top = max(q for _, q in steps)
            dq = proxy if n == "2011-14" else Z.news(days, top)
            ns["ORB"][:] = [omap if orb else None, 3500.0, 1.0]
            r = ns["runs"](t, days, steps, 600.0, dq, max_q=top, extra=gold if g else None, strong=st, guard=1500.0, strong_below=1000.0)
            res[(n, lab)] = r
            say(f"      {lab:24s}: {M.line(r)}")
    ok = True
    for n in ("dev", "unseen_nq", "2011-14"):
        base = res[(n, "C0 shipped")].lost.sum()
        for lab, without in (("C4 + gold + 4/5/6 + ORB", "C3 + gold + 4/5/6"), ("C5 + 4/5/6 + ORB", "C2 + 4/5/6")):
            if (n, lab) not in res:
                continue
            ok &= res[(n, lab)].lost.sum() <= base and res[(n, lab)].profit.median() > res[(n, without)].profit.median()
    say(f"3. pass (no more starts lost than shipped, medians above the stack without the ORB): {ok}")
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
