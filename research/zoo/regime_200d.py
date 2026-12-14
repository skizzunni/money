# ruff: noqa: E501
"""Docs 250: the band + gap trade's longs and shorts in a bull and a bear market (2026-12-14, the user: "keep
testing"). Section 155 split longs and shorts and 149 calm and wild markets; the market's direction was never used.
Regime: the prior day's regular-session close above or below the average of the 200 (and, as a second look, 50)
closes before it - the most common trend filter there is. The real (unscaled) closes, unadjusted for the
quarterly rolls (a jump of under 1% each, small against a 200-day trend).

Fixed before running: a side x regime cell (longs in a bear market, shorts in a bull market, ...) is a skip candidate
only if its trades lose (PF < 1) on both NQ 2015-19 and NQ 2020 - Jun 2025 with the 200-day average, a size-up
candidate only if its PF is at least 1.5x the rest of the trades' on both; a candidate then needs the account test.
FOMC days left out. Per contract (1 MNQ), after costs; days from the public NQ history (tools/rebuild_data.py).

    ZOO_DATA=<data dir> python zoo/regime_200d.py   (from research/)
"""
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
import strats as S  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage246_regime_200d.txt")


def main():
    sets = CD.sets()
    alld = sets["dev"][0] + sets["unseen_nq"][0]
    close = pd.Series({d["d"]: d["c"][-1] / d["s"] for d in alld})  # the real price: each month is scaled to one level
    reg = {}
    for n in (200, 50):
        ma = close.rolling(n).mean().shift(1)
        reg[n] = np.sign(close.shift(1) - ma)  # +1 bull, -1 bear, NaN early
    lines, res = [], {}
    for k, (days, sym) in sets.items():
        days = [x for x in days if x["d"] not in CD.FOMC]
        t = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        lines.append(f"{k}: {len(t)} trades, PF {CD.pf(t.usd):.2f}, ${t.usd.sum():,.0f} at 1 MNQ")
        for n in (200, 50):
            t["reg"] = t.d.map(reg[n])
            t2 = t.dropna(subset=["reg"])
            bull_days = int((reg[n].reindex([x["d"] for x in days]) > 0).sum())
            lines.append(f"  {n}-day average: bull days {bull_days} of {len(days)}")
            for side, sn in ((1, "longs"), (-1, "shorts")):
                for r, rn in ((1, "bull"), (-1, "bear")):
                    m = (t2.side == side) & (t2.reg == r)
                    on, off = t2[m], t2[~m]
                    res[(k, n, side, r)] = (CD.pf(on.usd), CD.pf(off.usd))
                    lines.append(f"    {sn:6s} in a {rn}: trades {len(on):4d}  PF {CD.pf(on.usd):5.2f} (the rest {CD.pf(off.usd):4.2f})"
                                 f"  ${on.usd.sum():8,.0f}  win {float((on.usd > 0).mean()) if len(on) else 0:.2f}")
    lines.append("")
    for side, sn in ((1, "longs"), (-1, "shorts")):
        for r, rn in ((1, "bull"), (-1, "bear")):
            a, b = res[("dev", 200, side, r)], res[("unseen_nq", 200, side, r)]
            skip = a[0] < 1 and b[0] < 1
            up = a[0] >= 1.5 * a[1] and b[0] >= 1.5 * b[1]
            lines.append(f"{sn} in a {rn} (200-day): {'SKIP candidate' if skip else 'SIZE-UP candidate' if up else 'nothing'}")
    txt = "\n".join(lines)
    print(txt)
    with open(OUT, "w") as fh:
        fh.write(txt + "\n")


if __name__ == "__main__":
    main()
