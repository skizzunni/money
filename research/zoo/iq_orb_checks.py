# ruff: noqa: E501
"""Docs 213: checks on the one IQCapital strategy that passed (Conti's overnight-bias opening-range breakout,
iqcapital.conti_orb), fixed before running:
1. by year on dev / unseen / live, and on 2011-2014 (histdata's Nasdaq 100 CFD, band_2011.cfd_days, its overnight range
   from the same 1-minute data, as overnight.on_map);
2. a neighbourhood: k (stop = k x ATR, target 3k) 0.25 / 0.3 / 0.35, ADX above 15 / 20 / 25, no ADX filter, target 2x /
   4x; passes as a plateau only if every neighbour has PF > 1 on dev and unseen;
3. its overlap with the shipped strategy: the daily P/L correlation and how often both trade the same day (same and
   opposite sides).

    ZOO_DATA=<data dir> python zoo/iq_orb_checks.py [account]   (from research/; "account": step 4, the 50K account)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, "zoo")
warnings.filterwarnings("ignore")
import band_2011 as BB  # noqa: E402
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import iqcapital as IQ  # noqa: E402
import overnight as ON  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv("fomc_dates.csv").date).dt.date)


def orb(days, i, tick, k=0.3, adx_min=20.0, tmult=3.0, cap=0.0, **_):
    """conti_orb with the target multiple free (3 as stated)."""
    d = days[i]
    a = IQ.atr15(days, i)
    oh, ol = d["on"]
    if np.isnan(a) or not oh > ol:
        return []
    pos = (d["o"][0] - ol) / (oh - ol)
    bias = 1 if pos >= 2 / 3 else -1 if pos <= 1 / 3 else 0
    b = IQ.bars(d, 15)
    if not bias or len(b) < 3:
        return []
    orh, orl = b[0][1], b[0][2]
    for j in range(1, len(b)):
        c, e, nxt = b[j][3], b[j][4], b[j][5]
        if e > 915 or nxt >= len(d["mm"]):
            break
        if bias * (c - (orh if bias > 0 else orl)) > 0 and (adx_min <= 0 or d["adx15"][j] > adx_min):
            e0 = d["o"][nxt]
            r = min(k * a, cap) if cap else k * a  # docs 213 follow-up: the stop capped (100 points = the shipped $200)
            px, x, xb, why = H.walk(d, nxt, bias, e0 - bias * r, e0 + bias * tmult * r, 925, tick)
            return [(bias, nxt, px, x, why, xb)]
    return []


def cfd_sets():
    df = pd.read_parquet(os.path.join(H.DATA, "hf_nsx", "ticks.parquet"))
    wall = (pd.DatetimeIndex(df["ts"]) - pd.Timedelta(hours=5)).tz_localize(None)
    df = df.set_index(wall.tz_localize(H.NY, ambiguous="NaT", nonexistent="NaT"))[["open", "high", "low", "close", "volume"]].astype(float)
    df = df[df.index.notna()]
    f = (BB.REF / df.close.groupby(df.index.tz_localize(None).to_period("M")).transform("first")).to_numpy()
    for col in ("open", "high", "low", "close"):
        df[col] = ((df[col].to_numpy() * f) / BB.TICK).round() * BB.TICK
    df["volume"], df["scale"] = 0.0, f
    days = H.rth5(df)
    on = ON.on_map(df)
    for d in days:
        d["on"] = on.get(d["d"], (np.nan, np.nan))
    IQ.add_indicators(days)
    return [d for d in days if d["d"] < pd.Timestamp("2015-01-01").date()]


def pf(u):
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def line(t):
    u = t.usd
    return f"{len(u)} tr, win {np.mean(u > 0):.0%}, PF {pf(u):.2f}, ${u.sum():,.0f}" if len(u) else "0 tr"


def main():
    sets = IQ.load()
    sets["cfd_2011_14"] = (cfd_sets(), "MNQ")
    print("1. by set and year (k 0.3, ADX 20, target 3x):")
    for n, (days, sym) in sets.items():
        t = H.trades_of(orb, days, sym)
        t["y"] = pd.to_datetime(t.d).dt.year
        print(f"   {n}: {line(t)}; long {line(t[t.side > 0])}; short {line(t[t.side < 0])}")
        print("      " + ", ".join(f"{y} {pf(g.usd):.2f} ${g.usd.sum():,.0f}" for y, g in t.groupby("y")))
    print("2. neighbourhood (dev | unseen | live | 2011-14):")
    grid = [dict(k=k) for k in (0.25, 0.35)] + [dict(adx_min=a) for a in (15.0, 25.0, 0.0)] + [dict(tmult=m) for m in (2.0, 4.0)]
    for g in grid:
        print(f"   {g}: " + " | ".join(line(H.trades_of(orb, days, sym, **g)) for days, sym in sets.values()), flush=True)
    print("3. overlap with the shipped strategy (dev + unseen):")
    for n in ("dev", "unseen_nq"):
        days, sym = sets[n]
        t = H.trades_of(orb, days, sym)
        base = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        base = base[~base.d.isin(FOMC)]
        a = t.groupby("d").usd.sum().to_frame("o").join(base.groupby("d").usd.sum().to_frame("b"), how="outer").fillna(0)
        both = set(t.d) & set(base.d)
        sides = base.groupby("d").side.first()
        opp = sum(1 for _, r in t.iterrows() if r.d in both and sides[r.d] != r.side)
        print(f"   {n}: daily correlation {np.corrcoef(a.o, a.b)[0, 1]:.2f}; ORB days {t.d.nunique()}, shipped days {base.d.nunique()}, "
              f"both {len(both)} (opposite first sides {opp}); ORB on days the shipped one sits out: {line(t[~t.d.isin(set(base.d))])}")
    pickle.dump({n: H.trades_of(orb, d, s) for n, (d, s) in sets.items()}, open(os.path.join(H.DATA, "iq_orb_trades.pkl"), "wb"))


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def account_test():
    """4. The 50K account (fixed before running): harness.account (fresh starts every month, 12 months, the $2,000 trailing
    floor, the shipped 1 / 2 / 3 steps and strong-break contract, the $600 day stop between trades, the news rule on the
    futures sets; FOMC days off for both): the shipped strategy alone, the ORB alone, and both on one account (one
    table in time order, the ORB at the same contracts, no strong-break contract). Adding it passes only with no more
    starts lost than shipped alone, the median higher and the 10th percentile not lower, on dev and unseen."""
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq", "live"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    sets["cfd_2011_14"] = (cfd_sets(), "MNQ")
    for n, (days, sym) in sets.items():
        if n == "live":
            continue
        base = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        base = base[~base.d.isin(FOMC)].reset_index(drop=True)
        base["add"] = (B._stretch(days, base, 1.0) >= 1.5).astype(int)
        o = H.trades_of(orb, days, sym)
        o = o[~o.d.isin(FOMC)].reset_index(drop=True)
        o["add"] = 0
        both = pd.concat([base, o[base.columns]]).sort_values(["d", "bar"], kind="stable").reset_index(drop=True)
        acc = dict(steps=B.STEPS, day_stop=600.0, day_qty=None if n.startswith("cfd") else B._news(days))

        def st(r):
            p = np.array([x[1] for x in r])
            return f"{len(r)} starts, lost {sum(x[0] for x in r)}, median ${np.median(p):,.0f}, p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f}"
        print(f"4. {n}{' (no news rule)' if n.startswith('cfd') else ''}:")
        for lab, t in (("shipped alone", base), ("ORB alone", o), ("both", both)):
            print(f"   {lab:13s}: {st(H.account(t, days, **acc))}", flush=True)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "account":
    account_test()


def follow_up():
    """5. Follow-up fixed before running: the stop capped at 100 points ($200 a MNQ, the shipped hard stop), target 3x
    the stop; the ORB as its own strategy at 1 fixed contract (nq_es_pair_account_long.account_pair: added after the
    bot's day, not times its contracts, the bot's day stop does not stop it), from +$0 or once the account is +$3,500.
    Same pass rule as 4."""
    import nq_es_pair_account_long as PA
    sets = IQ.load()
    nw = pickle.load(open(B.PK, "rb"))
    for n in ("dev", "unseen_nq", "live"):
        m = {x["d"]: x["news"] for x in nw[n][0]}
        for x in sets[n][0]:
            x["news"] = m.get(x["d"], (np.nan, np.nan, np.nan))
    sets["cfd_2011_14"] = (cfd_sets(), "MNQ")
    ns = PA.account_pair()
    for n, (days, sym) in sets.items():
        o = H.trades_of(orb, days, sym, cap=100.0)
        o = o[~o.d.isin(FOMC)]
        print(f"5. {n}: capped ORB {line(o)}", flush=True)
        if n == "live":
            continue
        base = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        base = base[~base.d.isin(FOMC)].reset_index(drop=True)
        base["add"] = (B._stretch(days, base, 1.0) >= 1.5).astype(int)
        acc = dict(steps=B.STEPS, day_stop=600.0, day_qty=None if n.startswith("cfd") else B._news(days))
        per = o.groupby("d").usd.sum().to_dict()
        for gate in (None, 0.0, 3500.0):
            ns["PAIR"][:] = [None if gate is None else per, gate or 0.0, 1.0]
            r = ns["account_pair"](base, days, **acc)
            p = np.array([x[1] for x in r])
            lab = "shipped alone" if gate is None else f"+ ORB 1 MNQ from +${gate:,.0f}"
            print(f"   {lab:24s}: {len(r)} starts, lost {sum(x[0] for x in r)}, median ${np.median(p):,.0f}, p10 ${np.percentile(p, 10):,.0f}, worst ${p.min():,.0f}", flush=True)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "follow":
    follow_up()
