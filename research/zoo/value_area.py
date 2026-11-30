# ruff: noqa: E501
"""Docs 194: the prior day's value area (market profile) on MNQ: never tested before in this repo (2026-11-30, the user:
"need more ideas and more innovations").

The value area: the prior regular session's (09:30-16:00) volume profile from its 5-minute bars, each bar's volume
spread evenly over its range in bins of 0.02% of price (about 5 NQ points); the point of control (POC) the busiest bin;
the value area the contiguous bins around the POC holding 70% of the volume, grown each step toward the busier side
(VAL its low, VAH its high). In today's price scale.

Rules, fixed before running (30 variants; one trade a day; entries at the next 5-minute open; the stop capped at 100
points, the shipped $200 hard stop on 1 MNQ; out at 15:55; the harness's 1-tick slippage and $0.62 a side):
- "80" (the 80% rule): the day opens (09:30) outside the prior value area; once `acc` consecutive 5-minute closes are
  back inside it (acc 1, 6 = one 30-minute period, 12 = two, the textbook rule), trade toward the other side: target
  the far edge ("far") or the POC ("poc"); stop the day's extreme beyond the edge so far ("ext") or the re-entered edge
  plus a quarter of the value area's width ("edge"); entries until 14:00 / 15:00. 24 variants.
- "fade": the day opens inside the value area; the first 5-minute bar that trades past VAH (VAL) and closes back inside
  is a short (long), stop a tick past that bar's extreme, target the POC or the far edge; until 14:00 / 15:00. 4.
- "accept": the day opens outside and every 5-minute close to 10:30 stays outside (acceptance): in the open's way at
  10:30, the stop at the value area's edge, target 2R or none (out at 15:55). 2.
A variant passes only with PF > 1 on all four sets (dev NQ 2015-19, unseen NQ 2020-25/06, unseen ES, live MNQ) and
at least 30 trades on dev.

    ZOO_DATA=<data dir> python research/zoo/value_area.py
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage187_value_area.csv")
CAP = 100.0


def profile(day: dict, k: float):
    """(VAL, POC, VAH) of a day's 5-minute bars, prices times k (into another day's scale)."""
    lo, hi, v = day["l"] * k, day["h"] * k, day["v"]
    w = float(np.median(day["c"] * k)) * 0.0002
    base = lo.min()
    nb = int((hi.max() - base) // w) + 1
    vol = np.zeros(nb)
    for a, b, x in zip(lo, hi, v, strict=True):
        i0, i1 = int((a - base) // w), int((b - base) // w)
        vol[i0:i1 + 1] += x / (i1 - i0 + 1)
    p = int(np.argmax(vol))
    a = b = p
    tot, need = vol[p], 0.7 * vol.sum()
    while tot < need and (a > 0 or b < nb - 1):
        up = vol[b + 1] if b < nb - 1 else -1.0
        dn = vol[a - 1] if a > 0 else -1.0
        if up >= dn:
            b += 1
            tot += up
        else:
            a -= 1
            tot += dn
    return base + a * w, base + (p + 0.5) * w, base + (b + 1) * w


def va(days, i, tick, mode="80", acc=6, stop_at="ext", tgt="far", end=840):
    if i < 1 or days[i - 1]["v"].sum() <= 0:
        return []
    d = days[i]
    p = days[i - 1]
    k = d["s"] / p["s"] if p["s"] else 1.0
    val, poc, vah = profile(p, k)
    o, h, lo, c, mm = d["o"], d["h"], d["l"], d["c"], d["mm"]
    n = len(c)
    op = o[0]

    def go(side, b, stop, target):
        risk = side * (o[b] - stop)
        if risk <= 0:
            return []
        if risk > CAP:
            stop = o[b] - side * CAP
        px, x, xb, why = H.walk(d, b, side, H_tick(stop, tick), target, 955, tick, at_open=True)
        return [(side, b, px, x, why, xb)]

    if mode == "80":
        if vah >= op >= val:
            return []
        side = -1 if op > vah else 1
        run = 0
        for b in range(n - 1):
            if mm[b] + 5 > end:
                return []
            run = run + 1 if val <= c[b] <= vah else 0
            if run >= acc:
                edge = vah if side < 0 else val
                if stop_at == "ext":
                    stop = (h[:b + 1].max() if side < 0 else lo[:b + 1].min()) - side * tick
                else:
                    stop = edge - side * 0.25 * (vah - val)
                target = (val if side < 0 else vah) if tgt == "far" else poc
                if side * (target - o[b + 1]) <= 0:
                    return []
                return go(side, b + 1, stop, target)
        return []
    if mode == "fade":
        if not vah >= op >= val:
            return []
        for b in range(n - 1):
            if mm[b] + 5 > end:
                return []
            side = -1 if (h[b] > vah and c[b] <= vah) else 1 if (lo[b] < val and c[b] >= val) else 0
            if (h[b] > vah and c[b] > vah) or (lo[b] < val and c[b] < val):
                return []  # broke out instead
            if side:
                stop = (h[b] if side < 0 else lo[b]) - side * tick
                target = poc if tgt == "poc" else (val if side < 0 else vah)
                if side * (target - o[b + 1]) <= 0:
                    return []
                return go(side, b + 1, stop, target)
        return []
    if mode == "accept":
        if vah >= op >= val:
            return []
        side = 1 if op > vah else -1
        b = int(np.searchsorted(mm, 630))
        if b >= n or any(val <= x <= vah for x in c[:b]):
            return []
        stop = vah if side > 0 else val
        risk = min(CAP, side * (o[b] - stop))
        if risk <= 0:
            return []
        target = o[b] + side * 2 * risk if tgt == "2r" else np.nan
        return go(side, b, stop, target)
    return []


def H_tick(x, tick):
    return round(x / tick) * tick


def main() -> None:
    sets = H.load_sets()
    grid = ([dict(mode="80", acc=a, stop_at=s, tgt=t, end=e) for a, s, t, e in
             itertools.product((1, 6, 12), ("ext", "edge"), ("far", "poc"), (840, 900))]
            + [dict(mode="fade", tgt=t, end=e) for t, e in itertools.product(("poc", "far"), (840, 900))]
            + [dict(mode="accept", tgt=t) for t in ("2r", "none")])
    rows = []
    for p in grid:
        row = dict(p)
        for name, (days, sym) in sets.items():
            t = H.trades_of(va, days, sym, **p)
            s = H.summary(name, t, days)
            for key in ("pf", "trades", "net", "win"):
                row[f"{name}_{key}"] = s.get(key, 0)
        rows.append(row)
        print(row, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 30)
    pd.set_option("display.width", 250)
    cols = ["mode", "acc", "stop_at", "tgt", "end"] + [f"{s}_{k}" for s in names for k in ("pf", "trades", "net")]
    print("\n" + df.sort_values("dev_pf", ascending=False)[cols].to_string(index=False))
    for s in names:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all four (and 30+ dev trades): {int(df.passes.sum())} of {len(df)}")
    print("\nmedian PF by mode:\n" + df.groupby("mode")[[f"{s}_pf" for s in names]].median().to_string())


if __name__ == "__main__":
    main()
