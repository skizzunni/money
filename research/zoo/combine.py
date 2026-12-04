# ruff: noqa: E501
"""Docs 214: what the last sections add to the shipped strategy, together (2026-12-04, the user: "combine all ur
knowledge see what u make better in our current").

Fixed before running, each against the shipped strategy (gap trade + band, FOMC days off, the news rule, the shipped
steps, strong-break contract, $600 day stop, cushion guard: bad_runs.runs as docs 180):
- V1 bias filter: the overnight bias of docs 213 (09:30 in the top / bottom third of the 18:00-09:29 range): band and
  gap trades against it are skipped (middle third: all kept);
- V2 bias contract: one more contract on band and gap trades the bias's way (as the strong-break contract, at most 3);
- V3 the ORB inside the bot: docs 213's capped overnight-bias ORB (stop min(0.3 ATR, 100 points), target 3x, ADX 20,
  one a day, flat 15:30) as a third leg, one position at a time with the gap trade and the band (the earlier entry
  first), at the bot's contracts, the day stop over all;
- V4 = V3 only once the account is +$3,500 (below it the shipped trades).
Sets: dev 2015-19, unseen 2020 - Jun 2025, 2011-14 (the CFD, the news rule from docs 212's price stand-in), and live
2026 trade by trade. Adopted only if on dev, unseen and 2011-14: no more starts lost, the median higher and the 10th
percentile not lower.

    ZOO_DATA=<data dir> python zoo/combine.py   (from research/)
"""
import inspect
import pickle
import sys
import textwrap
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import bad_runs as BR  # noqa: E402
import bench as B  # noqa: E402
import era_2011_account as E  # noqa: E402
import harness as H  # noqa: E402
import iq_orb_checks as Q  # noqa: E402
import iqcapital as IQ  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv("fomc_dates.csv").date).dt.date)


def bias(d):
    oh, ol = d["on"]
    if not oh > ol:
        return 0
    p = (d["o"][0] - ol) / (oh - ol)
    return 1 if p >= 2 / 3 else -1 if p <= 1 / 3 else 0


def with_orb(days, i, tick, **_):
    out = S.gap_go(days, i, tick, **B.GAP) or []
    out += S.noise(days, i, tick, **B.BAND) or []
    out += Q.orb(days, i, tick, cap=100.0) or []
    return S.merge(out)


def tables(days, sym, orb=False):
    legs = (("gap_go", B.GAP), ("noise", B.BAND))
    t = H.trades_of(with_orb, days, sym) if orb else H.trades_of(S.everyday, days, sym, legs=legs)
    st = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", {**B.BAND, "min_stretch": 1.5})))
    t, st = t[~t.d.isin(FOMC)].reset_index(drop=True), st[~st.d.isin(FOMC)].reset_index(drop=True)
    t["add"] = (B._stretch(days, t, 1.0) >= 1.5).astype(int)
    return t, st


def runs_hi():
    """bad_runs.runs with HI: (usd by day, add by day) used instead of the main table once the account is +GATE."""
    src = textwrap.dedent(inspect.getsource(BR.runs))
    for a, b in (("day_pl, g = 0.0, (stday.get(d) if on and cush < strong_below else byday.get(d))",
                  "usehi = HI[0] is not None and bal - 50000.0 >= GATE[0] and not on\n"
                  "            day_pl, g = 0.0, (stday.get(d) if on and cush < strong_below else (HI[0].get(d) if usehi else byday.get(d)))"),
                 ("ad = adds.get(d, np.zeros(0)) if not on else np.zeros(0)",
                  "ad = (HI[1].get(d, np.zeros(0)) if usehi else adds.get(d, np.zeros(0))) if not on else np.zeros(0)")):
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(BR.__dict__)
    ns["HI"], ns["GATE"] = [None, None], [0.0]
    exec(src, ns)
    return ns


def line(r):
    return f"lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}"


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def main():
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq", "live"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    ns = runs_hi()
    res = {}
    for n, (days, sym) in sets.items():
        dq = proxy if n == "2011-14" else B._news(days)
        bmap = {x["d"]: bias(x) for x in days}
        t0, st = tables(days, sym)
        tb = t0.assign(b=t0.d.map(bmap))
        t1 = tb[~(tb.b * tb.side < 0)].drop(columns="b").reset_index(drop=True)
        t2 = tb.assign(add=np.minimum(1, tb["add"] + (tb.b * tb.side > 0).astype(int))).drop(columns="b")
        t3, _ = tables(days, sym, orb=True)
        if n == "live":
            print(f"live 2026 (trades, 1 MNQ): shipped {len(t0)} PF {pf(t0.usd):.2f} ${t0.usd.sum():,.0f} | V1 {len(t1)} PF {pf(t1.usd):.2f} "
                  f"${t1.usd.sum():,.0f} | V3 {len(t3)} PF {pf(t3.usd):.2f} ${t3.usd.sum():,.0f}", flush=True)
            continue
        out = {}
        for lab, t, hi, gate in (("V0 shipped", t0, None, 0.0), ("V1 bias filter", t1, None, 0.0), ("V2 bias contract", t2, None, 0.0),
                                 ("V3 ORB inside", t3, None, 0.0), ("V4 ORB from +3.5k", t0, t3, 3500.0)):
            ns["HI"][:] = [None, None] if hi is None else [{d: g.usd.to_numpy() for d, g in hi.groupby("d")},
                                                         {d: g["add"].to_numpy() for d, g in hi.groupby("d")}]
            ns["GATE"][0] = gate
            out[lab] = ns["runs"](t, days, B.STEPS, 600.0, dq, strong=st, guard=1500.0, strong_below=1000.0)
        res[n] = out
        print(f"{n}: " + " || ".join(f"{k}: {line(r)}" for k, r in out.items()), flush=True)
    print("verdict (no more lost, median higher, p10 not lower on dev, unseen and 2011-14):")
    for lab in ("V1 bias filter", "V2 bias contract", "V3 ORB inside", "V4 ORB from +3.5k"):
        ok = all(res[n][lab].lost.sum() <= res[n]["V0 shipped"].lost.sum() and res[n][lab].profit.median() > res[n]["V0 shipped"].profit.median()
                 and res[n][lab].profit.quantile(.1) >= res[n]["V0 shipped"].profit.quantile(.1) for n in res)
        print(f"  {lab}: {'PASSES' if ok else 'fails'}")


if __name__ == "__main__":
    main()
