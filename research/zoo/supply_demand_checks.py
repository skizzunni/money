# ruff: noqa: E501, E731
"""Docs 234's checks on the zone rule (k 3, 2R), run after the grid on the version with the fill bug (their output,
verification/zoo/stage230_supply_demand_bug_checks.txt, is void; run now they use the fixed run()): a placebo (the same rules at random 12-minute
bars, no leg out), the years, the hours, the sides, worse fills (every fill / exit 0.3 / 0.5 / 1.0 point worse), and
Yahoo's GC=F bars of the last 30 / 60 days.

    ZOO_DATA=<data dir> python zoo/supply_demand_checks.py [<dir with gc1m_*.json / gc5m.json>]   (from research/)
"""
import glob
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
import harness as H  # noqa: E402
import stoch_scalp as SS  # noqa: E402
import supply_demand as SD  # noqa: E402

NS = SD.NS_MIN
ORIG = SD.zones


def zones_random(df, k, seed=1):
    b = df[["open", "high", "low", "close"]].resample("12min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    o, h, lo, c = (b[x].to_numpy() for x in ("open", "high", "low", "close"))
    t = b.index.as_unit("ns").asi8
    atr = pd.Series(h - lo).shift(1).rolling(50).mean().to_numpy()
    rng = np.random.default_rng(seed)
    out = []
    for j in np.sort(rng.choice(np.arange(52, len(b) - 1), size=len(b) // 60, replace=False)):
        a = atr[j]
        if not a > 0 or t[j] - t[j - 1] != 12 * NS:
            continue
        zl, zh = lo[j - 1], h[j - 1]
        if zh - zl > 1.5 * a or zh <= zl:
            continue
        side = 1 if c[j] >= o[j] else -1
        if (side > 0 and c[j] <= zh) or (side < 0 and c[j] >= zl):
            continue
        out.append((t[j] + 12 * NS, side, zh if side > 0 else zl, zl if side > 0 else zh, h[j] if side > 0 else lo[j]))
    return out


def yj(p):
    r = json.load(open(p))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    return pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close")}, index=pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(H.NY)).dropna()


def main(gc=None):
    d = SS.load()
    SD.zones = zones_random
    for name in ("gold_2009_17", "gold_2018_25", "nq_2015_19", "nq_2020_25"):
        df, mkt, tick, pv = d[name]
        print("placebo", name, SS.stats(SD.run(df, mkt, tick, pv, 3.0, "2R")), flush=True)
    SD.zones = ORIG
    pf = lambda s: round(s[s > 0].sum() / max(-s[s < 0].sum(), 1e-9), 2)
    for name in ("gold_2009_17", "gold_2018_25"):
        df, mkt, tick, pv = d[name]
        r = SD.run(df, mkt, tick, pv, 3.0, "2R")
        print(name, "PF by year:", {y: pf(g.usd) for y, g in r.groupby(r.t.map(lambda x: x.year))})
        print(" net by year:", {y: round(g.usd.sum()) for y, g in r.groupby(r.t.map(lambda x: x.year))})
        print(" PF by NY hour:", {h: pf(g.usd) for h, g in r.groupby(r.t.map(lambda x: x.hour))})
        print(" loss 1 MGC: median", round(r.usd[r.usd < 0].median(), 1), "worst decile", round(r.usd[r.usd < 0].quantile(0.1), 1))
        for tk in (0.3, 0.5, 1.0):
            print(" every fill / exit", tk, "worse:", SS.stats(SD.run(df, mkt, tk, pv, 3.0, "2R")), flush=True)
    for name in ("gold_2009_17", "gold_2018_25", "nq_2015_19", "nq_2020_25"):
        df, mkt, tick, pv = d[name]
        for s in (1, -1):
            SD.zones = lambda df, k, s=s: [z for z in ORIG(df, k) if z[1] == s]
            print(name, "long" if s > 0 else "short", SS.stats(SD.run(df, mkt, tick, pv, 3.0, "2R")), flush=True)
    SD.zones = ORIG
    if gc:
        one = pd.concat([yj(p) for p in sorted(glob.glob(gc + "/gc1m_*.json")) if json.load(open(p))["chart"]["result"]]).sort_index()
        one = one[~one.index.duplicated()]
        five = yj(gc + "/gc5m.json")
        for nm, df in ((f"GC=F 1m {one.index[0]:%Y-%m-%d} - {one.index[-1]:%Y-%m-%d}", one), (f"GC=F 5m {five.index[0]:%Y-%m-%d} - {five.index[-1]:%Y-%m-%d}", five)):
            print(nm, SS.stats(SD.run(df, "gold", 0.1, 10.0, 3.0, "2R")))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
