# ruff: noqa: E501
"""Docs 251: an afternoon breakout of the lunch range on the days the bot has not traded (2026-12-17, the user: "keep
going"). The band and gap trade sit out most days; sections 13, 197 and 208 tried fillers for them (fading inside
the noise area, late-day momentum, a two-candle trigger) and failed. New here: the quiet lunch hours as a range, its
break in the afternoon (the afternoon's volume returns from about 13:30).

Rules, fixed before running (5-minute regular-hours bars):
- Only days with no band or gap trade entered before 13:30 (known at 13:30); "all" = every day, the control.
- Range: the high / low of the bars from `start` to 13:25 (12:00 or 11:30).
- From 13:30 to 15:00 a buy stop a tick above it and a sell stop a tick below it; the first fill trades (one a day);
  a bar through both sides counts as the worse one (filled and stopped).
- Stop: the range's other side, at most 1x the range's height away (the risk then the range); target 1R / 2R (a resting
  limit) or none; out at 15:55 at the open less a tick.
- Costs: $0.62 a side a contract plus the ticks.
Grid 6: start 12:00 / 11:30 x target 1R / 2R / none, each on the no-trade days and as the all-days control.
Pass: PF > 1 on NQ 2015-19 and NQ 2020 - Jun 2025 on the no-trade days; then (added once the first run passed, the
same rule) ES 2020-24 (Hugging Face Khanhpham1992/es-futures-1m, the file the earlier ES sets came from) and the live
MNQ months the repository keeps (tests/data, Jun 29 - Oct 16 2026) before the account test.

    ZOO_DATA=<data dir> python zoo/midday_break.py   (from research/)
"""
import itertools
import os
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import calendar_days as CD  # noqa: E402
import harness as H  # noqa: E402
import stoch_scalp as SS  # noqa: E402
import strats as S  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage247_midday_break.txt")


def day_trade(d, start, target, tick=0.25, pv=2.0):
    mm, o, h, lo = d["mm"], d["o"], d["h"], d["l"]
    rng = (mm >= start) & (mm < 810)
    if rng.sum() < 6:
        return None
    hi, low = h[rng].max(), lo[rng].min()
    height = hi - low
    if height <= 0:
        return None
    up, dn = hi + tick, low - tick
    for j in np.flatnonzero((mm >= 810) & (mm < 900)):
        a, b = h[j] >= up, lo[j] <= dn
        if not (a or b):
            continue
        if a and b:  # both sides in one bar: the worse case, filled and stopped
            return -height * pv - 2 * tick * pv - 2 * 0.62
        side = 1 if a else -1
        e = max(o[j], up) + tick if side == 1 else min(o[j], dn) - tick
        stop = low if side == 1 else hi
        if abs(e - stop) > height:
            stop = e - side * height
        risk = abs(e - stop)
        tgt = e + side * {"1R": 1, "2R": 2, "none": 1e9}[target] * risk
        q = j
        while q < len(o):
            if (side == 1 and lo[q] <= stop) or (side == -1 and h[q] >= stop):
                x = stop - side * tick if q == j else (min(o[q], stop) if side == 1 else max(o[q], stop)) - side * tick
                break
            if q > j and ((side == 1 and h[q] >= tgt) or (side == -1 and lo[q] <= tgt)):
                x = tgt
                break
            if mm[q] >= 955 or q == len(o) - 1:
                x = (o[q] if mm[q] >= 955 else d["c"][q]) - side * tick
                break
            q += 1
        return (x - e) * side * pv - 2 * 0.62
    return None


def sets_all():
    sets = dict(CD.sets())
    es_p = os.path.join(H.DATA, "es", "es_continuous_1m.parquet")
    if os.path.exists(es_p):
        es = pd.read_parquet(es_p)[["open", "high", "low", "close", "volume"]]
        sets["unseen_es"] = (H.rth5(es), "MES")
    lv = pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "..", "tests", "data", "mnq_traded_2026-06-29_2026-10-16.csv.gz"),
                     header=None, names=["t", "open", "high", "low", "close"])
    lv.index = pd.to_datetime(lv.t).dt.tz_localize(H.NY)
    lv["volume"] = 0.0
    sets["live"] = (H.rth5(lv[["open", "high", "low", "close", "volume"]]), "MNQ")
    return sets


