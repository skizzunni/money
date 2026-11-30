# ruff: noqa: E501
"""Docs 200: the Sunday-evening open (2026-11-30, the user: "need more ideas and more innovations"). Never tested here.
CME index futures reopen Sunday 18:00 New York after the weekend; the open often jumps from Friday's close. Within the
same CME trading day (Sunday 18:00 to Monday 17:00), so no position held across a session close.

Rules, fixed before running (24 variants; 1-minute bars; one trade a weekend):
- The weekend gap: the first bar after a break of 40+ hours against the last close before it (Friday's), as a share
  of price; traded only if at least g (0.1% / 0.2% / 0.4%).
- In at the open of the second minute (18:01), "fade" (toward Friday's close, target Friday's close) or "go" (the
  gap's way, target the same distance beyond the entry); stop 1x / 2x the gap beyond the entry, never over 100 points;
  out at 20:00 Sunday or 09:25 Monday if neither is hit. The stop first when a bar reaches both; 1 tick of slippage on
  the entry and the stop / time exit; $0.62 a side.
- Sets: NQ 2015-19 (dev), NQ 2020-25/06 (unseen), ES 2020-11 to 2024-07 (adjusted prices, $5 a point), live MNQ.
  Passes only with PF > 1 on all four and 40+ dev trades.

    ZOO_DATA=<data dir> python research/zoo/sunday_open.py
"""
from __future__ import annotations

import itertools
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage192_sunday_open.csv")
TICK, FEE = 0.25, 0.62


def frames() -> dict:
    import mnq_bars as M
    nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))[["open", "high", "low", "close"]]
    nq = nq[nq.index < pd.Timestamp("2025-07-01", tz=H.NY)]
    es = pd.read_parquet(os.path.join(H.DATA, "es", "es_continuous_1m.parquet"))
    es = es[["adj_open", "adj_high", "adj_low", "adj_close"]].set_axis(["open", "high", "low", "close"], axis=1)
    es.index = es.index.tz_convert(H.NY)
    sep = M.load(os.path.join(H.DATA, "MNQ_09-26.Last.txt"))
    dec = M.load(os.path.join(H.DATA, "MNQ_12-26_nt_to_1117.Last.txt"))
    mnq, _ = M.traded_series(sep, dec)
    mnq = mnq[["open", "high", "low", "close"]]
    mnq.index = mnq.index.tz_convert(H.NY)
    return {"dev": (nq[nq.index.year <= 2019], 2.0), "unseen_nq": (nq[nq.index.year >= 2020], 2.0),
            "unseen_es": (es, 5.0), "live": (mnq, 2.0)}


def weekends(df: pd.DataFrame) -> list:
    """(index of the first bar after a 40+ hour break, Friday's last close) for each weekend."""
    t = df.index
    gaps = np.where(np.diff(t.values).astype("timedelta64[s]").astype(np.int64) > 40 * 3600)[0]
    return [(g + 1, float(df.close.iloc[g])) for g in gaps if t[g + 1].dayofweek == 6]


def trade(df, i0, fri, mode, g, stop_x, exit_m):
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = df.index
    gap = o[i0] - fri
    if abs(gap) < g * fri or i0 + 2 >= len(o):
        return None
    side = -np.sign(gap) if mode == "fade" else np.sign(gap)
    e = o[i0 + 1] + side * TICK
    dist = abs(gap)
    tgt = fri if mode == "fade" else e + side * dist
    if side * (tgt - e) <= 0:
        return None
    stop = e - side * min(stop_x * dist, 100.0)
    end = t[i0].normalize() + pd.Timedelta(hours=20) if exit_m == "20:00" else t[i0].normalize() + pd.Timedelta(days=1, hours=9, minutes=25)
    for k in range(i0 + 1, len(o)):
        if t[k] >= end:
            return side * (o[k] - e) - TICK
        if (side > 0 and lo[k] <= stop) or (side < 0 and h[k] >= stop):
            fill = min(o[k], stop) if side > 0 else max(o[k], stop)
            return side * (fill - e) - TICK
        if k > i0 + 1 and ((side > 0 and h[k] >= tgt) or (side < 0 and lo[k] <= tgt)):
            return side * (tgt - e)
    return None


def main() -> None:
    fr = frames()
    wk = {n: weekends(df) for n, (df, _) in fr.items()}
    for n, w in wk.items():
        print(f"{n}: {len(w)} weekends")
    rows = []
    for mode, g, sx, ex in itertools.product(("fade", "go"), (0.001, 0.002, 0.004), (1.0, 2.0), ("20:00", "09:25")):
        row = dict(mode=mode, g=g, stop_x=sx, exit=ex)
        for n, (df, pv) in fr.items():
            pts = [x for i0, fri in wk[n] if (x := trade(df, i0, fri, mode, g, sx, ex)) is not None]
            usd = np.array(pts) * pv - 2 * FEE
            gp, gl = usd[usd > 0].sum(), -usd[usd < 0].sum()
            row[f"{n}_pf"] = round(gp / gl, 2) if gl else np.nan
            row[f"{n}_trades"] = len(usd)
            row[f"{n}_net"] = round(float(usd.sum()))
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    names = ("dev", "unseen_nq", "unseen_es", "live")
    df["passes"] = (df[[f"{s}_pf" for s in names]] > 1).all(axis=1) & (df.dev_trades >= 40)
    pd.set_option("display.width", 250)
    print(df.sort_values("dev_pf", ascending=False).to_string(index=False))
    for s in names:
        print(f"{s}: PF > 1 in {(df[f'{s}_pf'] > 1).sum()} of {len(df)}")
    print(f"pass all four (40+ dev trades): {int(df.passes.sum())} of {len(df)}")


if __name__ == "__main__":
    main()
