# ruff: noqa: E501
"""Docs 248: a key level breaks, the retest prints an engulfing candle, 1:2 (2026-12-13, a TikTok, @tristrading:
"3 of the biggest traders on Instagram" - TJR: the New York open sweep + FVG (sections 16-17, 236); Mamba FX: the
first breakout of the opening range with a tight stop (sections 2, 10, 202, 229); Alex G: "a key level breaks ... an
engulfing candle ... he targets a 1:2"; the clip's point: one setup every day, not five trades a day). TJR's and
Mamba's models are tested above; Alex G's engulfing retest is new.

Rules (long; short the mirror), fixed before running, 5-minute regular-hours bars built from 1-minute bars:
- Key levels: the prior regular session's high / low ("pd"), the overnight 18:00-09:29 high / low ("on"), or both.
- Break: a 5-minute close above a level (the bar before closed at or below it), from 09:35.
- Retest: within 12 bars of the break, a bar whose low touches the level (at most 0.1 x the 14-session average range
  under it) and closes above it, and is a bullish engulfing: the bar before was down and this bar's body covers that
  bar's body. In at the next open + a tick.
- Stop: a tick under the lower of the two bars' lows; risk at most 0.25 x the average range, else no trade.
- Target 2R (a resting limit); out at 15:55 at the open less a tick. One position at a time, at most 2 trades a day.
- Costs: $0.62 a side a contract plus the ticks.
Grid 6: levels pd / on / both x entries until 12:00 / 15:00.
Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.

    ZOO_DATA=<data dir> python zoo/level_engulf.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage244_level_engulf.csv")
SETS = ("nq_2015_19", "nq_2020_25", "es_2020_24", "live_mnq")


def prep(df):
    """Per regular session: its 5-minute bars, the prior session's high / low, the overnight high / low, the range average."""
    ix = df.index
    mod = np.asarray(ix.hour * 60 + ix.minute)
    trade_day = (ix.tz_localize(None) + pd.to_timedelta(np.where(mod >= 1080, 1, 0), unit="D")).normalize()
    on = df[(mod >= 1080) | (mod < 570)].groupby(trade_day[(mod >= 1080) | (mod < 570)]).agg(onh=("high", "max"), onl=("low", "min"))
    r = df[(mod >= 570) & (mod < 960)]
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    b5 = r.resample("5min", label="left", closed="left").agg(agg).dropna()
    rd = r.groupby(r.index.tz_localize(None).normalize()).agg(h=("high", "max"), l=("low", "min"))
    rd["pdh"], rd["pdl"] = rd.h.shift(1), rd.l.shift(1)
    rd["A"] = (rd.h - rd.l).rolling(14).mean().shift(1)
    rd = rd.join(on)
    return b5, rd


def day_trades(g, lv, tick, pv, last_in):
    o, h, lo, c = (g[k].to_numpy() for k in ("open", "high", "low", "close"))
    mod = np.asarray(g.index.hour * 60 + g.index.minute)
    A = lv["A"]
    res, n, j, done = [], len(o), 1, 0
    armed = {}  # (side, level) -> the break bar
    while j < n - 1 and done < 2:
        for L in lv["levels"]:
            if c[j] > L >= c[j - 1]:
                armed[(1, L)] = j
            if c[j] < L <= c[j - 1]:
                armed[(-1, L)] = j
        hit = None
        if mod[j] >= 575 and mod[j] < last_in:
            for (side, L), k in list(armed.items()):
                if j - k > 12:
                    del armed[(side, L)]
                    continue
                if j == k:
                    continue
                if side == 1:
                    touch = lo[j] <= L and lo[j] >= L - 0.1 * A and c[j] > L
                    eng = c[j - 1] < o[j - 1] and c[j] > o[j] and c[j] >= o[j - 1] and o[j] <= c[j - 1]
                else:
                    touch = h[j] >= L and h[j] <= L + 0.1 * A and c[j] < L
                    eng = c[j - 1] > o[j - 1] and c[j] < o[j] and c[j] <= o[j - 1] and o[j] >= c[j - 1]
                if touch and eng:
                    hit = (side, L)
                    break
        if hit is None:
            j += 1
            continue
        side, L = hit
        del armed[hit]
        e = o[j + 1] + side * tick
        stop = (min(lo[j], lo[j - 1]) - tick) if side == 1 else (max(h[j], h[j - 1]) + tick)
        risk = (e - stop) * side
        if risk <= 0 or risk > 0.25 * A:
            j += 1
            continue
        tgt = e + side * 2 * risk
        x, q = None, j + 1
        while q < n:
            if (side == 1 and lo[q] <= stop) or (side == -1 and h[q] >= stop):
                x = (min(o[q], stop) if side == 1 else max(o[q], stop)) - side * tick
                break
            if (side == 1 and h[q] >= tgt) or (side == -1 and lo[q] <= tgt):
                x = tgt
                break
            if mod[q] >= 955 or q == n - 1:
                x = (o[q] if mod[q] >= 955 else c[q]) - side * tick
                break
            q += 1
        res.append((x - e) * side * pv - 2 * 0.62)
        done += 1
        j = q + 1
    return res


def run(prepped, tick, pv, levels, last_in):
    b5, rd = prepped
    out = []
    for d, g in b5.groupby(b5.index.tz_localize(None).normalize()):
        if d not in rd.index:
            continue
        r = rd.loc[d]
        if not np.isfinite(r.A):
            continue
        ls = {"pd": [r.pdh, r.pdl], "on": [r.onh, r.onl], "both": [r.pdh, r.pdl, r.onh, r.onl]}[levels]
        ls = [x for x in ls if np.isfinite(x)]
        if not ls:
            continue
        out += [(d, u) for u in day_trades(g, {"levels": ls, "A": r.A}, tick, pv, last_in)]
    return pd.DataFrame(out, columns=["t", "usd"])


GRID = [dict(levels=lv, last_in=t) for lv, t in itertools.product(("pd", "on", "both"), (720, 900))]


def main():
    data = {k: v for k, v in SS.load().items() if k in SETS}
    pre = {k: prep(v[0]) for k, v in data.items()}
    rows = []
    for p in GRID:
        row = dict(p)
        for name, (_df, _mkt, tick, pv) in data.items():
            for kk, v in SS.stats(run(pre[name], tick, pv, **p)).items():
                row[f"{name}_{kk}"] = v
        rows.append(row)
        print(p, " ".join(f"{nm} {row[nm + '_pf']} ({row[nm + '_trades']}, {row[nm + '_win']})" for nm in data), flush=True)
    out = pd.DataFrame(rows)
    out["passes"] = (out[[f"{s}_pf" for s in SETS]] > 1).all(axis=1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 320)
    cols = ["levels", "last_in"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
