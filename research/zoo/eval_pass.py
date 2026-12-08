# ruff: noqa: E501
"""Docs 219: passing Take Profit Trader's Classic 50K Test with the shipped bot (2026-12-08, the user: "Classics eval
rn"). The Test, from third-party summaries (TPT's own pages refuse automated reads): pass at +$3,000; a $2,000
trailing drawdown on end-of-day balances; the 50% consistency rule (no day may be half or more of the total profit:
past the target, the target becomes more than twice the best day); a minimum of trading days (sources say 3 or 5: 5
used); up to 6 contracts; no daily loss limit on Classic (one source lists $1,000, checked below as a variant).

Fixed before running. A Test starts every 5th session; it passes at the first session's end with profit >= $3,000,
profit > 2 x the best day and >= 5 days traded; it fails when the balance touches the floor (high - $2,000, and a
variant where the floor stops at $50,000); after 60 sessions it is still open. Sizes: the shipped steps (1, 2 from
+$2,000, 3 from +$3,500: the Test passes before 3), Step2At 0 (2 from day one) and Step2At = Step3At = 0 (3 from day
one), the strong-break and news-day contracts as shipped, never past 3 (the user's limit); the $600 day stop; MNQ alone and with
gold (gold skips FOMC days, docs 218); the shipped cushion guard ($1,500: 1 contract; $1,000: strong breaks only).
Measured on dev 2015-19, unseen 2020-25 and 2011-14 (no gold). Pick: the highest pass rate within 60 sessions on
the worst of the three sets; the median sessions to pass beside it.

Corrected after the first run, before any pick: that run's "fixed 3" let the strong break take a 4th contract (past the
user's 3 and not what MnqCleanBand does: FixedContracts turns the extra contracts off, so the settings are the steps);
the sizes are now the step settings, capped at 3. The Tests also run on to 126 sessions (6 months: the Test has no time
limit, only its monthly fee), the pass rate within 60 sessions still the pick; a run without the cushion guard shows
the fail check works.

    ZOO_DATA=<data dir> python zoo/eval_pass.py   (from research/)
"""
import os
import pickle
import sys
import warnings

import numpy as np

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

OUT = os.path.join("..", "verification", "zoo", "stage215_eval_pass.txt")
TARGET, DD, MIN_DAYS, HORIZON, EVERY, PICK_BY = 3000.0, 2000.0, 5, 126, 5, 60


def tests(t, all_days, steps, day_qty, extra=None, strong=None, guard=1500.0, strong_below=1000.0, lock=True,
          day_limit=0.0, max_q=3, day_cap=0.0):
    """bad_runs.runs' day loop on Test starts. Returns rows (result, sessions, days traded, best day)."""
    days = [r["d"] for r in all_days]
    byday = {d: g.usd.to_numpy() for d, g in t.groupby("d")}
    stday = {d: g.usd.to_numpy() for d, g in strong.groupby("d")} if strong is not None else {}
    exday = {d: g.usd.to_numpy() for d, g in extra.groupby("d")} if extra is not None else {}
    adds = {d: g["add"].to_numpy() for d, g in t.groupby("d")}
    out = []
    for s in range(0, len(days) - HORIZON, EVERY):
        bal = high = 50000.0
        res, traded, best = "open", 0, 0.0
        for n_ in range(1, HORIZON + 1):
            d = days[s + n_ - 1]
            floor = min(high - DD, 50000.0) if lock else high - DD
            cush = bal - floor
            on = bool(guard) and cush < guard
            day_pl, g = 0.0, (stday.get(d) if on and cush < strong_below else byday.get(d))
            ds = max(100.0, min(600.0, 0.25 * cush)) if on else 600.0
            if day_limit:
                ds = min(ds, day_limit)
            if d in exday and bal - 50000.0 >= 0.0 and not on:
                g = np.concatenate([exday[d], g]) if g is not None else exday[d]
            dead = False
            if g is not None:
                prof = bal - 50000.0
                q = 1
                for lim, qq in steps:
                    if prof >= lim:
                        q = qq
                q = day_qty(d, q)
                if q <= 0:
                    g, q = None, 0
                q = min(q, 1) if on else q
                ad = adds.get(d, np.zeros(0)) if not on else np.zeros(0)
                ad = np.concatenate([np.zeros(len(g) - len(ad)), ad]) if g is not None and len(ad) < len(g) else ad
                n_gold = len(exday[d]) if (d in exday and bal - 50000.0 >= 0.0 and not on) else 0
                gold_pl = 0.0
                for k_, usd in enumerate(g if g is not None else []):
                    if day_pl <= -ds or (day_cap and k_ >= n_gold and day_pl - gold_pl >= day_cap):  # docs 223: no new MNQ entry once MNQ's day is up day_cap $
                        break
                    day_pl += usd * (min(q + int(ad[k_]), max(q, max_q)) if len(ad) and q >= 1 else q)
                    if k_ < n_gold:
                        gold_pl = day_pl
                    if bal + day_pl <= floor:
                        dead = True
                        break
            bal += day_pl
            if g is not None and day_pl != 0:
                traded += 1
                best = max(best, day_pl)
            if dead or bal <= floor:
                res = "fail"
                break
            high = max(high, bal)
            prof = bal - 50000.0
            if prof >= TARGET and prof > 2 * best and traded >= MIN_DAYS:
                res = "pass"
                break
        out.append((res, n_, traded, best))
    return out