def main():
    lines = []
    sets = sets_all()
    quiet = {}
    for k, (days, sym) in sets.items():
        days = [x for x in days if x["d"] not in CD.FOMC]
        t = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        mm0 = days[0]["mm"]
        t["entry_mm"] = [int(mm0[b]) if b < len(mm0) else 999 for b in t.bar]
        busy = set(t[t.entry_mm < 810].d)
        quiet[k] = (days, busy, H.SPEC[sym][1])
        lines.append(f"{k}: {len(days)} days, {len(days) - len(busy)} with no trade before 13:30")
    rows = []
    for start, target in itertools.product((720, 690), ("1R", "2R", "none")):
        row = {"start": f"{start // 60}:{start % 60:02d}", "target": target}
        for k, (days, busy, pv) in quiet.items():
            for lab, pick in (("quiet", [x for x in days if x["d"] not in busy]), ("all", days)):
                u = [(pd.Timestamp(x["d"]), r) for x in pick if (r := day_trade(x, start, target, pv=pv)) is not None]
                st = SS.stats(pd.DataFrame(u, columns=["t", "usd"]))
                row[f"{k}_{lab}_pf"], row[f"{k}_{lab}_n"], row[f"{k}_{lab}_net"] = st["pf"], st["trades"], st["net"]
        rows.append(row)
    out = pd.DataFrame(rows)
    out["passes"] = (out.dev_quiet_pf > 1) & (out.unseen_nq_quiet_pf > 1)
    if "unseen_es_quiet_pf" in out:
        out["passes_all4"] = out.passes & (out.unseen_es_quiet_pf > 1) & (out.live_quiet_pf > 1)
    pd.set_option("display.width", 320)
    n4 = int(out.get("passes_all4", out.passes).sum())
    txt = ("\n".join(lines) + "\n" + out.to_string(index=False)
           + f"\npass (no-trade days, NQ x2): {int(out.passes.sum())} of {len(out)}; with ES and live: {n4} of {len(out)}\n")
    print(txt)
    with open(OUT, "w") as fh:
        fh.write(txt)


def account_check():
    """Fixed before running (4 of 6 passed on NQ x2, ES and live; the pick by the usual rule, the highest dev PF: 12:00,
    1R): beside band + gap on 12-month starts (bad_runs.runs: the size steps, $600 day stop, the strong-break contract,
    the cushion guard), the lunch breakout on the days with no trade before 13:30 as an extra leg sized like the band.
    Not available in this container, so left out of both arms alike: the news rule (each day at the steps' size), gold
    and 2011-14. Added only if no set loses more starts and the median rises on dev and unseen (2011-14 would be needed
    as well before shipping)."""
    import bad_runs as BR
    import combine as C
    sets = sets_all()
    for k in ("dev", "unseen_nq"):
        days, sym = sets[k]
        days = [x for x in days if x["d"] not in CD.FOMC]
        t, st = C.tables(days, sym)
        mm0 = days[0]["mm"]
        busy = set(t[[mm0[b] < 810 for b in t.bar]].d)
        ex = pd.DataFrame([(x["d"], r) for x in days if x["d"] not in busy and (r := day_trade(x, 720, "1R")) is not None],
                          columns=["d", "usd"])
        for lab, e in (("shipped", None), ("+ lunch breakout", ex)):
            r = BR.runs(t, days, B.STEPS, 600.0, lambda d, q: q, extra=e, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{k:9s} {lab:17s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}  (the breakout alone: {len(ex)} trades, ${ex.usd.sum():,.0f} at 1 MNQ)", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
elif __name__ == "__main__":
    main()
