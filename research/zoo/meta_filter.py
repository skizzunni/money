# ruff: noqa: E501
"""Docs 194 (research, 2026-11-30): a machine-learning "meta-label" filter on the shipped MNQ band trades.

The idea: keep the shipped strategy's signals, and let a small model trained on the signal's context (known at the
entry) skip the band entries it scores as least likely to win. Gap trades are untouched.

Rules, fixed before running:
- Trades: the shipped legs exactly as zoo/verify_result.py --fomc builds them (S.everyday with bench GAP and BAND, no
  trades on FOMC days), on bench.PK's sets; the baseline must reproduce docs "The result" (dev 865 band trades PF 1.56,
  unseen NQ 1,067 PF 1.66, live 49 PF 5.49).
- Features of a band trade, from bars before the fill only (the signal bar is the bar before the fill): the signal
  bar's end minute; side; the stretch past the band in sigmas (as the extra-contract rule measures it); sigma at that
  check over 14 sessions / over 60 sessions; the open's gap from the prior close / the 14-day average day range; the
  move from the open to the signal close in sigmas (the trade's way); the prior day's return (the trade's way) and range
  / the 14-day average; the signal bar's range and volume / their 14-session averages at that minute; weekday; the
  trade's number in the day; whether a gap trade came that day and its $; the $ of the day's earlier band trades that
  had closed by the fill; the 09:30-10:00 range / its 14-day average.
- Labels: P/L > 0 (classifier); P/L $ (regressor).
- Training on dev NQ 2015-19 only. Model choice by 5-fold time-ordered CV inside dev (sklearn TimeSeriesSplit): the
  classifiers HistGradientBoosting (max_depth 2 / 3, learning_rate 0.05, max_iter 100 / 300, min_samples_leaf 30 / 60)
  and a standardized logistic regression, picked by mean CV ROC AUC; the regressors the same HGB grid picked by mean CV
  Spearman correlation. The chosen model refit on all of dev, frozen.
- Skip rule: band trades scored below the 10th / 20th / 30th percentile of dev's scores (20% is the primary line;
  all three reported). A skipped trade is simply not taken (the strategy's own state runs on as if it had been; a live
  version would track it as a virtual position).
- Applied unchanged to unseen NQ 2020-25/06, ES and the live MNQ months.
- Pass gate: band net $ AND PF better than the baseline on unseen NQ, on its 2020-22 and 2023-25 halves, and on live;
  and the accounts (fresh 50K starts with the shipped steps, news rule, $600 day stop, extra contract) on dev and
  unseen NQ: no more starts lost and a median 12 months no lower.
- Control: the whole pipeline (model choice included) with dev's labels shuffled, 5 seeds: what noise looks like.

Run from research/: python zoo/meta_filter.py
"""
from __future__ import annotations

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
from scipy.stats import spearmanr  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402
from sklearn.model_selection import TimeSeriesSplit  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

FOMC = set(pd.to_datetime(pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "fomc_dates.csv")).date).dt.date)
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "verification", "zoo", "stage186_meta_filter")
FEATS = ["minute", "side", "stretch", "sig_ratio", "gap", "move", "pd_ret", "pd_range", "bar_range", "bar_vol",
         "weekday", "n_in_day", "had_gap", "gap_usd", "day_pl", "ib_range"]
HGB_GRID = [dict(max_depth=d, learning_rate=0.05, max_iter=n, min_samples_leaf=m)
            for d in (2, 3) for n in (100, 300) for m in (30, 60)]


def trades(days, sym):
    """S.everyday with the shipped legs, as H.trades_of, keeping the exit bar."""
    tick, pv = H.SPEC[sym]
    rows = []
    for i in range(len(days)):
        for tr in S.everyday(days, i, tick=tick, legs=(("gap_go", B.GAP), ("noise", B.BAND))) or []:
            side, ib, epx, xpx, why, xb = tr[:6]
            pts = (xpx - epx) * side
            rows.append((days[i]["d"], i, side, ib, xb, pts, pts * pv - 2 * H.FEE, why))
    t = pd.DataFrame(rows, columns=["d", "i", "side", "bar", "xbar", "pts", "usd", "why"])
    t = t[~t.d.isin(FOMC)].reset_index(drop=True)
    t["add"] = (B._stretch(days, t, 1.0) >= 1.5).astype(int)
    t["stretch"] = B._stretch(days, t, 1.0)
    return t


