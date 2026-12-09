# ruff: noqa: E501
"""Docs 232: the "86 model" (2026-12-09; a TikTok the user sent, @quanliquidity1 "How to Trade the NY AM Session", a
paid "P2P 86 Model" indicator on MNQ; its table on screen: "9:30 vs 12AM: Above 12AM Open", "ON H/L Sequence: ONH
Formed 2nd", "9:30 Quadrant: 5.7% from ONH / 0-25", "ON Range %: 2.06% / 2.00-2.50", "Bullish", the overnight high
marked "H: 94.3%"; after a dip from the open a "Golden Ticket" long at about 29,706, the stop about 29,679, the target
the overnight high 29,819). The audio (the rules in words) could not be transcribed here; the rules below are what the
screen shows. Section 177 tested the overnight range for the band, MnqOvernightOrb uses where 09:30 sits in it (a
bias); the overnight-high target after a 09:30 open in its top quarter, with the midnight open and the high-low order,
is new.

Rules fixed before running (long; short the mirror):
- The overnight session 18:00-09:29: its high / low and when each formed; the midnight open (the 00:00 bar's open).
- The setup: 09:30 opens at most 25% of the overnight range below the overnight high, above the midnight open, and the
  overnight high formed after the low ("bullish", "ONH formed 2nd", "0-25").
- The claim first: on setup days, how often the overnight high trades (a tick through) from 09:30 to 12:00 / 16:00.
- The trade (1-minute bars): "open" in at 09:35's open; "dip10" / "dip20" a limit at the 09:30 open less 10% / 20% of
  the overnight range, resting 09:35-11:00 (a tick through to fill). The stop 10% / 20% of the overnight range under
  the entry, at most 150 points at today's NQ level (else no trade); target the overnight high (a tick through); out
  at 12:00 otherwise. One trade a day; a tick of slippage on market and stop fills, $0.62 a side.
Grid 6: entry open / dip10 / dip20 x stop 10% / 20%. Pass: PF > 1 on dev NQ 2015-19, unseen NQ 2020 - Jun 2025, ES,
2011-14 and the live months (the export and Yahoo's bars to Dec 8). A pass goes to the account test.

    ZOO_DATA=<data dir> python zoo/eightysix.py [<yahoo NQ=F 5m pickle>]   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage228_eightysix.csv")
OPEN, MID, NOON, END = 930, 360, 1080, 1320  # minutes from 18:00: 09:30, 00:00, 12:00, 16:00


def setup(v):
    """(side, onh, onl, open, i_open) for a setup day, else None. v: one prep() session."""
    off, o, h, lo, c, s, ins = v
    on = off < OPEN
    if on.sum() < 30:
        return None
    i0 = np.searchsorted(off, OPEN)
    im = np.searchsorted(off, MID)
    if i0 >= len(off) or off[i0] >= OPEN + 5 or im >= len(off) or off[im] >= MID + 10:
        return None
    oh, ol = h[on], lo[on]
    onh, onl = oh.max(), ol.min()
    rng = onh - onl
    if rng <= 0:
        return None
    t_h, t_l = np.argmax(oh), np.argmin(ol)
    op, mo = o[i0], o[im]
    if (onh - op) / rng <= 0.25 and op > mo and t_h > t_l:
        return 1, onh, onl, op, i0
    if (op - onl) / rng <= 0.25 and op < mo and t_l > t_h:
        return -1, onh, onl, op, i0
    return None


def day_trade(v, st, tick, entry, stop_f, cap=150.0):
    off, o, h, lo, c, s, ins = v
    side, onh, onl, op, i0 = st
    k = s[i0]  # today's-level points per raw point
    tk = tick / k
    rng = onh - onl
    tgt = onh if side > 0 else onl
    i_noon = np.searchsorted(off, NOON)
    if i_noon >= len(off):
        return None
    if entry == "open":
        r = np.searchsorted(off, OPEN + 5)
        if r >= i_noon:
            return None
        e = o[r] + side * tk
    else:
        f = 0.10 if entry == "dip10" else 0.20
        lim = op - side * f * rng
        r0, r1 = np.searchsorted(off, OPEN + 5), np.searchsorted(off, OPEN + 90)
        hit = np.flatnonzero((lo[r0:r1] <= lim - tk) if side > 0 else (h[r0:r1] >= lim + tk))
        if not len(hit):
            return None
        r = r0 + hit[0]
        e = min(o[r], lim) if side > 0 else max(o[r], lim)
    if side * (tgt - e) <= 0:
        return None  # already past the target
    stp = e - side * stop_f * rng
    if stop_f * rng * k > cap:
        return None
    seg = slice(r, i_noon + 1)
    hs = (lo[seg] <= stp) if side > 0 else (h[seg] >= stp)
    ht = (h[seg] >= tgt + tk) if side > 0 else (lo[seg] <= tgt - tk)
    if entry == "open":
        ht[0] = False
    i_s = np.argmax(hs) if hs.any() else 10**9
    i_t = np.argmax(ht) if ht.any() else 10**9
    if i_s <= i_t and i_s < 10**9:
        j = r + i_s
        x = ((min(o[j], stp) if side > 0 else max(o[j], stp)) if i_s > 0 else stp) - side * tk
    elif i_t < 10**9:
        x = tgt
    else:
        x = o[i_noon] - side * tk
    return side, (x - e) * side * k


def main(yahoo):
    sets = O.load_sets(yahoo)
    lines = []
    for n, (S, _sym) in sets.items():
        tick = 0.25
        setups = {d: setup(v) for d, v in S.items()}
        setups = {d: x for d, x in setups.items() if x is not None}
        hit12 = hit16 = 0
        for d, (side, onh, onl, _op, i0) in setups.items():
            off, o, h, lo, c, s, ins = S[d]
            tk = tick / s[i0]
            a, b12, b16 = i0, np.searchsorted(off, NOON), np.searchsorted(off, END)
            tgt = onh if side > 0 else onl
            reach = (h >= tgt + tk) if side > 0 else (lo <= tgt - tk)
            hit12 += reach[a:b12].any()
            hit16 += reach[a:b16].any()
        nd = len(S)
        ns_ = max(len(setups), 1)
        lines.append(f"{n}: {len(setups)} setup days of {nd} ({len(setups) / max(nd, 1):.0%}); the overnight extreme taken by 12:00 on {hit12 / ns_:.1%}, by 16:00 on {hit16 / ns_:.1%} (the clip: 94.3%)")
        print(lines[-1], flush=True)
    rows = []
    for entry, sf in itertools.product(("open", "dip10", "dip20"), (0.10, 0.20)):
        row = dict(entry=entry, stop=sf)
        for n, (S, sym) in sets.items():
            pv = H.SPEC[sym][1]
            cap = 150.0 * (0.2 if sym == "MES" else 1.0)
            res = []
            for d, v in S.items():
                st = setup(v)
                if st is None:
                    continue
                tr = day_trade(v, st, 0.25, entry, sf, cap)
                if tr:
                    res.append((d, tr[1] * pv - 2 * H.FEE))
            t = pd.DataFrame(res, columns=["d", "usd"])
            gp, gl = t.usd[t.usd > 0].sum(), -t.usd[t.usd < 0].sum()
            row[f"{n}_pf"] = round(float(gp / max(gl, 1e-9)), 2) if len(t) else 0.0
            row[f"{n}_trades"] = len(t)
            row[f"{n}_net"] = round(float(t.usd.sum())) if len(t) else 0
            row[f"{n}_win"] = round(float((t.usd > 0).mean()), 3) if len(t) else 0.0
        rows.append(row)
    df = pd.DataFrame(rows)
    names = list(sets)
    df["passes"] = (df[[f"{n}_pf" for n in names]] > 1).all(axis=1)
    df.to_csv(OUT, index=False)
    pd.set_option("display.width", 300)
    cols = ["entry", "stop"] + [f"{n}_{k}" for n in names for k in ("pf", "trades", "win")]
    lines.append(df[cols].to_string(index=False))
    lines.append(f"pass all five: {int(df.passes.sum())} of {len(df)}")
    print("\n".join(lines[-2:]))
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
