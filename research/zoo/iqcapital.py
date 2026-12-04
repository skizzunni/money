# ruff: noqa: E501
"""Docs 213: the IQCapital channel's strategies that are specific enough to code (2026-12-04, the user: "ANALYZE ALL THE
VIDEOS", https://www.youtube.com/@IQCapital_io). YouTube refuses this machine the videos and transcripts, so the rules
come from public written summaries of each video (youtubesummary.com, videohighlight.com, a TradingView port; collected
2026-12-04, not checked against the videos). Of 56 videos, these state complete rules for NQ on bars; the rest are
order flow / footprint / gamma (not testable on bars), discretionary, or give no rules in writing.

Rules as stated, fixed before running (Central times converted to New York; deviations forced by the data in [ ]):
- conti_vault (Matteo Conti S1 "Vault Break", A0G14JYYVTk): 30-minute bars, long only; barrier = the price at midnight
  Central (01:00 NY) + 0.3 x the 15-session average daily true range [RTH true range]; a bar closing above the barrier
  and the session VWAP [VWAP from 09:30] with its close 11:00-15:30 NY (10:00-14:30 CT): in at the next bar's open; take
  profit $800 an NQ (40 points), stop $1,500 (75 points); up to 3 trades a session, one at a time; flat 15:30 NY.
- conti_orb (Conti S3, A0G14JYYVTk): bias from where 09:30 NY sits in the overnight range [18:00-09:29 NY; his 00:00 /
  01:00-09:30 NY]: top third long only, bottom third short only, middle none; the opening range = the 09:30-09:45 bar; a
  15-minute bar closing beyond it the bias's way with ADX(14) of the 15-minute bars above 20 [ADX length not stated]:
  in at the next bar's open; stop 0.3 x the 15-session ATR, target 3x that; one trade a day; flat 15:30 NY.
- conti_drift (Conti "Drift VWAP", wm4A6qo0g3I): 5-minute bars, VWAP from 09:30; long when the close is above VWAP,
  VWAP above its value 15 minutes earlier and NQ up 0.1%+ over the last hour, on the first red candle (after a green
  one): in at the next bar's open, stop 80 points, target 40; short the mirror, stop 80, target 50; no entries before
  10:30 or after 15:30, one position at a time, at most 4 trades a day, done after 2 losses in a row; flat 15:55. Also
  "pct": the points scaled from his 2020-24 test (NQ ~16,000) to the day's price.
- conti_pullback (Conti S2, A0G14JYYVTk): 1-minute bars [5-minute here: the sets hold 5-minute bars; the 5 / 20-bar
  windows become 25 / 100 minutes, "pct" not applied], long only: the opening range 09:30-10:00 NY; after a close above
  its high, a bar touching VWAP, then a close back above VWAP with ADX(14) above 20 and not rising: in at the next
  bar's open; target the high of the last 5 bars, stop the low of the last 20; one at a time, flat 15:55 [his 15:55 CT
  is 16:55 NY, after the cash close].
- sharp (Harry Sharp "70%", Rk2G9E7axXw; the PyneSys TradingView port's definitions): longs only when the previous full
  session (18:00-17:00) and the 05:00-09:00 NY candle both closed up, shorts when both down; on 5-minute bars from 09:30:
  after a bullish candle, 2+ bearish candles, the level = the highest open in that run; the breakout candle closes above
  the level, has an upper wick and its range is at most 50% of the pattern's range [the range: the bullish candle and
  the run], closing by 10:30; a later candle with a lower wick of 5+ points places a buy stop a tick over the breakout
  candle's high; stop at its low, target 1R; cancelled at 10:30 or on a close back under the level; one trade a day,
  flat 16:00 [15:55]. Shorts mirror.
- crt (Mike Babayan's candle range, z1Z72VJGt08): 15-minute candles 09:30-12:00 NY; C2 sweeps C1's low (high) and closes
  back inside C1: a buy (sell) stop at C2's high (low) on the 5-minute bars until 12:00; target C1's other end, the stop
  set for 1.5R; never closed early (flat 15:55 if neither); at most 2 a day, one at a time; no Mondays [no 1-minute
  re-break, no bias filter: discretionary].
All: 1 MNQ, the harness's costs (a tick of slippage on market and stop fills, $0.62 a side). Passes only with PF > 1 on
dev 2015-19, unseen 2020 - Jun 2025 and live 2026 and 100+ dev trades; a pass goes to the account test.

    ZOO_DATA=<data dir> python zoo/iqcapital.py   (from research/; builds iq_feats.pkl from nq1m_scaled.pkl once)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
sys.path.insert(0, ".")
warnings.filterwarnings("ignore")
import harness as H  # noqa: E402
import strats as S  # noqa: E402
from two_candle_momentum import bars  # noqa: E402

FEATS = os.path.join(H.DATA, "iq_feats.pkl")


# ---------- features from 1-minute bars: 01:00 NY price, the prior session's and the 05:00-09:00 candle's direction
def feat_map(df):
    t = df.index.tz_convert(H.NY)
    m = np.asarray(t.hour * 60 + t.minute)
    sess = np.asarray((t + pd.Timedelta(hours=6)).date)
    sc = df["scale"].to_numpy(float) if "scale" in df.columns else np.ones(len(df))
    f = pd.DataFrame({"s": sess, "m": m, "o": df.open.to_numpy(float), "c": df.close.to_numpy(float), "sc": sc})
    last_sc = f.groupby("s").sc.last()
    f["f"] = last_sc.reindex(f.s).to_numpy() / f.sc
    g = f.groupby("s")
    full = pd.DataFrame({"o": g.o.first(), "c": g.c.last(), "n": g.size()})
    full = full[full.n >= 600]
    fdir = np.sign(full.c - full.o)
    p01 = f[f.m == 60].groupby("s").apply(lambda x: x.o.iloc[0] * x.f.iloc[0])
    w = f[(f.m >= 300) & (f.m < 540)].groupby("s")
    p4 = np.sign(w.c.last() - w.o.first())
    sessions = list(fdir.index)
    out = {}
    for k, s in enumerate(sessions):
        out[s] = dict(p01=float(p01.get(s, np.nan)), pdir=float(fdir.iloc[k - 1]) if k else np.nan, p4dir=float(p4.get(s, np.nan)))
    return out


def load():
    sets = pickle.load(open(os.path.join(H.DATA, "zoo_days_on.pkl"), "rb"))
    if os.path.exists(FEATS):
        fm = pickle.load(open(FEATS, "rb"))
    else:
        import mnq_bars as M
        nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))
        sep, dec = M.load(os.path.join(H.DATA, "MNQ_09-26.Last.txt")), M.load(os.path.join(H.DATA, "MNQ_12-26_nt_to_1117.Last.txt"))
        mnq, _ = M.traded_series(sep, dec)
        fm = {"nq": feat_map(nq), "mnq": feat_map(mnq)}
        pickle.dump(fm, open(FEATS, "wb"))
    out = {}
    for n in ("dev", "unseen_nq", "live"):
        days, sym = sets[n]
        src = fm["mnq"] if n == "live" else fm["nq"]
        for d in days:
            d.update(src.get(d["d"], dict(p01=np.nan, pdir=np.nan, p4dir=np.nan)))
        add_indicators(days)
        out[n] = (days, sym)
    return out


def adx(h, lo, c, n=14):
    tr = np.maximum(h[1:], c[:-1]) - np.minimum(lo[1:], c[:-1])
    up, dn = h[1:] - h[:-1], lo[:-1] - lo[1:]
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)

    def wilder(x):
        y = np.full(len(x), np.nan)
        if len(x) < n:
            return y
        y[n - 1] = x[:n].sum()
        for k in range(n, len(x)):
            y[k] = y[k - 1] - y[k - 1] / n + x[k]
        return y
    atr, p, q = wilder(tr), wilder(pdm), wilder(ndm)
    pdi, ndi = 100 * p / atr, 100 * q / atr
    dx = 100 * np.abs(pdi - ndi) / np.maximum(pdi + ndi, 1e-9)
    a = np.full(len(dx), np.nan)
    ok = np.where(~np.isnan(dx))[0]
    if len(ok) >= n:
        s0 = ok[0]
        a[s0 + n - 1] = np.nanmean(dx[s0:s0 + n])
        for k in range(s0 + n, len(dx)):
            a[k] = (a[k - 1] * (n - 1) + dx[k]) / n
    return np.concatenate([[np.nan], a])


def add_indicators(days):
    """d['adx15'] per 15-minute candle, d['adx5'] per 5-minute bar (continuous across sessions, each in its own scale)."""
    for key, tf in (("adx15", 15), ("adx5", 5)):
        hs, ls, cs = [], [], []
        for d in days:
            if tf == 5:
                hh, ll, cc = d["h"] / d["s"], d["l"] / d["s"], d["c"] / d["s"]
            else:
                b = bars(d, 15)
                hh = np.array([x[1] for x in b]) / d["s"]
                ll = np.array([x[2] for x in b]) / d["s"]
                cc = np.array([x[3] for x in b]) / d["s"]
            hs.append(hh)
            ls.append(ll)
            cs.append(cc)
        a = adx(np.concatenate(hs), np.concatenate(ls), np.concatenate(cs))
        pos = 0
        for d, hh in zip(days, hs, strict=True):
            d[key] = a[pos:pos + len(hh)]
            pos += len(hh)


def atr15(days, i):
    if i < 16:
        return np.nan
    trs = []
    for j in range(i - 15, i):
        h, lo, pc = H.prev(days, i, "h", i - j), H.prev(days, i, "l", i - j), H.prev(days, i, "c", i - j + 1)
        trs.append(max(h, pc) - min(lo, pc))
    return float(np.mean(trs))


# ---------- the strategies
def conti_vault(days, i, tick, k=0.3, tp=40.0, sl=75.0, **_):
    d = days[i]
    a = atr15(days, i)
    if np.isnan(d["p01"]) or np.isnan(a):
        return []
    barrier = d["p01"] + k * a
    vw = S._vwap(d)
    out, busy = [], -1
    for (_o, _h, _l, c, e, nxt) in bars(d, 30):
        if e < 660 or e >= 930 or nxt <= busy or nxt >= len(d["mm"]):
            continue
        if c > barrier and c > vw[nxt - 1]:
            e0 = d["o"][nxt]
            px, x, xb, why = H.walk(d, nxt, 1, e0 - sl, e0 + tp, 925, tick)
            out.append((1, nxt, px, x, why, xb))
            busy = xb
            if len(out) == 3:
                break
    return out


def conti_orb(days, i, tick, k=0.3, adx_min=20.0, **_):
    d = days[i]
    a = atr15(days, i)
    oh, ol = d["on"]
    if np.isnan(a) or not oh > ol:
        return []
    pos = (d["o"][0] - ol) / (oh - ol)
    bias = 1 if pos >= 2 / 3 else -1 if pos <= 1 / 3 else 0
    b = bars(d, 15)
    if not bias or len(b) < 3:
        return []
    orh, orl = b[0][1], b[0][2]
    for j in range(1, len(b)):
        c, e, nxt = b[j][3], b[j][4], b[j][5]
        if e > 915 or nxt >= len(d["mm"]):
            break
        if bias * (c - (orh if bias > 0 else orl)) > 0 and d["adx15"][j] > adx_min:
            e0 = d["o"][nxt]
            px, x, xb, why = H.walk(d, nxt, bias, e0 - bias * k * a, e0 + bias * 3 * k * a, 925, tick)
            return [(bias, nxt, px, x, why, xb)]
    return []


def conti_drift(days, i, tick, mode="pts", **_):
    d = days[i]
    o, c, mm = d["o"], d["c"], d["mm"]
    f = 1.0 if mode == "pts" else o[0] / 16000.0
    vw = S._vwap(d)
    out, busy, losses = [], -1, 0
    for j in range(12, len(mm) - 1):
        if mm[j] + 5 < 630 or j + 1 <= busy:
            continue
        if mm[j + 1] >= 930 or len(out) >= 4 or losses >= 2:
            break
        up1h = c[j] / c[j - 12] - 1
        side = 0
        if c[j] > vw[j] and vw[j] > vw[j - 3] and up1h >= 0.001 and c[j] < o[j] and c[j - 1] >= o[j - 1]:
            side = 1
        elif c[j] < vw[j] and vw[j] < vw[j - 3] and up1h <= -0.001 and c[j] > o[j] and c[j - 1] <= o[j - 1]:
            side = -1
        if not side:
            continue
        e0 = o[j + 1]
        tp = (40.0 if side > 0 else 50.0) * f
        px, x, xb, why = H.walk(d, j + 1, side, e0 - side * 80.0 * f, e0 + side * tp, 955, tick)
        out.append((side, j + 1, px, x, why, xb))
        busy = xb
        losses = losses + 1 if side * (x - px) < 0 else 0
    return out


def conti_pullback(days, i, tick, adx_min=20.0, **_):
    d = days[i]
    o, h, lo, c, mm = d["o"], d["h"], d["l"], d["c"], d["mm"]
    vw = S._vwap(d)
    ax = d["adx5"]
    if len(mm) < 30:
        return []
    orh = h[:6].max()
    out, busy, stage = [], -1, 0
    for j in range(6, len(mm) - 1):
        if j + 1 <= busy:
            continue
        if mm[j + 1] >= 955:
            break
        if stage == 0 and c[j] > orh:
            stage = 1
        elif stage == 1 and lo[j] <= vw[j]:
            stage = 2
            if c[j] <= vw[j]:
                continue
        if stage == 2 and c[j] > vw[j] and ax[j] > adx_min and not ax[j] > ax[j - 1]:
            e0 = o[j + 1]
            tgt, stp = h[max(0, j - 4):j + 1].max(), lo[max(0, j - 19):j + 1].min()
            if tgt <= e0 or stp >= e0:
                continue
            px, x, xb, why = H.walk(d, j + 1, 1, stp, tgt, 955, tick)
            out.append((1, j + 1, px, x, why, xb))
            busy, stage = xb, 1
    return out


def sharp(days, i, tick, wick=5.0, **_):
    d = days[i]
    if np.isnan(d["pdir"]) or np.isnan(d["p4dir"]) or d["pdir"] != d["p4dir"] or d["pdir"] == 0:
        return []
    side = int(d["pdir"])
    # work on the side-adjusted series: for shorts mirror the prices
    o, h, lo, c, mm = d["o"] * side, d["h"], d["l"], d["c"] * side, d["mm"]
    hi, lw = (h, lo) if side > 0 else (-lo, -h)
    n = len(mm)
    a = 0
    while a < n - 3 and mm[a] + 5 <= 630:
        if not c[a] > o[a]:
            a += 1
            continue
        b = a + 1
        while b < n and c[b] < o[b]:
            b += 1
        if b - (a + 1) < 2:
            a += 1
            continue
        level = o[a + 1:b].max()
        rng = hi[a:b].max() - lw[a:b].min()
        k = b  # the first close above the level
        while k < n and mm[k] + 5 <= 630 and not c[k] > level:
            k += 1
        if k >= n or mm[k] + 5 > 630:
            return []
        if not (hi[k] > c[k] and hi[k] - lw[k] <= 0.5 * rng):
            a = k
            continue
        trig = None
        for m_ in range(k + 1, n):
            if mm[m_] >= 630 or c[m_] < level:
                return []
            if min(o[m_], c[m_]) - lw[m_] >= wick:
                trig = m_
                break
        if trig is None:
            return []
        stop_lvl = hi[k] + tick
        for q in range(trig + 1, n):
            if mm[q] >= 630:
                return []
            if hi[q] >= stop_lvl:
                fill = max(o[q], stop_lvl) + tick
                risk = fill - lw[k]
                ent = fill * side
                px, x, xb, why = H.walk(d, q, side, lw[k] * side, ent + side * risk, 955, tick, entry=ent)
                return [(side, q, px, x, why, xb)]
            if c[q] < level:
                return []
        return []
    return []


def crt(days, i, tick, **_):
    d = days[i]
    if pd.Timestamp(d["d"]).dayofweek == 0:
        return []
    h5, l5, o5, mm = d["h"], d["l"], d["o"], d["mm"]
    b = bars(d, 15)
    out, busy = [], -1
    for j in range(1, len(b)):
        (_o1, h1, l1, _c1, _e1, _n1), (_o2, h2, l2, c2, e2, nxt) = b[j - 1], b[j]
        if e2 > 720 or len(out) >= 2:
            break
        side = 1 if (l2 < l1 and l1 < c2 <= h1) else -1 if (h2 > h1 and l1 <= c2 < h1) else 0
        if not side:
            continue
        lvl, tgt = (h2 + tick, h1) if side > 0 else (l2 - tick, l1)
        for q in range(max(nxt, busy + 1), len(mm)):
            if mm[q] >= 720:
                break
            if (side > 0 and h5[q] >= lvl) or (side < 0 and l5[q] <= lvl):
                fill = (max(o5[q], lvl) if side > 0 else min(o5[q], lvl)) + side * tick
                gain = side * (tgt - fill)
                if gain <= 4 * tick:
                    break
                px, x, xb, why = H.walk(d, q, side, fill - side * gain / 1.5, tgt, 955, tick, entry=fill)
                out.append((side, q, px, x, why, xb))
                busy = xb
                break
    return out


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


RUNS = [("Conti Vault Break", conti_vault, {}), ("Conti overnight-bias ORB", conti_orb, {}),
        ("Conti Drift VWAP (points)", conti_drift, dict(mode="pts")), ("Conti Drift VWAP (pct)", conti_drift, dict(mode="pct")),
        ("Conti VWAP pullback (5-min)", conti_pullback, {}), ("Harry Sharp 70%", sharp, {}), ("Babayan candle range", crt, {})]


def main():
    sets = load()
    for n, (days, _) in sets.items():
        print(f"{n}: {len(days)} days; 01:00 price on {sum(d['p01'] == d['p01'] for d in days)}, both bias candles on "
              f"{sum(d['pdir'] == d['pdir'] and d['p4dir'] == d['p4dir'] for d in days)}")
    rows = []
    for lab, fn, kw in RUNS:
        row = dict(strategy=lab)
        for n, (days, sym) in sets.items():
            t = H.trades_of(fn, days, sym, **kw)
            u = t.usd
            row[n] = f"{len(u)} tr, win {np.mean(u > 0):.0%}, PF {pf(u):.2f}, ${u.sum():,.0f}" if len(u) else "0 tr"
            row[n + "_pf"], row[n + "_n"] = (pf(u) if len(u) else 0.0), len(u)
        row["passes"] = all(row[n + "_pf"] > 1 for n in sets) and row["dev_n"] >= 100
        rows.append(row)
        print(f"{lab:28s} | " + " | ".join(f"{n}: {row[n]}" for n in sets) + f" | passes: {row['passes']}", flush=True)


if __name__ == "__main__":
    main()
