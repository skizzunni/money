# ruff: noqa: E501
"""Docs 246: a gradient-boosted tree that calls the next 5 / 15 minutes up or down (2026-12-11, an X post the user
sent, @crbpite8: a Polymarket bot on the 5-15-minute crypto up / down markets said to have made $285,484, 148 trades an
hour at about $23.59 each; a gradient-boosted tree scores up vs down from the price against the window's start, the
volatility, the time left and the order book, buys the side whose model probability beats the quoted price, and ranks
trades by how fast the money comes back. The post carries referral links). Polymarket's edge would be a mispriced
quote; futures have no quote to beat, so the question here is whether such a model calls the direction well enough
to pay for a futures trade. Section 196 used a model only as a filter on the band's trades; this is a stand-alone
model.

Rules, fixed before running (1-minute bars, scikit-learn's HistGradientBoostingClassifier, 200 trees, learning rate
0.05, 31 leaves, seed 0):
- Decisions every 5 minutes from 09:45 to 15:40 New York (h minutes must fit before 16:00).
- Features (prices in units of the last 60 minutes' 1-minute volatility): the return over the last 1 / 5 / 15 / 30 /
  60 minutes; the move from the 09:30 open; the place in the last 30 minutes' range; the volatility against its
  5-day median; minutes since 09:30; minutes left in the clock's 15-minute window and the move since its start (the
  post's "time left" and "price against the start"); the weekday. No order book (not in this data).
- Label: the close h minutes later above the next bar's open.
- Train on NQ 2015-2017 only. Out of sample: NQ 2018-19, NQ 2020 - Jun 2025, ES 2020-24 (the NQ model on ES's own
  features) and the live MNQ months.
- Trade: p >= thr long, p <= 1 - thr short, in at the next open + a tick, out h minutes later at the open less a
  tick; one position at a time; $0.62 a side.
Grid 6: h 5 / 15 x thr 0.52 / 0.55 / 0.58. Pass: PF > 1 on NQ 2018-19, NQ 2020-25, ES and live. The out-of-sample
AUC (0.5 = a coin) is reported for each set.

    ZOO_DATA=<data dir> python zoo/gbm_direction.py   (from research/)
"""
import os
import sys
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.dirname(__file__))
warnings.filterwarnings("ignore")
import stoch_scalp as SS  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage242_gbm_direction.csv")
FEATS = ["r1", "r5", "r15", "r30", "r60", "from_open", "rng_pos", "vol_ratio", "tod", "win_left", "win_move", "dow"]


def frame(df, h):
    """One row per decision bar (its close known), with the features, the label and the trade's prices."""
    df = df[["open", "high", "low", "close"]].copy()
    ix = df.index
    c, o = df["close"].to_numpy(), df["open"].to_numpy()
    mod = np.asarray(ix.hour * 60 + ix.minute)
    day = np.asarray(ix.tz_localize(None).normalize().as_unit("ns").asi8)
    lr = np.r_[np.nan, np.diff(np.log(c))]
    s = pd.Series(lr)
    vol = s.rolling(60).std().to_numpy()
    vmed = pd.Series(vol).rolling(1950, min_periods=500).median().to_numpy()
    lc = np.log(c)
    f = pd.DataFrame(index=ix)
    for n in (1, 5, 15, 30, 60):
        f[f"r{n}"] = (lc - np.r_[np.full(n, np.nan), lc[:-n]]) / (vol * np.sqrt(n))
    op = pd.Series(np.where(mod == 570, o, np.nan), index=ix).groupby(day).transform("first").to_numpy()
    f["from_open"] = (lc - np.log(op)) / (vol * np.sqrt(np.maximum(mod - 569, 1)))
    hi30 = df["high"].rolling(30).max().to_numpy()
    lo30 = df["low"].rolling(30).min().to_numpy()
    f["rng_pos"] = (c - lo30) / np.where(hi30 > lo30, hi30 - lo30, np.nan)
    f["vol_ratio"] = vol / vmed
    f["tod"] = mod - 570
    elapsed = mod % 15 + 1  # minutes since the clock's 15-minute window began, this bar included
    f["win_left"] = 15 - elapsed
    wstart = pd.Series(np.where(mod % 15 == 0, o, np.nan), index=ix).groupby(day).ffill().to_numpy()
    f["win_move"] = (lc - np.log(wstart)) / (vol * np.sqrt(elapsed))
    f["dow"] = ix.dayofweek
    n = len(c)
    j_in, j_out = np.arange(n) + 1, np.arange(n) + 1 + h
    ok_idx = j_out < n
    j_in, j_out = np.minimum(j_in, n - 1), np.minimum(j_out, n - 1)
    same = ok_idx & (day[j_out] == day) & ((np.asarray(ix.as_unit("ns").asi8)[j_out] - np.asarray(ix.as_unit("ns").asi8)) == (h + 1) * 60_000_000_000)
    dec = (mod >= 584) & (mod <= 939) & ((mod + 1) % 5 == 0) & same  # the bar ending on a 5-minute mark
    f["entry"] = o[j_in]
    f["exit"] = o[j_out]
    f["y"] = (c[j_out - 1] > o[j_in]).astype(int)
    f = f[dec].replace([np.inf, -np.inf], np.nan).dropna()
    return f