def _avg(days, i, f, n=14):
    v = [f(days[j]) for j in range(max(0, i - n), i)]
    v = [x for x in v if x == x]
    return float(np.mean(v)) if v else np.nan


def features(days, t):
    out = []
    for (d_, i), g in t.groupby(["d", "i"], sort=False):
        day = days[i]
        o, h, lo, c, v, mm = day["o"], day["h"], day["l"], day["c"], day["v"], day["mm"]
        pc, pc2 = H.prev(days, i, "c"), H.prev(days, i, "c", 2)
        pr = (days[i - 1]["h"].max() - days[i - 1]["l"].min()) * day["s"] / days[i - 1]["s"]
        rng14 = _avg(days, i, lambda x: (x["h"].max() - x["l"].min()) / x["c"][-1])
        ib_now = (h[:6].max() - lo[:6].min()) / o[0]
        ib14 = _avg(days, i, lambda x: (x["h"][:6].max() - x["l"][:6].min()) / x["o"][0])
        gap_rows = g[g.bar <= 1]
        n_band = 0
        for r in g.itertuples():
            if r.bar <= 1:
                continue
            b = r.bar - 1
            end = mm[b] + 5
            m14 = [S._moves(days, j).get(end, np.nan) for j in range(i - 14, i)]
            m60 = [S._moves(days, j).get(end, np.nan) for j in range(max(0, i - 60), i)]
            s14, s60 = np.nanmean(m14), np.nanmean(m60)

            def at(x, m=mm[b]):
                k = np.searchsorted(x["mm"], m)
                return k if k < len(x["mm"]) and x["mm"][k] == m else None

            br14 = _avg(days, i, lambda x: (x["h"][at(x)] - x["l"][at(x)]) / x["c"][at(x)] if at(x) is not None else np.nan)
            bv14 = _avg(days, i, lambda x: x["v"][at(x)] if at(x) is not None else np.nan)
            earlier = g[(g.bar > 1) & (g.xbar < r.bar) & (g.index < r.Index)]
            out.append(dict(idx=r.Index, minute=end, sig_ratio=s14 / s60,
                            gap=(o[0] / pc - 1) / rng14, move=r.side * (c[b] / o[0] - 1) / s14,
                            pd_ret=r.side * (pc / pc2 - 1) / rng14, pd_range=(pr / pc) / rng14,
                            bar_range=((h[b] - lo[b]) / c[b]) / br14, bar_vol=v[b] / bv14 if bv14 else np.nan,
                            weekday=pd.Timestamp(d_).weekday(), n_in_day=n_band, had_gap=int(len(gap_rows) > 0),
                            gap_usd=float(gap_rows.usd.sum()), day_pl=float(earlier.usd.sum()), ib_range=ib_now / ib14))
            n_band += 1
    f = pd.DataFrame(out).set_index("idx")
    return t.join(f)


def _clf(cfg):
    if cfg == "logit":
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    return HistGradientBoostingClassifier(random_state=0, **cfg)


def choose(X, y, usd):
    """Model choice by time-ordered CV on dev; returns (classifier cfg, its AUC, regressor cfg, its Spearman)."""
    ts = TimeSeriesSplit(5)
    Xf = X.fillna(X.median())
    best_c, best_r = (None, -1), (None, -9)
    for cfg in HGB_GRID + ["logit"]:
        a = []
        for tr, te in ts.split(X):
            m = _clf(cfg).fit((Xf if cfg == "logit" else X).iloc[tr], y[tr])
            a.append(roc_auc_score(y[te], m.predict_proba((Xf if cfg == "logit" else X).iloc[te])[:, 1]))
        if np.mean(a) > best_c[1]:
            best_c = (cfg, float(np.mean(a)))
    for cfg in HGB_GRID:
        a = []
        for tr, te in ts.split(X):
            m = HistGradientBoostingRegressor(random_state=0, **cfg).fit(X.iloc[tr], usd[tr])
            a.append(spearmanr(m.predict(X.iloc[te]), usd[te]).statistic)
        if np.mean(a) > best_r[1]:
            best_r = (cfg, float(np.mean(a)))
    return best_c[0], best_c[1], best_r[0], best_r[1]


