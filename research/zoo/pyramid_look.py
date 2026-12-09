# ruff: noqa: E501, E731
"""Docs 240, looked at first: the add contract alone (1 contract) at +0.1 / 0.2 / 0.3% from a band / gap trade's entry, out
with the trade, on the five sets. Run from research/ with ZOO_DATA set; output in verification/zoo/stage236_pyramid_look.txt."""
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, 'zoo')
import bench as B
import combine as C
import harness as H
import iq_orb_checks as Q
import strats as S

sets = pickle.load(open(B.PK, "rb"))
sets = {n: sets[n] for n in ("dev", "unseen_nq", "unseen_es", "live")} | {"2011-14": (Q.cfd_sets(), "MNQ")}
legs = (("gap_go", B.GAP), ("noise", B.BAND))
for n, (days, sym) in sets.items():
    tick, pv = H.SPEC[sym]
    rows = []
    for i in range(len(days)):
        d = days[i]
        if d["d"] in C.FOMC:
            continue
        for tr in S.everyday(days, i, tick, legs=legs) or []:
            side, eb, e, x, why, xb = tr[:6]
            base = (x - e) * side * pv - 2 * H.FEE
            r = [d["d"], why, base]
            for f in (0.001, 0.002, 0.003):
                lvl = e + side * f * e
                seg = slice(eb, xb)  # bars before the exit bar
                hit = (d["h"][seg] >= lvl + tick).any() if side > 0 else (d["l"][seg] <= lvl - tick).any()
                r.append(((x - lvl) * side - tick) * pv - 2 * H.FEE if hit else np.nan)
            rows.append(r)
    t = pd.DataFrame(rows, columns=["d", "why", "base", "a10", "a20", "a30"])
    pf = lambda s: round(s[s > 0].sum() / -s[s < 0].sum(), 2)
    out = [f"{n}: {len(t)} band/gap trades, base PF {pf(t.base)}"]
    for c in ("a10", "a20", "a30"):
        s = t[c].dropna()
        out.append(f"{c}: added on {len(s)} ({len(s)/len(t):.0%}) PF {pf(s)} mean ${s.mean():.0f}")
    print(" | ".join(out), flush=True)
