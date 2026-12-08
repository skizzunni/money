# ruff: noqa: E501
"""Docs 225: the opening-drive reversal "snipe" (2026-12-08). The user sent a screenshot of today's NQ: from the 09:30
open (26,573) a 250-point drive to 26,821.5 by 09:50, through the London high (26,742), then one 5-minute bar back to
26,624 and on to 26,482 by 11:00; a short from 26,706 shown +$11,660 on 3 NQ, and: "you need to be able to snipe trades
like these". The shipped band made no trade (the drive topped before its first check at 10:00). Sections 16, 17, 193,
211, 220 and 222 rejected sweep / break-of-structure / close-back-inside / order-block / climax entries; new here is
the entry as a resting stop order a tick past the bar that made the high ("stop", the snipe: it fills as the reversal
starts, without waiting for a close), next to the close-confirmed versions.

Rules (short; long the mirror), fixed before running:
- Drive: the session high since 09:30 is at least `drive` x the 14-session average regular-hours range above the open,
  and above at least one of the London high, the Asia high and the prior day's high (liquidity taken).
- The high bar: the bar that made that high. Entry:
  "stop": a sell stop a tick under the high bar's low, resting from the next bar; a new high moves it to the new high
          bar's low; a bar that makes a new high and trades through the resting order fills (and is then stopped:
          the conservative order); fills at the order or a worse open, plus a tick.
  "engulf": a bar closing under the high bar's low; in at the next bar's open.
  "choch": a bar closing under the lowest low of the 3 bars before the high bar; in at the next bar's open.
  Within 12 bars of the high bar; nothing arms or fills from `end`; one trade a day (the first side).
- Stop: a tick above the session high; risk 4-100 points ($200 a micro, the band's hard stop), else no trade.
- Target: "open" the 09:30 open, "level" the London low (untaken since 09:30), both at least 1R away or no trade;
  "2R"; out at 15:55 otherwise.
Grid 36: drive 0.25 / 0.4 x entry stop / engulf / choch x target open / level / 2R x end 10:30 / 11:30.
Pass: PF > 1 on dev NQ 2015-19, unseen NQ 2020-25/06, unseen ES and the live MNQ months (sections 17, 193, 220).
If any pass: the account test as section 220 (beside band + gold, 12-month starts; added only if no set loses more
starts and the median rises on dev, unseen and 2011-14).

    ZOO_DATA=<data dir> python zoo/drive_reversal.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage221_drive_reversal.csv")
SETS = None


def _tick(x, tick):
    return round(x / tick) * tick


def avg_range(days, i, n=14):
    if i < n:
        return np.nan
    return float(np.mean([(days[i - j]["h"].max() - days[i - j]["l"].min()) * days[i]["s"] / (days[i - j]["s"] or 1.0)
                          for j in range(1, n + 1)]))


def drev(days, i, tick, drive=0.25, entry="stop", tgt="open", end=630, window=12, cap=100.0, min_risk=4.0):
    ar = avg_range(days, i)
    if np.isnan(ar):
        return []
    d = days[i]
    o, h, lo, c, mm = d["o"], d["h"], d["l"], d["c"], d["mm"]
    ss = d.get("sess", {})
    a_h, a_l = ss.get("asia", (np.nan, np.nan))
    l_h, l_l = ss.get("london", (np.nan, np.nan))
    pdh, pdl = H.prev(days, i, "h"), H.prev(days, i, "l")
    n, op = len(c), o[0]

    def armed(side, p):  # the drive and the sweep, as of the high (low) bar p
        ext = h[:p + 1].max() if side < 0 else lo[:p + 1].min()
        if side * (op - ext) < drive * ar:
            return False
        lv = [x for x in ((l_h, a_h, pdh) if side < 0 else (l_l, a_l, pdl)) if not np.isnan(x)]
        return any((ext > x) if side < 0 else (ext < x) for x in lv)

    def trade(side, r, e, ext):
        stop = _tick(ext - side * tick, tick)  # a tick past the session extreme
        risk = side * (e - stop)
        if risk < min_risk or risk > cap:
            return None
        if tgt == "2R":
            target = _tick(e + side * 2 * risk, tick)
        else:
            lvl = op if tgt == "open" else (l_l if side < 0 else l_h)
            if np.isnan(lvl) or side * (lvl - e) < risk:
                return None
            if tgt == "level" and ((side < 0 and lo[:r].min() <= lvl) or (side > 0 and h[:r].max() >= lvl)):
                return None  # already taken
            target = _tick(lvl, tick)
        return target

    # bar by bar, both sides (-1: the short after an up drive), the first trade of the day
    hb = {-1: None, 1: None}  # the high bar (side -1) / low bar (side 1)
    for k in range(n):
        if mm[k] >= end:
            return []
        for side in (-1, 1):
            p = hb[side]
            if p is not None and k > p and k - p <= window:
                ext = h[:k].max() if side < 0 else lo[:k].min()
                if entry == "stop":
                    px = _tick(lo[p] - tick if side < 0 else h[p] + tick, tick)
                    hit = lo[k] <= px if side < 0 else h[k] >= px
                    if hit:
                        e = (min(o[k], px) if side < 0 else max(o[k], px)) + side * tick
                        ext2 = max(ext, h[k]) if side < 0 else min(ext, lo[k])
                        # a bar that also made a new extreme: filled, then stopped at the old extreme's stop
                        target = trade(side, k, e, ext)
                        if target is None:
                            hb[side] = None
                            continue
                        if (side < 0 and h[k] > ext) or (side > 0 and lo[k] < ext):
                            stop = _tick(ext - side * tick, tick)
                            x = stop - side * tick
                            return [(side, k, e, x, "stop", k)]
                        _, x, xb, why = H.walk(d, k, side, _tick(ext2 - side * tick, tick), target, 955, tick, entry=e)
                        return [(side, k, e, x, why, xb)]
                else:
                    if entry == "engulf":
                        lvl = lo[p] if side < 0 else h[p]
                    else:
                        if p < 3:
                            lvl = np.nan
                        else:
                            lvl = lo[p - 3:p].min() if side < 0 else h[p - 3:p].max()
                    if not np.isnan(lvl) and ((side < 0 and c[k] < lvl) or (side > 0 and c[k] > lvl)) and k + 1 < n and mm[k + 1] < end:
                        ext2 = max(ext, h[k]) if side < 0 else min(ext, lo[k])
                        e = o[k + 1] + side * tick
                        target = trade(side, k + 1, e, ext2)
                        if target is None:
                            hb[side] = None
                            continue
                        _, x, xb, why = H.walk(d, k + 1, side, _tick(ext2 - side * tick, tick), target, 955, tick, entry=e)
                        return [(side, k + 1, e, x, why, xb)]
        # after bar k closes: a new session extreme makes bar k the high / low bar if the drive and sweep hold
        if h[k] >= h[:k + 1].max():
            hb[-1] = k if armed(-1, k) else None
        if lo[k] <= lo[:k + 1].min():
            hb[1] = k if armed(1, k) else None
    return []


def _init():
    global SETS
    with open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb") as f:
        SETS = pickle.load(f)


def run(p):
    row = dict(p)
    for name, (days, sym) in SETS.items():
        t = H.trades_of(drev, days, sym, **p)
        s = H.summary(name, t, days)
        for k in ("pf", "trades", "days_traded", "net", "win"):
            row[f"{name}_{k}"] = s.get(k, 0)
    return row


GRID = [dict(drive=a, entry=b, tgt=c, end=e) for a, b, c, e in
        itertools.product((0.25, 0.4), ("stop", "engulf", "choch"), ("open", "level", "2R"), (630, 690))]


def main() -> None:
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=_init) as ex:
        rows = list(ex.map(run, GRID))
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    sets = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in sets]] > 1).all(axis=1)
    pd.set_option("display.width", 250)
    cols = ["drive", "entry", "tgt", "end"] + [f"{s}_{k}" for s in sets for k in ("pf", "trades")] + ["dev_win", "unseen_nq_net"]
    print(df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in sets:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all four: {int(df.passes.sum())} of {len(df)}")
    print("\nmedian PF by entry:\n" + df.groupby("entry")[[f"{s}_pf" for s in sets]].median().to_string())
    print("\nmedian PF by target:\n" + df.groupby("tgt")[[f"{s}_pf" for s in sets]].median().to_string())
    print(f"\nwrote {OUT}")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


SURV = dict(drive=0.25, entry="engulf", tgt="level", end=630)  # the one variant passing all four sets (stage221 csv)


def account_check():
    """Docs 225, fixed before running (as section 220): the survivor beside the shipped band + gold on 12-month starts,
    with its 2011-14 PF first; added only if no set loses more starts and the median rises on dev, unseen and 2011-14.
    Reuses order_block.account_check's code with this strategy in place of the order block."""
    import inspect
    import textwrap

    import iq_orb_checks as Q
    import order_block as OB
    import overnight as ON
    days = Q.cfd_sets()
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
    s = H.summary("era", H.trades_of(drev, days, "MNQ", **SURV), days)
    print(f"2011-14 (fixed as a check): PF {s.get('pf', 0)}, {s.get('trades', 0)} trades, net ${s.get('net', 0):,} a contract", flush=True)
    pd.DataFrame([dict(SURV, pf=s.get("pf", 0), trades=s.get("trades", 0), net=s.get("net", 0))]).to_csv(OUT.replace(".csv", "_2011_14.csv"), index=False)
    src = textwrap.dedent(inspect.getsource(OB.account_check))
    for a, b in (('p = dict(entry="mid", tgt="asia", sweep=True, end=660)', "p = dict(SURV)"),
                 ("H.trades_of(ob, ", "H.trades_of(drev, "), ('"+ order block"', '"+ drive rev"'),
                 ("order block alone", "drive reversal alone"), ("era = pd.read_csv(OUT.replace", "era = pd.read_csv(MYOUT.replace")):
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(OB.__dict__)
    ns.update(drev=drev, SURV=SURV, MYOUT=OUT)
    exec(src, ns)
    ns["account_check"]()


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