def fit(X, y, usd, cfg_c, cfg_r):
    med = X.median()
    mc = _clf(cfg_c).fit(X.fillna(med) if cfg_c == "logit" else X, y)
    mr = HistGradientBoostingRegressor(random_state=0, **cfg_r).fit(X, usd)

    def score_c(Z):
        return mc.predict_proba(Z.fillna(med) if cfg_c == "logit" else Z)[:, 1]
    return mc, mr, score_c, mr.predict


def pf(u):
    u = np.asarray(u)
    return u[u > 0].sum() / max(-u[u < 0].sum(), 1e-9)


def acct(t, days):
    res = H.account(t[["d", "usd", "add"]], days, steps=B.STEPS, day_stop=600.0, day_qty=B._news(days))
    p = np.array([x[1] for x in res])
    return sum(x[0] for x in res), float(np.median(p)), len(res)


def evaluate(sets, T, scorer, cut):
    """Per set: band trades / PF / net before and after skipping band trades scored below cut; halves; accounts."""
    rows = []
    for n, (days, _) in sets.items():
        t = T[n]
        band = t.bar > 1
        s = np.full(len(t), np.inf)
        s[band.to_numpy()] = scorer(t.loc[band, FEATS])
        keep = s >= cut
        tk = t[keep]
        r = dict(set=n, n0=int(band.sum()), pf0=pf(t.usd[band]), net0=t.usd[band].sum(),
                 n1=int((tk.bar > 1).sum()), pf1=pf(tk.usd[tk.bar > 1]), net1=tk.usd[tk.bar > 1].sum())
        if n == "unseen_nq":
            yr = pd.to_datetime(t.d).dt.year
            for lab, msk in (("20-22", yr <= 2022), ("23-25", yr >= 2023)):
                bm = band & msk
                km = bm & pd.Series(keep, index=t.index)
                r[f"pf0_{lab}"], r[f"net0_{lab}"] = pf(t.usd[bm]), t.usd[bm].sum()
                r[f"pf1_{lab}"], r[f"net1_{lab}"] = pf(t.usd[km]), t.usd[km].sum()
        if n in ("dev", "unseen_nq"):
            r["lost0"], r["med0"], r["starts"] = acct(t, days)
            r["lost1"], r["med1"], _ = acct(tk, days)
        rows.append(r)
    return pd.DataFrame(rows)


def passes(e):
    u = e.set_index("set")
    ok = all(u.loc[s, "net1"] > u.loc[s, "net0"] and u.loc[s, "pf1"] > u.loc[s, "pf0"] for s in ("unseen_nq", "live"))
    un = u.loc["unseen_nq"]
    ok &= all(un[f"net1_{h}"] > un[f"net0_{h}"] and un[f"pf1_{h}"] > un[f"pf0_{h}"] for h in ("20-22", "23-25"))
    ok &= all(u.loc[s, "lost1"] <= u.loc[s, "lost0"] and u.loc[s, "med1"] >= u.loc[s, "med0"] for s in ("dev", "unseen_nq"))
    return bool(ok)


def pipeline(sets, T, y_dev, usd_dev, log):
    Xd = T["dev"].loc[T["dev"].bar > 1, FEATS]
    cfg_c, auc, cfg_r, rho = choose(Xd, y_dev, usd_dev)
    mc, mr, sc, sr = fit(Xd, y_dev, usd_dev, cfg_c, cfg_r)
    log(f"  chosen classifier {cfg_c} (dev CV AUC {auc:.3f}); regressor {cfg_r} (dev CV Spearman {rho:.3f})")
    out = {}
    for name, scorer in (("classifier", sc), ("regressor", sr)):
        dev_scores = scorer(Xd)
        for q in (10, 20, 30):
            cut = float(np.percentile(dev_scores, q))
            out[(name, q)] = evaluate(sets, T, scorer, cut)
    return out, (mc, cfg_c), Xd


