# ruff: noqa: E501
"""Docs 221: the trading rules from the user's TikTok carousel (2026-12-08, @jacobsxau: "trade only between 09:30
and 11:00, weekdays; maximum 2 trades per day; maximum daily loss of $500; cooldown of 30 min after a loss"), on the
shipped setup (MnqCleanBand + gold, the cushion guard, the news rule, the shipped steps) over 12-month starts.
Earlier sections: at most 3 trades a day (98: lower everywhere), the last entry at 13:30 (99: lower); the cooldown after
a loss, the 11:00 cutoff, at most 2 and the $500 day stop on this setup are new.

Fixed before running. Each rule alone and all four together, on the band's trades (the strong-break table the guard
uses the same way): "11:00" no entry from 11:00 (open trades run on as shipped); "2 a day" the day's first 2 trades;
"cooldown" no entry within 30 minutes of a losing trade's exit bar's end that day; "$500" the day stop $500 (shipped
$600). Dropping a trade leaves the day's later trades as they were (the band is flat between trades; its half-hour
checks do not depend on an earlier trade). A rule is worth adding only if no set loses more starts and the median
rises on dev 2015-19, unseen 2020-25 and 2011-14 (no gold there).

    ZOO_DATA=<data dir> python zoo/carousel_rules.py   (from research/)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import bad_runs as BR  # noqa: E402
import bench as B  # noqa: E402
import bigger_sizes as Z  # noqa: E402
import combine as C  # noqa: E402
import era_2011_account as E  # noqa: E402
import harness as H  # noqa: E402
import iq_orb_checks as Q  # noqa: E402
import iqcapital as IQ  # noqa: E402
import strats as S  # noqa: E402

OUT = os.path.join("..", "verification", "zoo", "stage217_carousel_rules.txt")


def timed(days, sym, legs):
    """harness.trades_of's rows with the entry and exit bars' start minutes (same calls, same order)."""
    tick, _ = H.SPEC[sym]
    rows = []
    for i in range(len(days)):
        for tr in S.everyday(days, i, tick=tick, legs=legs) or []:
            rows.append((days[i]["mm"][tr[1]], days[i]["mm"][tr[5]]))
    return rows


def with_times(days, sym):
    t, st = C.tables(days, sym)
    legs = (("gap_go", B.GAP), ("noise", B.BAND))
    for tab, lg in ((t, legs), (st, (("gap_go", B.GAP), ("noise", {**B.BAND, "min_stretch": 1.5})))):
        full = H.trades_of(S.everyday, days, sym, legs=lg)
        tm = timed(days, sym, lg)
        assert len(tm) == len(full)
        keep = ~full.d.isin(C.FOMC)
        tm = [x for x, k in zip(tm, keep, strict=True) if k]
        assert len(tm) == len(tab) and np.allclose(full[keep].usd.to_numpy(), tab.usd.to_numpy())
        tab["em"] = [a for a, _ in tm]
        tab["xm"] = [b for _, b in tm]
    return t, st


def apply(tab, cut, two, cool):
    keep = []
    for _, g in tab.groupby("d", sort=False):
        n, free_at = 0, -1
        for idx, r in g.iterrows():
            ok = (not cut or r.em < 660) and (not two or n < 2) and (not cool or r.em >= free_at)
            if ok:
                keep.append(idx)
                n += 1
                if r.usd < 0:
                    free_at = r.xm + 5 + 30
    return tab.loc[keep].reset_index(drop=True)


def main():
    lines = []

    def say(s):
        print(s, flush=True)
        lines.append(s)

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
    variants = (("shipped", (0, 0, 0), 600.0), ("11:00 cutoff", (1, 0, 0), 600.0), ("2 a day", (0, 1, 0), 600.0),
                ("30-min cooldown", (0, 0, 1), 600.0), ("$500 day stop", (0, 0, 0), 500.0), ("all four", (1, 1, 1), 500.0))
    res = {}
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = with_times(days, sym)
        dq = proxy if n == "2011-14" else Z.news(days, 3)
        g = None if n == "2011-14" else gold
        say(f"{n}:")
        for lab, f, ds in variants:
            tt, ss = apply(t, *f), apply(st, *f)
            r = BR.runs(tt, days, B.STEPS, ds, dq, extra=g, strong=ss, guard=1500.0, strong_below=1000.0)
            res[(n, lab)] = r
            say(f"   {lab:16s}: lost {int(r.lost.sum())}/{len(r)}, median ${r.profit.median():,.0f}, p10 ${r.profit.quantile(.1):,.0f}, "
                f"worst ${r.profit.min():,.0f}; band trades {len(tt)} (PF {C.pf(tt.usd):.2f}), longest losing-day run median {pd.Series(r.streak).median():.0f}")
    say("verdict (no more starts lost on any set and a higher median on all three):")
    for lab, _, _ in variants[1:]:
        ok = all(res[(n, lab)].lost.sum() <= res[(n, "shipped")].lost.sum() and res[(n, lab)].profit.median() > res[(n, "shipped")].profit.median()
                 for n in ("dev", "unseen_nq", "2011-14"))
        d = ", ".join(f"{n} {res[(n, lab)].profit.median() - res[(n, 'shipped')].profit.median():+,.0f}" for n in ("dev", "unseen_nq", "2011-14"))
        say(f"   {lab:16s}: {'ADD' if ok else 'no'} (median change {d})")
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
