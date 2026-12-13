# ruff: noqa: E501
"""Docs 247: "top-ticking" the evening session (2026-12-13, a TikTok clip, @zyrotradezz: "I just want to toptick",
10 NQ sold with a resting limit at 29,238 at the evening high around 20:30 New York, held to about +$20,000, a target
near 29,112; one trade shown in hindsight). Sections 193, 220, 226, 232 and 233 tested Asia / overnight levels and
drift; new here: resting limits at the day session's own high and low during the evening that follows.

Rules, fixed before running (1-minute bars, all hours):
- Levels: the high and low of the regular session just ended (09:30-15:59). A = the average regular-session range of
  the 14 sessions before.
- From 18:00 (the evening open) a sell limit rests at the high and a buy limit at the low, only if the 18:00 open is
  inside the range; the first to fill is the trade (the other is cancelled), one a night. A fill needs a trade a tick
  through the limit (filled at the limit). No new fills from `last_in`.
- Stop: `stop` x A past the level; on the fill bar a touch of the stop counts as stopped (the conservative order).
- Target: "2R" (a resting limit) or "mid" (the session range's midpoint, at least 1R away, else 2R); out at `end` at the
  open less a tick otherwise.
- Costs: $0.62 a side a contract plus the ticks.
Grid 8: stop 0.15 / 0.3 x target 2R / mid x (last_in 23:00, end 23:59) / (last_in 02:00, end 03:00).
Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.

    ZOO_DATA=<data dir> python zoo/evening_fade.py   (from research/)
"""
import itertools
import os
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
warnings.filterwarnings("ignore")
import stoch_scalp as SS  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage243_evening_fade.csv")
SETS = ("nq_2015_19", "nq_2020_25", "es_2020_24", "live_mnq")
WIN = {"late": (23 * 60, 23 * 60 + 59, False), "overnight": (2 * 60, 3 * 60, True)}  # last_in, end (minutes), past midnight


def run(df, tick, pv, stop, target, window):
    ix = df.index
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = ix.as_unit("ns").asi8
    mod = np.asarray(ix.hour * 60 + ix.minute)
    rth = (mod >= 570) & (mod < 960)
    dates = np.asarray(ix.tz_localize(None).normalize())
    r = pd.DataFrame({"d": dates[rth], "h": h[rth], "l": lo[rth]}).groupby("d").agg(h=("h", "max"), l=("l", "min"))
    r["A"] = (r.h - r.l).rolling(14).mean().shift(1)
    last_in, end, nxt = WIN[window]
    res = []
    tz = ix.tz
    for d, row in r.dropna().iterrows():
        t0 = pd.Timestamp(d).tz_localize(tz) + pd.Timedelta(hours=18)
        day_end = pd.Timestamp(d).tz_localize(tz) + pd.Timedelta(days=1 if nxt else 0, minutes=end)
        cut_in = pd.Timestamp(d).tz_localize(tz) + pd.Timedelta(days=1 if nxt else 0, minutes=last_in)
        a, b = np.searchsorted(t, t0.value), np.searchsorted(t, day_end.value)
        if a >= b or t[a] - t0.value > 15 * 60_000_000_000:
            continue
        if not (row.l < o[a] < row.h):
            continue
        A = row.A
        fill = None
        for j in range(a, b):
            if t[j] >= cut_in.value:
                break
            up, dn = h[j] >= row.h + tick, lo[j] <= row.l - tick
            if up or dn:
                side = -1 if up and not dn else 1 if dn and not up else (-1 if o[j] >= (row.h + row.l) / 2 else 1)
                fill = (j, side)
                break
        if fill is None:
            continue
        j, side = fill
        e = row.h if side == -1 else row.l
        stp = e - side * stop * A
        risk = stop * A
        tgt = e + side * 2 * risk
        if target == "mid":
            mid = (row.h + row.l) / 2
            if (mid - e) * side >= risk:
                tgt = mid
        x = None
        for q in range(j, b):
            if (side == -1 and h[q] >= stp) or (side == 1 and lo[q] <= stp):
                x = (stp if q == j else (max(o[q], stp) if side == -1 else min(o[q], stp))) - side * tick
                break
            if q > j and ((side == -1 and lo[q] <= tgt) or (side == 1 and h[q] >= tgt)):
                x = tgt
                break
        if x is None:
            x = (o[b] if b < len(o) else c[b - 1]) - side * tick
        res.append((pd.Timestamp(d), (x - e) * side * pv - 2 * 0.62))
    return pd.DataFrame(res, columns=["t", "usd"])


GRID = [dict(stop=s, target=g, window=w) for s, g, w in itertools.product((0.15, 0.3), ("2R", "mid"), ("late", "overnight"))]


def main():
    data = {k: v for k, v in SS.load().items() if k in SETS}
    rows = []
    for p in GRID:
        row = dict(p)
        for name, (df, _mkt, tick, pv) in data.items():
            for kk, v in SS.stats(run(df, tick, pv, **p)).items():
                row[f"{name}_{kk}"] = v
        rows.append(row)
        print(p, " ".join(f"{nm} {row[nm + '_pf']} ({row[nm + '_trades']}, {row[nm + '_win']})" for nm in data), flush=True)
    out = pd.DataFrame(rows)
    out["passes"] = (out[[f"{s}_pf" for s in SETS]] > 1).all(axis=1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 320)
    cols = ["stop", "target", "window"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
