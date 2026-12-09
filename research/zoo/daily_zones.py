# ruff: noqa: E501
"""Docs 233: "daily high / low zones" (2026-12-09; screenshots of a TikTok the user sent, @chebito87: "an indicator that
predicts the daily high and low. The zones appear every day at 12:00 AM. When the price reaches one of these zones,
you can plan your entry"; trades bought at the green (low) zone, the stop under it, the target the red (high) zone;
"90% winrate over 4 years" on a chart titled "Monthly Zone Coverage", "daily extreme inside zone (%)", High / Low near
90%, Both near 80%; "Accuracy vs. Error Tolerance", "allowed error around forecast centre: +- ADR20", about 90% of days
at +-0.25 ADR20). The indicator's forecast is not shown, so this tests the plainest one that could make those charts:
the midnight open plus / minus the usual distance to the day's high / low, in ADR20s. Two questions: does that plain
forecast already reach the clip's coverage (then the 90% says nothing about an edge), and does trading the zones pay.

Rules fixed before running (all sets, prices as each set's raw points; distances as a fraction of the midnight open):
- The day: 00:00-16:00 New York. O0 the 00:00 bar's open; H / L the day's high / low over 00:00-16:00.
- ADR20: the mean of (H - L) / O0 over the previous 20 days. up = (H - O0) / O0 / ADR20, dn = (O0 - L) / O0 / ADR20;
  a / b the medians of up / dn over the previous 250 days (at least 60), nothing from the day itself.
- Forecast centres Hc = O0 (1 + a ADR20), Lc = O0 (1 - b ADR20); a zone is a centre +- w ADR20 (times O0).
- Coverage: the share of days H is within the high zone, L within the low zone, both; at w = 0.25 (the clip's chart).
- The trade: long a limit at the low zone ("edge": its top Lc + w; "centre": Lc), the stop a tick under the zone's
  bottom Lc - w, the target the high zone's bottom Hc - w (a tick through); short the mirror. The first zone reached
  takes the day's one trade (both on one bar: no trade); the stop is checked first on every bar; out at 15:55 otherwise.
  A tick of slippage on stop and time exits, $0.62 a side, 1 contract for the PF.
- Grid 8: w 0.10 / 0.25 x entry edge / centre x window from 00:00 / from 09:30 (entries until 15:30).
Pass: PF > 1 on dev NQ 2015-19, unseen NQ 2020 - Jun 2025, ES, 2011-14 and the live months. A pass goes to the account
test; the average stop in dollars at 3 MNQ is printed too (TPT's trail is $2,000).

    ZOO_DATA=<data dir> python zoo/daily_zones.py [<yahoo NQ=F 5m pickle>]   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402
import overnight_drift as O  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage229_daily_zones.csv")
MID, RTH, LAST, END = 360, 930, 1290, 1315  # minutes from 18:00: 00:00, 09:30, 15:30, 15:55


def days(S: dict) -> list:
    """[(date, i0, i_end, O0, H, L, ADR20, a, b)] with the forecast inputs from earlier days only."""
    rows = []
    for d in sorted(S):
        off, o, h, lo, c, s, ins = S[d]
        i0, ie = np.searchsorted(off, MID), np.searchsorted(off, END)
        if i0 >= len(off) or off[i0] >= MID + 10 or ie >= len(off) or off[ie] >= END + 10 or ie - i0 < 60:
            continue
        if ins[i0] != ins[ie]:
            continue
        seg = slice(i0, ie)
        rows.append([d, i0, ie, o[i0], h[seg].max(), lo[seg].min()])
    t = pd.DataFrame(rows, columns=["d", "i0", "ie", "o0", "hi", "lo"])
    t["rng"] = (t.hi - t.lo) / t.o0
    t["adr"] = t.rng.shift(1).rolling(20).mean()
    t["up"] = (t.hi - t.o0) / t.o0 / t.adr
    t["dn"] = (t.o0 - t.lo) / t.o0 / t.adr
    t["a"] = t.up.shift(1).rolling(250, min_periods=60).median()
    t["b"] = t.dn.shift(1).rolling(250, min_periods=60).median()
    return t.dropna().reset_index(drop=True)


def coverage(t: pd.DataFrame, w=0.25) -> tuple:
    hc, lc = t.o0 * (1 + t.a * t.adr), t.o0 * (1 - t.b * t.adr)
    z = w * t.adr * t.o0
    ch, cl = (t.hi - hc).abs() <= z, (t.lo - lc).abs() <= z
    return ch.mean(), cl.mean(), (ch & cl).mean()


def trade(v, r, w, entry, start, tick=0.25):
    off, o, h, lo, c, s, ins = v
    adr = r.adr * r.o0
    hc, lc = r.o0 + r.a * adr, r.o0 - r.b * adr
    le = lc + w * adr if entry == "edge" else lc
    se = hc - w * adr if entry == "edge" else hc
    ls, ss = lc - w * adr - tick, hc + w * adr + tick
    lt, st = hc - w * adr, lc + w * adr
    if lt <= le or st >= se:
        return None
    a = max(int(r.i0), int(np.searchsorted(off, start)))
    b = int(np.searchsorted(off, LAST))
    fl = np.flatnonzero(lo[a:b] <= le - tick)
    fs = np.flatnonzero(h[a:b] >= se + tick)
    jl = fl[0] if len(fl) else 10**9
    js = fs[0] if len(fs) else 10**9
    if jl == js:
        return None
    side, j = (1, a + jl) if jl < js else (-1, a + js)
    e = (min(o[j], le) if side > 0 else max(o[j], se))
    stp, tgt = (ls, lt) if side > 0 else (ss, st)
    ie = int(r.ie)
    for k in range(j, ie):
        if (lo[k] <= stp) if side > 0 else (h[k] >= stp):
            x = (min(o[k], stp) if k > j else stp) if side > 0 else (max(o[k], stp) if k > j else stp)
            return side, (x - side * tick - e) * side, abs(e - stp)
        if k > j and ((h[k] >= tgt + tick) if side > 0 else (lo[k] <= tgt - tick)):
            return side, (tgt - e) * side, abs(e - stp)
    return side, (o[ie] - side * tick - e) * side, abs(e - stp)


def main(yahoo):
    sets = O.load_sets(yahoo)
    lines = []
    T = {}
    for n, (S, _sym) in sets.items():
        T[n] = t = days(S)
        ch, cl, cb = coverage(t)
        lines.append(f"{n}: {len(t)} days {t.d.iloc[0]} - {t.d.iloc[-1]}; a {t.a.median():.2f} b {t.b.median():.2f} ADR20 {t.adr.median():.2%}; "
                     f"coverage at +-0.25 ADR20: high {ch:.1%} low {cl:.1%} both {cb:.1%} (the clip: ~90 / ~90 / ~80)")
        print(lines[-1], flush=True)
    rows = []
    for w, entry, start in itertools.product((0.10, 0.25), ("edge", "centre"), (MID, RTH)):
        row = dict(w=w, entry=entry, start="00:00" if start == MID else "09:30")
        for n, (S, sym) in sets.items():
            pv = H.SPEC[sym][1]
            res = []
            for r in T[n].itertuples():
                k = S[r.d][5][int(r.i0)]  # today's-level points per raw point
                tr = trade(S[r.d], r, w, entry, start)
                if tr:
                    res.append((tr[1] * k * pv - 2 * H.FEE, tr[2] * k * pv * 3))
            t = pd.DataFrame(res, columns=["usd", "risk3"])
            gp, gl = t.usd[t.usd > 0].sum(), -t.usd[t.usd < 0].sum()
            row[f"{n}_pf"] = round(float(gp / max(gl, 1e-9)), 2) if len(t) else 0.0
            row[f"{n}_trades"] = len(t)
            row[f"{n}_win"] = round(float((t.usd > 0).mean()), 3) if len(t) else 0.0
            row[f"{n}_stop3"] = round(float(t.risk3.mean())) if len(t) else 0
        rows.append(row)
    df = pd.DataFrame(rows)
    names = list(sets)
    df["passes"] = (df[[f"{n}_pf" for n in names]] > 1).all(axis=1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 320)
    cols = ["w", "entry", "start"] + [f"{n}_{k}" for n in names for k in ("pf", "trades", "win")] + ["unseen_nq_stop3", "live_stop3"]
    lines.append(df[cols].to_string(index=False))
    lines.append(f"pass all five: {int(df.passes.sum())} of {len(df)}")
    print("\n".join(lines[-2:]))
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