def line(rows):
    r = np.array([x[0] for x in rows])
    n = np.array([x[1] for x in rows])
    ps = n[r == "pass"]
    p60 = np.mean((r == "pass") & (n <= PICK_BY))
    by = ", ".join(f"{np.mean((r == 'pass') & (n <= m)):.0%}" for m in (21, 42, 63, 126))
    return (f"pass within 1/2/3/6 months {by}; fail {np.mean(r == 'fail'):.0%}; sessions to pass median "
            f"{np.median(ps) if len(ps) else float('nan'):.0f}; best day $1,500+ in {np.mean([x[3] >= 1500 for x in rows]):.0%}"), p60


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
    sizes = (("shipped steps", B.STEPS, 3), ("2 from day 1", ((0, 2), (3500, 3)), 3), ("3 from day 1", ((0, 3),), 3))
    score = {}
    for n in ("dev", "unseen_nq", "2011-14"):
        days, sym = sets[n]
        t, st = C.tables(days, sym)
        say(f"{n} ({len(range(0, len(days) - HORIZON, EVERY))} Test starts, every 5th session):")
        for lab, steps, mq in sizes:
            dq = proxy if n == "2011-14" else Z.news(days, mq)
            for gl in (False, True):
                if gl and n == "2011-14":
                    continue
                for lock, dl in ((True, 0.0), (False, 0.0), (True, 1000.0)):
                    if (not lock or dl) and gl:
                        continue
                    rows = tests(t, days, steps, dq, extra=gold if gl else None, strong=st, lock=lock, day_limit=dl, max_q=mq)
                    s, p = line(rows)
                    var = ("" if lock else ", floor not locked at $50,000") + (", $1,000 daily loss limit" if dl else "")
                    say(f"   {lab:13s} {'+ gold' if gl else 'MNQ   '}{var}: {s}")
                    if lock and not dl and not gl:
                        z = tests(t, days, steps, dq, strong=st, guard=0.0, max_q=mq)
                        say(f"   {lab:13s} MNQ   , no cushion guard (a check): {line(z)[0]}")
                    if lock and not dl:
                        score.setdefault((lab, gl), []).append(p) if (n != "2011-14" or not gl) else None
    say("pick (highest pass rate within 60 sessions on the worst set; MNQ alone counts 2011-14, with gold dev and unseen only):")
    for (lab, gl), ps in sorted(score.items(), key=lambda kv: -min(kv[1])):
        say(f"   {lab:13s} {'+ gold' if gl else 'MNQ   '}: worst-set pass {min(ps):.0%}  ({', '.join(f'{x:.0%}' for x in ps)})")
    with open(OUT, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