def main() -> None:
    lines = []

    def log(s=""):
        print(s)
        lines.append(s)

    sets = pickle.load(open(B.PK, "rb"))
    T = {n: features(d, trades(d, s)) for n, (d, s) in sets.items()}
    log("Baseline (shipped legs, no trades on FOMC days), band trades:")
    for n, t in T.items():
        b = t.usd[t.bar > 1]
        g = t.usd[t.bar <= 1]
        log(f"  {n}: band {len(b)} ({np.mean(b > 0):.0%}, PF {pf(b):.2f}, ${b.sum():,.0f}) | gap {len(g)} (PF {pf(g):.2f}, ${g.sum():,.0f})")
    pd.concat([t.assign(set=n)[["set", "d", "side", "bar", "usd"] + FEATS][t.bar > 1] for n, t in T.items()]).to_csv(OUT + "_features.csv", index=False)
    td = T["dev"][T["dev"].bar > 1]
    y, usd = (td.usd > 0).astype(int).to_numpy(), td.usd.to_numpy()
    log("\nThe filter (trained on dev 2015-19 only):")
    res, (mc, cfg_c), Xd = pipeline(sets, T, y, usd, log)
    for (name, q), e in res.items():
        log(f"\n== {name}, skip the bottom {q}% (dev cutoff) == gate: {'PASS' if passes(e) else 'fail'}")
        for r in e.to_dict("records"):
            s = f"  {r['set']:10s} band {r['n0']:4d} -> {r['n1']:4d}  PF {r['pf0']:.2f} -> {r['pf1']:.2f}  net ${r['net0']:,.0f} -> ${r['net1']:,.0f}"
            if r["set"] == "unseen_nq":
                for h in ("20-22", "23-25"):
                    s += f" | {h} PF {r['pf0_' + h]:.2f}->{r['pf1_' + h]:.2f} ${r['net0_' + h]:,.0f}->${r['net1_' + h]:,.0f}"
            if r["set"] in ("dev", "unseen_nq"):
                s += f" | starts {int(r['starts'])}: lost {int(r['lost0'])} -> {int(r['lost1'])}, median ${r['med0']:,.0f} -> ${r['med1']:,.0f}"
            log(s)
    # permutation importance of the chosen classifier on unseen NQ (AUC)
    tu = T["unseen_nq"][T["unseen_nq"].bar > 1]
    Xu = tu[FEATS]
    Xu_ = Xu.fillna(Xd.median()) if cfg_c == "logit" else Xu
    pi = permutation_importance(mc, Xu_, (tu.usd > 0).astype(int), scoring="roc_auc", n_repeats=10, random_state=0)
    auc_u = roc_auc_score((tu.usd > 0).astype(int), mc.predict_proba(Xu_)[:, 1])
    log(f"\nClassifier AUC on unseen NQ: {auc_u:.3f}; on live: "
        f"{roc_auc_score((T['live'].usd[T['live'].bar > 1] > 0).astype(int), mc.predict_proba((T['live'].loc[T['live'].bar > 1, FEATS].fillna(Xd.median()) if cfg_c == 'logit' else T['live'].loc[T['live'].bar > 1, FEATS]))[:, 1]):.3f}")
    log("Permutation importance on unseen NQ (AUC drop, mean of 10):")
    for f_, m_ in sorted(zip(FEATS, pi.importances_mean, strict=True), key=lambda x: -x[1]):
        log(f"  {f_:10s} {m_:+.4f}")
    log("\nControl: the same pipeline with dev's labels shuffled (5 seeds), skip the bottom 20%:")
    for seed in range(5):
        rng = np.random.default_rng(seed)
        perm = rng.permutation(len(y))
        r_, _, _ = pipeline(sets, T, y[perm], usd[perm], log)
        for name in ("classifier", "regressor"):
            e = r_[(name, 20)].set_index("set")
            log(f"  seed {seed} {name}: unseen NQ net ${e.loc['unseen_nq', 'net0']:,.0f} -> ${e.loc['unseen_nq', 'net1']:,.0f} "
                f"(PF {e.loc['unseen_nq', 'pf0']:.2f} -> {e.loc['unseen_nq', 'pf1']:.2f}); live ${e.loc['live', 'net0']:,.0f} -> "
                f"${e.loc['live', 'net1']:,.0f} (PF {e.loc['live', 'pf0']:.2f} -> {e.loc['live', 'pf1']:.2f}); gate {'PASS' if passes(r_[(name, 20)]) else 'fail'}")
    with open(OUT + ".txt", "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
