# ruff: noqa: E501, E731
"""Docs 237: the VIX and the band (2026-12-09). Sections 149-154 sorted the band's days by realized range; the VIX is the
options market's forecast. The shipped band + gap trades (combine.tables) by the prior close's VIX, its 1-year
percentile, VIX / VIX3M (the term structure), the VIX's daily change and VIX9D / VIX, in fifths; PF and $ a day at 1
contract. Exploration on dev first; unseen as the check. Yahoo's ^VIX / ^VIX3M / ^VIX9D / ^VVIX daily closes.

    ZOO_DATA=<data dir> python zoo/vix_regime.py <dir with %5EVIX.json ...> dev|unseen_nq   (from research/)
"""
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
import combine as C  # noqa: E402
import iqcapital as IQ  # noqa: E402


def main(vdir, setname):
    def yv(n):
        r = json.load(open(f"{vdir}/%5E{n}.json"))["chart"]["result"][0]
        return pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s").normalize().date).dropna()
    v = pd.DataFrame({k: yv(k) for k in ("VIX", "VIX3M", "VIX9D", "VVIX")})
    v.index = pd.to_datetime(v.index)
    v = v[~v.index.duplicated(keep="last")]
    f = pd.DataFrame(index=v.index)
    f["vix"] = v.VIX
    f["vix_pct"] = v.VIX.rolling(252, min_periods=120).rank(pct=True)
    f["ts"] = v.VIX / v.VIX3M
    f["d1"] = np.log(v.VIX).diff()
    f["short"] = v.VIX9D / v.VIX
    f = f.shift(1)  # known before the session (yesterday's close)
    days, sym = IQ.load()[setname]
    t, _ = C.tables(days, sym)
    t["d"] = pd.to_datetime(t.d)
    day = t.groupby("d").usd.sum()
    x = f.reindex(day.index)
    pf = lambda s: s[s > 0].sum() / -s[s < 0].sum()
    print(setname, len(t), "trades")
    for col in ("vix", "vix_pct", "ts", "d1", "short"):
        q = pd.qcut(x[col], 5, labels=False, duplicates="drop")
        g = pd.DataFrame({"usd": day, "q": q}).dropna().groupby("q").usd
        print(col, "fifths' edges", np.round(x[col].quantile([.2, .4, .6, .8]).to_numpy(), 3), "| PF", g.apply(pf).round(2).tolist(), "| $/day", g.mean().round(0).tolist(), "| days", g.size().tolist())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