def trades(f, p, thr, h, tick, pv):
    res = []
    busy = pd.Timestamp(0, tz=f.index.tz)
    for t, pr, e, x in zip(f.index, p, f["entry"].to_numpy(), f["exit"].to_numpy(), strict=True):
        if t < busy:
            continue
        side = 1 if pr >= thr else -1 if pr <= 1 - thr else 0
        if not side:
            continue
        res.append((t, ((x - side * tick) - (e + side * tick)) * side * pv - 2 * 0.62))
        busy = t + pd.Timedelta(minutes=h + 1)
    return pd.DataFrame(res, columns=["t", "usd"])


def main():
    data = SS.load()
    nq = pd.concat([data["nq_2015_19"][0], data["nq_2020_25"][0]])
    rows, aucs = [], []
    for h in (5, 15):
        fn = frame(nq, h)
        tr = fn[fn.index < pd.Timestamp("2018-01-01", tz=fn.index.tz)]
        m = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=31, early_stopping=False, random_state=0)
        m.fit(tr[FEATS], tr["y"])
        tests = {"nq_2018_19": (fn[(fn.index >= pd.Timestamp("2018-01-01", tz=fn.index.tz)) & (fn.index < pd.Timestamp("2020-01-01", tz=fn.index.tz))], 0.25, 2.0),
                 "nq_2020_25": (fn[fn.index >= pd.Timestamp("2020-01-01", tz=fn.index.tz)], 0.25, 2.0),
                 "es_2020_24": (frame(data["es_2020_24"][0], h), 0.25, 5.0),
                 "live_mnq": (frame(data["live_mnq"][0], h), 0.25, 2.0)}
        probs = {k: m.predict_proba(v[0][FEATS])[:, 1] for k, v in tests.items()}
        a = {k: round(float(roc_auc_score(tests[k][0]["y"], probs[k])), 4) for k in tests}
        a["train"] = round(float(roc_auc_score(tr["y"], m.predict_proba(tr[FEATS])[:, 1])), 4)
        aucs.append(f"h {h}: AUC " + " ".join(f"{k} {v}" for k, v in a.items()) + "  (rows: " + " ".join(f"{k} {len(v[0])}" for k, v in tests.items()) + ")")
        print(aucs[-1], flush=True)
        for thr in (0.52, 0.55, 0.58):
            row = {"h": h, "thr": thr}
            for k, (f, tick, pv) in tests.items():
                for kk, v in SS.stats(trades(f, probs[k], thr, h, tick, pv)).items():
                    row[f"{k}_{kk}"] = v
            rows.append(row)
            print(row["h"], thr, " ".join(f"{k} {row[k + '_pf']} ({row[k + '_trades']}, {row[k + '_win']})" for k in tests), flush=True)
    out = pd.DataFrame(rows)
    sets = ["nq_2018_19", "nq_2020_25", "es_2020_24", "live_mnq"]
    out["passes"] = (out[[f"{s}_pf" for s in sets]] > 1).all(axis=1)
    out.to_csv(OUT, index=False)
    pd.set_option("display.width", 320)
    cols = ["h", "thr"] + [f"{s}_{x}" for s in sets for x in ("pf", "trades", "win")]
    txt = "\n".join(aucs) + "\n" + out[cols].to_string(index=False) + f"\npass (NQ 2018-19, NQ 2020-25, ES, live): {int(out.passes.sum())} of {len(out)}\n"
    print(txt)
    with open(OUT.replace(".csv", ".txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
