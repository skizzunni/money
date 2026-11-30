"""Docs 192: the "news straddle" from a short trading video, tested on NQ futures 2015-2025.

The idea as shown: one minute before a scheduled release, put a buy-stop N points above and a sell-stop N points
below the price, 3 contracts, target +$3,000 on NQ (50 points), the other side's order as the stop (so a whipsaw that
fills both sides loses 2N points on the first side and leaves the second side open).

Rules, fixed before running:
- Releases with dates in the repo: jobs report 08:30 (research/nfp_dates.csv), ISM 10:00 (research/ism_dates.csv),
  FOMC statement 14:00 (research/fomc_dates.csv). CPI has no date source here (see research/news_days.py).
- Reference price P: the close of the minute bar before the release (08:29, 09:59, 13:59 New York).
- Legs: buy-stop P+N, sell-stop P-N. A filled leg exits at +T (target) or at the opposite stop (2N against it);
  reaching that stop fills the other leg there, which then runs with its own +T target and its stop back at the first
  leg's entry. Anything still open after 60 minutes is closed at that bar's close.
- Distances: N=30, T=50 points (the video), and N=0.10%, T=0.17% of P (the same shape at today's ~30,000 price level,
  since 30 points was 0.7% of NQ in 2015).
- Fills from 1-minute OHLC: a stop fills at the worse of its price and the bar's open; plus S points of slippage per
  stop fill (S = 0, 2, 5). When a bar's range covers both a leg's target and its stop, the stop is taken first
  (worst case); a best-case line takes the target first, so the truth is between the two.
- Report per release type and per period (2015-19, 2020-25): events, mean points per event, profit factor, % of events
  with both sides filled, worst event. Points are per contract (NQ $20, MNQ $2 a point).
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

R = Path(__file__).resolve().parent
DATA = sys.argv[1] if len(sys.argv) > 1 else "nq1m/*.parquet"


def load() -> pd.DataFrame:
    parts = [pd.read_parquet(f) for f in sorted(glob.glob(DATA))]
    d = pd.concat(parts, ignore_index=True)
    d["ts"] = pd.to_datetime(d.timestamp).dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    return d.set_index("ts").sort_index()[["open", "high", "low", "close"]]


def events() -> list[tuple[str, pd.Timestamp]]:
    out = []
    for name, f, hm in (("jobs", "nfp_dates.csv", "08:30"), ("ISM", "ism_dates.csv", "10:00"),
                        ("FOMC", "fomc_dates.csv", "14:00")):
        for d in pd.read_csv(R / f).date:
            t = pd.Timestamp(f"{d} {hm}").tz_localize("America/New_York")
            if pd.Timestamp("2015-01-01", tz="America/New_York") <= t < pd.Timestamp("2026-01-01",
                                                                                      tz="America/New_York"):
                out.append((name, t))
    return out


def leg(bars: np.ndarray, i0: int, side: int, entry: float, tgt: float, stop: float, best: bool, slip: float):
    """Run one filled leg from bar i0 (its fill bar). Returns (exit index, P/L points, stopped?)."""
    for i in range(i0, len(bars)):
        o, h, lo, c = bars[i]
        hit_t = h >= entry + side * tgt if side > 0 else lo <= entry - tgt
        hit_s = lo <= stop if side > 0 else h >= stop
        if hit_t and hit_s:
            if best:
                return i, tgt, False
            fill = min(stop, o) if side > 0 else max(stop, o)
            return i, side * (fill - entry) - slip, True
        if hit_s:
            fill = min(stop, o) if side > 0 else max(stop, o)
            return i, side * (fill - entry) - slip, True
        if hit_t:
            return i, tgt, False
    return len(bars) - 1, side * (bars[-1][3] - entry), False


def straddle(win: np.ndarray, p: float, n: float, t: float, slip: float, best: bool) -> tuple[float, bool]:
    up, dn = p + n, p - n
    for i, (o, h, lo, _c) in enumerate(win):
        if h >= up or lo <= dn:
            if h >= up and lo <= dn:  # both stops inside one bar: worst case takes the whipsaw
                side = 1 if (best or abs(o - up) <= abs(o - dn)) else -1
            else:
                side = 1 if h >= up else -1
            e = (max(up, o) if side > 0 else min(dn, o))
            first_stop = dn if side > 0 else up
            j, pl, stopped = leg(win, i, side, e, t, first_stop, best, slip)
            pl -= slip  # entry slippage
            if not stopped:
                return pl, False
            e2 = first_stop  # the other side fills at its own stop price
            k, pl2, _ = leg(win, j, -side, e2, t, e, best, slip)
            return pl + pl2 - slip, True
    return 0.0, False


def pf(x: np.ndarray) -> float:
    g, l_ = x[x > 0].sum(), -x[x < 0].sum()
    return float("inf") if l_ == 0 else g / l_


def main() -> None:
    bars = load()
    ev = events()
    rows = []
    for name, t in ev:
        pre = bars.loc[t - pd.Timedelta(minutes=1): t - pd.Timedelta(seconds=1)]
        win = bars.loc[t: t + pd.Timedelta(minutes=59)]
        if pre.empty or len(win) < 30:
            continue
        p = float(pre.close.iloc[-1])
        w = win.to_numpy()
        for shape, n, tg in (("30/50 pts", 30.0, 50.0), ("0.10%/0.17%", p * 0.001, p * 0.0017)):
            for slip in (0.0, 2.0, 5.0):
                for best in (False, True):
                    pl, both = straddle(w, p, n, tg, slip, best)
                    rows.append(dict(name=name, date=t.date(), year=t.year, shape=shape, slip=slip,
                                     case="best" if best else "worst", pts=pl, both=both))
    df = pd.DataFrame(rows)
    df["period"] = np.where(df.year <= 2019, "2015-19", "2020-25")
    print(f"events with data: {df[['name', 'date']].drop_duplicates().shape[0]} "
          f"({df[['name', 'date']].drop_duplicates().name.value_counts().to_dict()})")
    for (shape, slip, case), g in df.groupby(["shape", "slip", "case"]):
        print(f"\n== {shape}, slippage {slip:g} pt/fill, {case} case ==")
        for key, h in [("ALL", g)] + list(g.groupby("name")) + list(g.groupby("period")):
            x = h.pts.to_numpy()
            print(f"  {key:8s} n={len(x):3d} mean {x.mean():+7.2f} pts  PF {pf(x):5.2f}  "
                  f"both sides {100 * h.both.mean():4.0f}%  worst {x.min():+7.1f}  total {x.sum():+8.1f}")
    out = R.parent / "verification" / "zoo" / "stage184_news_straddle.csv"
    df.to_csv(out, index=False)
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
