# ruff: noqa: E501
"""Docs 244: the tight-stop flush reversal (2026-12-11, a TikTok clip, @blake_coree: "Bro caught the WHOLE
reversal": an NQ long at the low of a sharp 1-minute flush, the stop 2.75 points under it, the target 17-30 points,
a reward-to-risk of 6-10; one trade, in hindsight). Docs 225 tested a reversal after the opening drive with 2R and
level targets; new here: any time of the day, the stop right under the flush low and a far target (3 / 6 / 10 R).

Rules (long; short the mirror), fixed before running, 1-minute bars:
- med = the median bar range (high - low) of the 60 bars before.
- Flush: bar k's low is the lowest of the last 15 bars and the highest high of those 15 bars is at least F x med above
  it. It arms on bar k; a lower low within the wait re-arms on the new bar (if it is still a flush).
- Trigger: within 5 bars of the low, a bar closes above the previous bar's high with the low unbroken; in at the next
  bar's open + a tick. Entries 09:35-15:30 New York.
- Stop: a tick under the flush low; the risk must be at most 4 x med (a tight stop), else no trade. An open already
  through the stop is out at that open less a tick.
- Exit: the target R x risk away (a resting limit, filled at the price), the stop (less a tick), 60 minutes or 15:55
  (at the next open less a tick). Stop first when a bar touches both. One position at a time.
- Costs: $0.62 a side a contract, plus the ticks above.
Grid 12: F 8 / 12 x R 3 / 6 / 10 x long only / both sides.
Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.

    ZOO_DATA=<data dir> python zoo/flush_reversal.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage240_flush_reversal.csv")
LOOK, WAIT, MED_N, RISK_MAX, HOLD = 15, 5, 60, 4.0, 60
SETS = ("nq_2015_19", "nq_2020_25", "es_2020_24", "live_mnq")


def run(df, tick, pv, F, R, sides):
    ix = df.index
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    mod = np.asarray(ix.hour * 60 + ix.minute)
    day = np.asarray(ix.as_unit("ns").asi8 // 86_400_000_000_000)
    med = pd.Series(h - lo).rolling(MED_N).median().shift(1).to_numpy()
    lowest = pd.Series(lo).rolling(LOOK).min().to_numpy()
    highest = pd.Series(h).rolling(LOOK).max().to_numpy()
    flush_l = (lo <= lowest) & (highest - lo >= F * med)
    flush_s = (h >= highest) & (h - lowest >= F * med)
    can = (mod >= 575) & (mod <= 930)
    n = len(o)
    res = []
    i = MED_N + LOOK
    while i < n - 2:
        fl, fs = flush_l[i] and can[i], flush_s[i] and can[i] and sides == "both"
        if not (fl or fs):
            i += 1
            continue
        side = 1 if fl else -1
        ext, k, j = (lo[i] if side == 1 else h[i]), i, i + 1
        entry_bar = None
        while j < n - 1 and j - k <= WAIT and day[j] == day[k]:
            if (side == 1 and lo[j] < ext) or (side == -1 and h[j] > ext):
                if (flush_l[j] if side == 1 else flush_s[j]):
                    ext, k = (lo[j] if side == 1 else h[j]), j
                    j += 1
                    continue
                break
            if (side == 1 and c[j] > h[j - 1]) or (side == -1 and c[j] < lo[j - 1]):
                entry_bar = j + 1
                break
            j += 1
        if entry_bar is None or entry_bar >= n or not can[j] or day[entry_bar] != day[k]:
            i = max(j, i + 1)
            continue
        e = o[entry_bar] + side * tick
        stop = ext - side * tick
        risk = (e - stop) * side
        if risk > RISK_MAX * med[k] or risk <= 0:
            if risk <= 0:  # opened through the stop
                x = o[entry_bar] - side * tick
                res.append((ix[entry_bar], (x - e) * side * pv - 2 * 0.62))
            i = entry_bar
            continue
        tgt = e + side * R * risk
        x, b = None, entry_bar
        while b < n - 1:
            if (side == 1 and lo[b] <= stop) or (side == -1 and h[b] >= stop):
                x = (min(o[b], stop) if side == 1 else max(o[b], stop)) - side * tick
                break
            if (side == 1 and h[b] >= tgt) or (side == -1 and lo[b] <= tgt):
                x = tgt
                break
            if b - entry_bar >= HOLD or mod[b] >= 955 or day[b + 1] != day[entry_bar]:
                x = o[b + 1] - side * tick if day[b + 1] == day[entry_bar] else c[b] - side * tick
                break
            b += 1
        if x is None:
            break
        res.append((ix[entry_bar], (x - e) * side * pv - 2 * 0.62))
        i = b + 1
    return pd.DataFrame(res, columns=["t", "usd"])


GRID = [dict(F=f, R=r, sides=s) for f, r, s in itertools.product((8, 12), (3, 6, 10), ("long", "both"))]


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
    cols = ["F", "R", "sides"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
