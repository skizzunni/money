# ruff: noqa: E501
"""Docs 240: adding a contract to a band / gap trade that is already winning (2026-12-09, the user: "keep testing new
ideas"). Section 207 noted a video's "pyramiding" but never tried it on the band; sections 30 / 56 add a contract on a
strong break at the entry, section 53 takes one off early. Within the user's 3-contract cap.

Looked at first (the add alone, 1 contract, in at the level + a tick, out with the trade): added at +0.1% from the
entry PF 1.67 / 1.90 / 1.65 / 1.34 / 4.19 (dev / unseen NQ / ES / 2011-14 / live), at +0.2% 1.41 / 1.66 / 1.73 / 1.29
/ 3.59; the level must trade (a tick through) on a bar before the exit's bar.

The account test, fixed before running (band + gap + gold, the guard, the news rule, 12-month starts as shipped):
- "early": while the trade's size (the steps plus the strong-break contract) is under 3, one contract more once the
  trade reaches the level (so never above 3).
- "at3": when the size is 3, in with 2 and the third once the level trades.
- "both". Each at +0.1% and +0.2%: 6 variants. None while guarded.
Pass: no set loses more starts than shipped and the median rises on dev, unseen and 2011-14.

    ZOO_DATA=<data dir> python zoo/pyramid.py   (from research/)
"""
from __future__ import annotations

import inspect
import os
import pickle
import sys
import textwrap

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import harness as H  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage236_pyramid.txt")
LEVELS = (0.001, 0.002)


def add_table(days, sym):
    """Per day: the add contract's $ for each band / gap trade (NaN: the level never traded), as combine.tables orders them."""
    import bench as B
    import combine as C
    import strats as S
    tick, pv = H.SPEC[sym]
    legs = (("gap_go", B.GAP), ("noise", B.BAND))
    out = {f: {} for f in LEVELS}
    base = []
    for i in range(len(days)):
        d = days[i]
        if d["d"] in C.FOMC:
            continue
        rows = {f: [] for f in LEVELS}
        for tr in S.everyday(days, i, tick, legs=legs) or []:
            side, eb, e, x, _why, xb = tr[:6]
            base.append((x - e) * side * pv - 2 * H.FEE)
            for f in LEVELS:
                lvl = e + side * f * e
                seg = slice(eb, xb)
                hit = (d["h"][seg] >= lvl + tick).any() if side > 0 else (d["l"][seg] <= lvl - tick).any()
                rows[f].append(((x - lvl) * side - tick) * pv - 2 * H.FEE if hit else np.nan)
        for f in LEVELS:
            if rows[f]:
                out[f][d["d"]] = np.array(rows[f])
    return out, np.array(base)


def patched_runs():
    import bad_runs as BR
    src = textwrap.dedent(inspect.getsource(BR.runs))
    a = "                ad = np.concatenate([np.zeros(len(g) - len(ad)), ad]) if g is not None and len(ad) < len(g) else ad\n"
    b = a + ("                apd = AP[0].get(d) if (AP[0] is not None and not on and g is not None) else None\n"
             "                ap = np.concatenate([np.full(len(g) - len(apd), np.nan), apd]) if apd is not None else None\n"
             "                bm = np.concatenate([np.zeros(len(g) - len(apd), bool), np.ones(len(apd), bool)]) if apd is not None else None\n")
    c = "                    day_pl += usd * (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= 1 else q)\n"
    e = ("                    qq_ = (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= 1 else q)\n"
         "                    x_ = ap[k_] if ap is not None else np.nan\n"
         "                    if x_ == x_ and AP[1] in ('early', 'both') and 1 <= qq_ < 3:\n"
         "                        day_pl += usd * qq_ + x_\n"
         "                    elif ap is not None and bm[k_] and AP[1] in ('at3', 'both') and qq_ == 3:\n"
         "                        day_pl += usd * 2 + (x_ if x_ == x_ else 0.0)\n"
         "                    else:\n"
         "                        day_pl += usd * qq_\n")
    assert src.count(a) == 1 and src.count(c) == 1
    ns = dict(BR.__dict__)
    ns["AP"] = [None, None]
    exec(src.replace(a, b).replace(c, e), ns)
    return ns


def main():
    import bad_runs as BR
    import bench as B
    import bigger_sizes as Z
    import combine as C
    import era_2011_account as E
    import iq_orb_checks as Q
    import iqcapital as IQ
    ns = patched_runs()
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    gold = BR.gold_trades(os.path.join(H.DATA, "gold5.pkl"))
    gold = gold[~gold.d.isin(C.FOMC)]
    proxy = E.news_proxy(nw)
    sets["2011-14"] = (Q.cfd_sets(), "MNQ")
    lines = []
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        t, st = C.tables(days, sym)
        g = None if n == "2011-14" else gold
        ap, base = add_table(days, sym)
        assert len(base) == len(t) and np.allclose(base, t.usd.to_numpy()), "add table not aligned with combine.tables"
        r0 = BR.runs(t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
        ns["AP"][:] = [None, None]
        r1 = ns["runs"](t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0)
        assert np.allclose(r0.profit, r1.profit), "the patched loop differs with nothing added"
        for lab, r in (("shipped", r0),) + tuple(
                (f"{mode} +{f:.1%}", (ns["AP"].__setitem__(slice(None), [ap[f], mode]), ns["runs"](t, days, B.STEPS, 600.0, dq, extra=g, strong=st, guard=1500.0, strong_below=1000.0))[1])
                for mode in ("early", "at3", "both") for f in LEVELS):
            lines.append(f"{n:9s} {lab:12s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                         f"worst ${r.profit.min():,.0f}, cushion low median ${r.cush_lo.median():,.0f}")
            print(lines[-1], flush=True)
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
