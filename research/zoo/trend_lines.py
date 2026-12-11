# ruff: noqa: E501
"""Docs 245: trend-line breaks (2026-12-11, a TikTok "trading strategy tier list", @lifeofpoboy: S ICT, A order flow,
B break and retest, C supply / demand and support / resistance, F trend lines, Elliott waves, harmonics and pattern
trading, "worst of all time" the opening-range breakout). Every style on it was tested here except trend lines,
Elliott waves, harmonics and chart patterns; trend lines are the one that can be drawn without judgment, so this
tests them (Elliott counts and patterns need a human eye; harmonics are a pattern family too).

Rules (long; short the mirror), fixed before running, 5-minute regular-hours bars built from the 1-minute sets,
lines from today's bars only:
- Swing high: a high above the k bars on each side (known k bars later).
- Down trend line: through the last two known swing highs, the later one lower; no close above the line between the
  first swing and now.
- Break: a 5-minute close above the line; in at the next open + a tick, entries 09:45-15:00, one position at a time.
- Stop: a tick under the lowest low since the later swing high; risk at most 1% of price, else no trade.
- Exit: "2R" / "3R" (a resting limit) or "close" (no target); the stop; 15:55 at the open less a tick.
- Costs: $0.62 a side a contract, plus the ticks above.
Grid 12: k 3 / 5 x exit 2R / 3R / close x long only / both sides.
Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.

    ZOO_DATA=<data dir> python zoo/trend_lines.py   (from research/)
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

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage241_trend_lines.csv")
SETS = ("nq_2015_19", "nq_2020_25", "es_2020_24", "live_mnq")


def five(df):
    m = df.index.hour * 60 + df.index.minute
    d = df[(m >= 570) & (m < 960)]
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    return d.resample("5min", label="left", closed="left").agg(agg).dropna()


def swings(h, lo, k):
    n = len(h)
    sh, sl = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(k, n - k):
        w_h, w_l = h[i - k:i + k + 1], lo[i - k:i + k + 1]
        sh[i] = h[i] == w_h.max() and (w_h == h[i]).sum() == 1
        sl[i] = lo[i] == w_l.min() and (w_l == lo[i]).sum() == 1
    return sh, sl


def day_trades(o, h, lo, c, mod, tick, pv, k, exit_, sides):
    sh, sl = swings(h, lo, k)
    n = len(o)
    res = []
    j = 0
    while j < n - 1:
        if mod[j] < 585 or mod[j] > 900:
            j += 1
            continue
        hit = None
        for side, piv, px in ((1, sh, h), (-1, sl, lo)):
            if side == -1 and sides == "long":
                continue
            known = np.flatnonzero(piv[: max(j - k + 1, 0)])  # swing at i is known at bar i + k
            if len(known) < 2:
                continue
            a, b = known[-2], known[-1]
            if not ((side == 1 and px[b] < px[a]) or (side == -1 and px[b] > px[a])):
                continue
            slope = (px[b] - px[a]) / (b - a)
            line = px[a] + slope * (np.arange(a, j + 1) - a)
            closes = c[a:j + 1]
            beyond = (closes > line) if side == 1 else (closes < line)
            if beyond[-1] and not beyond[:-1].any():
                hit = (side, b)
                break
        if hit is None:
            j += 1
            continue
        side, b = hit
        e = o[j + 1] + side * tick
        stop = (lo[b:j + 1].min() - tick) if side == 1 else (h[b:j + 1].max() + tick)
        risk = (e - stop) * side
        if risk <= 0 or risk > 0.01 * e:
            j += 1
            continue
        tgt = e + side * {"2R": 2, "3R": 3, "close": 1e9}[exit_] * risk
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
        res.append(((x - e) * side * pv - 2 * 0.62))
        j = q + 1
    return res


def run(df, tick, pv, k, exit_, sides):
    b = five(df)
    out = []
    for d, g in b.groupby(b.index.date):
        mod = np.asarray(g.index.hour * 60 + g.index.minute)
        r = day_trades(*(g[x].to_numpy() for x in ("open", "high", "low", "close")), mod, tick, pv, k, exit_, sides)
        out += [(pd.Timestamp(d), u) for u in r]
    return pd.DataFrame(out, columns=["t", "usd"])


GRID = [dict(k=a, exit_=b, sides=s) for a, b, s in itertools.product((3, 5), ("2R", "3R", "close"), ("long", "both"))]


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
    cols = ["k", "exit_", "sides"] + [f"{nm}_{x}" for nm in data for x in ("pf", "trades", "win")]
    txt = out[cols].to_string(index=False) + f"\npass (NQ x2, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


def days_df(days):
    """The bench's 5-minute regular-hours days as one frame (the band's own bars)."""
    rows = []
    for x in days:
        ix = pd.Timestamp(x["d"]).tz_localize(SS.H.NY) + pd.to_timedelta(np.asarray(x["mm"]), unit="min")
        rows.append(pd.DataFrame({"open": x["o"], "high": x["h"], "low": x["l"], "close": x["c"]}, index=ix))
    return pd.concat(rows)


def account_check():
    """Docs 245, fixed before running (1 of 12 passed: k 3, no target, both sides): beside band + gap + gold carry on
    12-month starts (bad_runs.runs as docs 180, the news rule, $600 day stop), the trend-line trades on the band's own
    5-minute bars as an extra leg sized like the band (the profit steps; overlapping band positions simply add up),
    2011-14 with no gold. Added only if no set loses more starts and the median rises on dev, unseen and 2011-14."""
    import pickle

    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import iq_orb_checks as Q
    import iqcapital as IQ
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(SS.H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        tl = run(days_df(days), 0.25, 2.0, 3, "close", "both")
        tl["d"] = tl.t.dt.date
        tl = tl[~tl.d.isin(C.FOMC)][["d", "usd"]]
        g = None if n == "2011-14" else gold
        for lab, ex in (("shipped", g), ("+ trend lines", tl if g is None else pd.concat([g, tl]))):
            r = BR.runs(t, days, B.STEPS, 600.0, dq, extra=ex, strong=st, guard=1500.0, strong_below=1000.0)
            print(f"{n:9s} {lab:14s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                  f"worst ${r.profit.min():,.0f}  (trend lines alone: {len(tl)} trades, PF {SS.stats(tl.assign(t=pd.to_datetime(tl.d)))['pf']}, ${tl.usd.sum():,.0f} at 1 MNQ)", flush=True)


if __name__ == "__main__" and "account" in sys.argv:
    account_check()
elif __name__ == "__main__":
    main()
