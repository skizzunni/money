# ruff: noqa: E501
"""Docs 242: the "Rubber Band" mean reversion (2026-12-10; an X post the user sent, @Loofyb0i: a bot said to make
$210,219 in 47 days on 148 Hyperliquid stock perps, long only; its rules as posted: z = (P - mu) / sigma, mu the mean of
the last 240 one-minute bars, sigma the normal stretch; theta fitted from recent bars (dz = -theta z dt + eta dW), the
half-life ln2 / theta; buy only if z <= -2 and the half-life <= 60 minutes; a ladder of 4 slices at z -2 / -2.5 / -3 /
-3.5; sell everything at z >= -0.25; a stop (an example cut at z -4.5) and a time stop; 71.4% winners). Sections 2
and 13 faded stretches with other measures (VWAP, the noise band); this z-score with the half-life filter is new.

Rules fixed before running (1-minute bars; the user's cap of 3 contracts, so 3 slices):
- mu / sigma: the mean / standard deviation of the last 240 closes; z = (close - mu) / sigma at each close.
- The half-life: z's AR(1) slope b over the last 240 bars (z_t on z_t-1), theta = -ln b, t1/2 = ln 2 / theta minutes
  (b outside (0, 1): no trade). Filter on: t1/2 <= 60; off: any.
- Long: a close with z <= -2 buys 1 contract at the next open + a tick; more at closes with z <= -2.5 and <= -3 (each
  slice once). Out, all slices, at the next open - a tick after a close with z >= -0.25, or z <= -4.5 (the stop), or
  120 minutes after the first slice (the time stop), or 16:50 New York. Short (when on) the mirror.
- No entries 16:30-18:00 New York (Take Profit Trader's day); "rth": entries 09:30-15:30 only.
- $0.62 a side per contract. MNQ $2 (tick 0.25), MES $5, MGC $10 (0.1); prices at today's level.
Grid 8: hours all / rth x long / both x filter on / off. Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and
the live MNQ months (gold 2009-17 / 2018 - Mar 2025 shown). A pass goes to the account test.

    ZOO_DATA=<data dir> python zoo/rubber_band.py   (from research/)
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import stoch_scalp as SS  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage238_rubber_band.csv")
NS_MIN = 60_000_000_000
LEVELS = (2.0, 2.5, 3.0)


def features(df, n=240):
    c = df["close"]
    mu = c.rolling(n).mean()
    sd = c.rolling(n).std()
    z = ((c - mu) / sd).to_numpy()
    zs = pd.Series(z)
    x, y = zs.shift(1), zs
    mx, my = x.rolling(n).mean(), y.rolling(n).mean()
    b = ((x * y).rolling(n).mean() - mx * my) / ((x * x).rolling(n).mean() - mx * mx)
    b = b.to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        half = np.where((b > 0) & (b < 1), np.log(2) / -np.log(b), np.inf)
    return z, half


def run(df, tick, pv, hours, sides, filt):
    ix = df.index
    t = ix.as_unit("ns").asi8
    o = df["open"].to_numpy()
    z, half = features(df)
    mod = np.asarray(ix.hour * 60 + ix.minute)
    gap = np.r_[np.diff(t) > 5 * NS_MIN, False]  # the next bar is more than 5 minutes away: no fill there
    flat_at = (mod >= 1010) & (mod < 1080)
    can = ~((mod >= 990) & (mod < 1080)) & ~gap
    if hours == "rth":
        can &= (mod >= 570) & (mod <= 930)
    ok = can & ((half <= 60) if filt else np.isfinite(z))
    res = []
    i, n = 0, len(t)
    sig = {1: np.flatnonzero(ok & (z <= -LEVELS[0])), -1: np.flatnonzero(ok & (z >= LEVELS[0])) if sides == "both" else np.array([], int)}
    while True:
        nxt = [(s[np.searchsorted(s, i)], side) for side, s in sig.items() if np.searchsorted(s, i) < len(s)]
        if not nxt:
            break
        k, side = min(nxt)
        if k + 1 >= n:
            break
        fills = [o[k + 1] + side * tick]
        done = {0}
        t0 = t[k + 1]
        j = k + 1
        x = None
        while j < n - 1:
            zj = side * z[j]
            out = (zj >= -0.25) or (zj <= -4.5) or (t[j] - t0 >= 120 * NS_MIN) or flat_at[j] or gap[j]
            if out:
                x = o[j + 1] - side * tick if not gap[j] else df["close"].iat[j] - side * tick
                break
            for q, lv in enumerate(LEVELS):
                if q not in done and zj <= -lv and can[j]:
                    fills.append(o[j + 1] + side * tick)
                    done.add(q)
            j += 1
        if x is None:
            break
        pnl = sum((x - e) * side for e in fills) * pv - 2 * 0.62 * len(fills)
        res.append((ix[k], pnl, len(fills)))
        i = j + 1
    return pd.DataFrame(res, columns=["t", "usd", "slices"])


GRID = [dict(hours=h, sides=s, filt=f) for h, s, f in itertools.product(("all", "rth"), ("long", "both"), (True, False))]


def main():
    data = SS.load()
    rows = []
    for p in GRID:
        row = dict(p)
        for name, (df, _mkt, tick, pv) in data.items():
            r = run(df, tick, pv, **p)
            for kk, v in SS.stats(r).items():
                row[f"{name}_{kk}"] = v
            row[f"{name}_slices"] = round(float(r.slices.mean()), 2) if len(r) else 0.0
        rows.append(row)
        print(p, " ".join(f"{nm} {row[nm + '_pf']} ({row[nm + '_trades']}, {row[nm + '_win']})" for nm in data), flush=True)
    out = pd.DataFrame(rows)
    out["passes"] = (out[["nq_2015_19_pf", "nq_2020_25_pf", "es_2020_24_pf", "live_mnq_pf"]] > 1).all(axis=1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 320)
    cols = ["hours", "sides", "filt"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
