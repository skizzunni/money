# ruff: noqa: E501
"""Docs 249: the shipped band + gap trade by calendar day type (2026-12-14, the user: "just keep thinking about new
ideas"). Option-expiry Fridays (the third Friday), quarterly expiries (March / June / September / December), the
turn of the month (its last trading day and the first three), the month's last day, the day before and after a market
holiday, Mondays and Fridays. Documented market effects; the band had been split by weekday only for gold (46).

Fixed before running: a day type is a candidate to skip only if the band + gap trades on it lose (PF < 1) on both NQ
2015-19 and NQ 2020 - Jun 2025, and a candidate to size up only if their PF is at least 1.5x the other days' on both;
a candidate then needs the account test before any change. FOMC days are left out (the bot does not trade them).
Per contract (1 MNQ), after costs. The days are rebuilt from the public NQ 1-minute history (tools/rebuild_data.py).

    ZOO_DATA=<data dir> python zoo/calendar_days.py   (from research/)
"""
import os
import pickle
import sys
import warnings

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
warnings.filterwarnings("ignore")
import bench as B  # noqa: E402
import harness as H  # noqa: E402
import strats as S  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage245_calendar_days.txt")


def sets():
    p = os.path.join(H.DATA, "zoo_days_nq.pkl")
    if not os.path.exists(p):
        nq = pd.read_pickle(os.path.join(H.DATA, "nq1m_scaled.pkl"))
        nd = H.rth5(nq[nq.index < pd.Timestamp("2025-07-01", tz=H.NY)])
        with open(p, "wb") as f:
            pickle.dump({"dev": ([r for r in nd if r["d"].year <= 2019], "MNQ"),
                         "unseen_nq": ([r for r in nd if r["d"].year >= 2020], "MNQ")}, f)
    with open(p, "rb") as f:
        return pickle.load(f)


def flags(dates):
    d = pd.Series(pd.to_datetime(dates))
    third_fri = (d.dt.weekday == 4) & (d.dt.day >= 15) & (d.dt.day <= 21)
    ym = d.dt.year * 12 + d.dt.month
    last = ym != ym.shift(-1)
    first_rank = d.groupby(ym).cumcount()
    nxt, prv = d.shift(-1), d.shift(1)
    bd = lambda a, b: np.busday_count(a.values.astype("datetime64[D]"), b.values.astype("datetime64[D]"))  # noqa: E731
    ok_n, ok_p = nxt.notna(), prv.notna()
    pre_h = pd.Series(False, index=d.index)
    post_h = pd.Series(False, index=d.index)
    pre_h[ok_n] = bd(d[ok_n], nxt[ok_n]) > 1
    post_h[ok_p] = bd(prv[ok_p], d[ok_p]) > 1
    f = pd.DataFrame({
        "opex Friday": third_fri,
        "quarterly expiry": third_fri & d.dt.month.isin([3, 6, 9, 12]),
        "turn of month": last | (first_rank <= 2),
        "month's last day": last,
        "pre-holiday": pre_h,
        "post-holiday": post_h,
        "Monday": d.dt.weekday == 0,
        "Friday": d.dt.weekday == 4,
    })
    f.index = list(dates)
    return f


def pf(u):
    gp, gl = u[u > 0].sum(), -u[u < 0].sum()
    return gp / gl if gl > 0 else np.inf


def main():
    lines = []
    res = {}
    for k, (days, sym) in sets().items():
        days = [x for x in days if x["d"] not in FOMC]
        t = H.trades_of(S.everyday, days, sym, legs=(("gap_go", B.GAP), ("noise", B.BAND)))
        f = flags([x["d"] for x in days])
        t = t.join(f, on="d")
        lines.append(f"{k}: {len(days)} days, {len(t)} trades, PF {pf(t.usd):.2f}, ${t.usd.sum():,.0f} at 1 MNQ")
        for col in f.columns:
            on, off = t[t[col]], t[~t[col]]
            res[(k, col)] = (pf(on.usd), pf(off.usd))
            lines.append(f"  {col:17s} days {int(f[col].sum()):4d}  trades {len(on):4d}  PF {pf(on.usd):5.2f} (other days {pf(off.usd):4.2f})"
                         f"  ${on.usd.sum():8,.0f}  ${on.usd.mean() if len(on) else 0:6.1f}/trade")
    lines.append("")
    for col in flags([pd.Timestamp('2020-01-02').date()]).columns:
        a, b = res[("dev", col)], res[("unseen_nq", col)]
        skip = a[0] < 1 and b[0] < 1
        up = a[0] >= 1.5 * a[1] and b[0] >= 1.5 * b[1]
        lines.append(f"{col:17s}: {'SKIP candidate' if skip else 'SIZE-UP candidate' if up else 'nothing'}")
    txt = "\n".join(lines)
    print(txt)
    with open(OUT, "w") as fh:
        fh.write(txt + "\n")


if __name__ == "__main__":
    main()
