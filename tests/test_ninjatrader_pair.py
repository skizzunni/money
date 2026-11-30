# ruff: noqa: E501
"""MnqMesLeadPair.cs (the NQ / ES lead pair, docs/STRATEGY_SEARCH.md 201, sim-only) against its Python reference,
research/zoo/nq_es_spread.py run(..., "follow", k, "none", exit_open=True), on the two-instrument stand-in
(ninjatrader/tests/PairSim): the same pairs, day for day, both legs at the same prices. Seeded synthetic paired
sessions (with pre-open and after-16:00 bars the strategy must ignore) and, with ZOO_DATA holding zoo_days.pkl, the
real 2020-24 NQ / ES days. Plus the safety rules that are not in the research: sim accounts only, the emergency stop,
one leg only."""
from __future__ import annotations

import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_ninjatrader import DOTNET, ENV, build

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "zoo"))
import nq_es_spread as N  # noqa: E402

pytestmark = pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
RTH = list(range(570, 960, 5))


@pytest.fixture(scope="module")
def pairsim(tmp_path_factory):
    out = tmp_path_factory.mktemp("ntpair")
    build(ROOT / "ninjatrader" / "tests" / "PairSim" / "PairSim.csproj", out)  # also proves it compiles as C# 5
    return out / "PairSim.dll"


def synthetic(n: int = 70, seed: int = 11):
    """Paired sessions: NQ ~25,000 and ES ~6,500 moving together, NQ with its own drift some days (a lead that
    builds or fades). Each day's bars 08:00-16:55 (RTH 09:30-15:55 in the reference)."""
    rng = np.random.default_rng(seed)
    nq_rows, es_rows, days = [], [], []
    nq, es = 25000.0, 6500.0
    for d in pd.bdate_range("2026-03-02", periods=n):
        lead = rng.normal(0, 0.004) if rng.random() < 0.35 else rng.normal(0, 0.0008)
        rec = {"nq": {k: [] for k in "ohlc"}, "es": {k: [] for k in "ohlc"}}
        for m in range(480, 1020, 5):
            mkt = rng.normal(0, 0.0007)
            own = lead / 78 * (1 if 570 <= m < 900 else 0) + rng.normal(0, 0.0003)
            for name, px, r in (("nq", nq, mkt * 1.2 + own), ("es", es, mkt)):
                o = px
                c = o * (1 + r)
                h = max(o, c) * (1 + abs(rng.normal(0, 0.0002)))
                lo = min(o, c) * (1 - abs(rng.normal(0, 0.0002)))
                o, h, lo, c = (round(x * 4) / 4 for x in (o, h, lo, c))
                row = (f"{d:%Y-%m-%d} {m // 60:02d}:{m % 60:02d}", o, h, lo, c)
                (nq_rows if name == "nq" else es_rows).append(row)
                if 570 <= m < 960:
                    for k, v in zip("ohlc", (o, h, lo, c), strict=True):
                        rec[name][k].append(v)
                if name == "nq":
                    nq = c
                else:
                    es = c
        a = {k: np.array(v) for k, v in rec["nq"].items()}
        b = {k: np.array(v) for k, v in rec["es"].items()}
        mm = np.array(RTH)
        days.append(dict(d=d.date(), mm=mm, nq=a, es=b, sp=np.log(a["c"] / a["o"][0]) - np.log(b["c"] / b["o"][0])))
    return nq_rows, es_rows, days


def write(rows, path: Path) -> Path:
    with path.open("w") as f:
        for t, o, h, lo, c in rows:
            f.write(f"{t},{float(o)!r},{float(h)!r},{float(lo)!r},{float(c)!r}\n")
    return path


def run_cs(pairsim, nq_rows, es_rows, tmp: Path, **props):
    a, b = write(nq_rows, tmp / "mnq.csv"), write(es_rows, tmp / "mes.csv")
    props = {"MnqQty": 1, "MesQty": 2, **props}  # the tests' sizes (the strategy's defaults are 2 / 3, below)
    args = [f"{k}={v}" for k, v in props.items()]
    r = subprocess.run([DOTNET, str(pairsim), str(a), str(b), "5", *args], capture_output=True, text=True, env=ENV)
    assert r.returncode == 0, r.stderr[-3000:]
    lines = r.stdout.splitlines()
    trades = [row.split(",")[1:] for row in lines if row.startswith("T,")]
    orders = [row.split(",")[1:] for row in lines if row.startswith("O,")]
    printed = [row[2:] for row in lines if row.startswith("P,")]
    return trades, orders, printed


def hhmm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def by_day(trades):
    out = {}
    for t in trades:
        out.setdefault(t[3][:10], {})[int(t[0])] = t
    return out


def same(a: str, b: float) -> bool:
    return math.isclose(float(a), b, rel_tol=1e-12, abs_tol=1e-9)


def assert_pairs_match(trades, ref, mnq_qty=1, mes_qty=2):
    got = by_day(trades)
    assert len(got) == len(ref), (len(got), len(ref))
    for r in ref:
        d = str(r["d"])
        assert d in got and set(got[d]) == {0, 1}, (d, got.get(d))
        nq, es = got[d][0], got[d][1]
        assert (int(nq[1]), int(nq[2])) == (r["side"], mnq_qty) and (int(es[1]), int(es[2])) == (-r["side"], mes_qty), (r, nq, es)
        assert nq[3] == es[3] == f"{d} {hhmm(r['entry_mm'])}" and nq[5] == es[5] == f"{d} {hhmm(r['exit_mm'])}", (r, nq, es)
        assert same(nq[4], r["n0"]) and same(es[4], r["e0"]) and same(nq[6], r["n1"]) and same(es[6], r["e1"]), (r, nq, es)
        assert nq[8] == es[8] == "15:55 exit"


def reference(days, k):
    det = []
    N.run(days, "follow", k, "none", exit_open=True, detail=det)
    return det


@pytest.mark.parametrize("seed", [11, 12, 13])
@pytest.mark.parametrize("k", [1.0, 1.5, 2.0])
def test_pairs_match_the_reference(pairsim, tmp_path, seed, k):
    nq_rows, es_rows, days = synthetic(seed=seed)
    ref = reference(days, k)
    assert ref, "the synthetic days must give some pairs"
    trades, _, _ = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=k, EmergencyStop=0)
    assert_pairs_match(trades, ref)


def test_sizes(pairsim, tmp_path):
    nq_rows, es_rows, days = synthetic(seed=12)
    trades, _, _ = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=1.5, EmergencyStop=0, MnqQty=3, MesQty=5)
    assert_pairs_match(trades, reference(days, 1.5), 3, 5)


@pytest.mark.skipif(not os.path.exists(os.path.join(os.environ.get("ZOO_DATA", ""), "zoo_days.pkl")),
                    reason="needs ZOO_DATA with zoo_days.pkl")
def test_real_2020_24_days(pairsim, tmp_path):
    """The real paired NQ / ES sessions with all 78 bars (all 458 of them have 78; the filter guards the research's
    average, which is by bar position, against a session with a missing bar)."""
    days = [x for x in N.paired() if len(x["mm"]) == 78]
    nq_rows, es_rows = [], []
    for x in days:
        for i, m in enumerate(x["mm"]):
            t = f"{x['d']:%Y-%m-%d} {hhmm(int(m))}"
            nq_rows.append((t, x["nq"]["o"][i], x["nq"]["h"][i], x["nq"]["l"][i], x["nq"]["c"][i]))
            es_rows.append((t, x["es"]["o"][i], x["es"]["h"][i], x["es"]["l"][i], x["es"]["c"][i]))
    for k in (1.5, 2.0):
        ref = reference(days, k)
        trades, _, _ = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=k, EmergencyStop=0)
        assert_pairs_match(trades, ref)
        assert len(ref) > 100


def test_sim_only(pairsim, tmp_path):
    nq_rows, es_rows, days = synthetic(seed=11)
    ref = reference(days, 1.5)
    trades, orders, printed = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=1.5, EmergencyStop=0, SimAccountName="TPT50K1")
    assert trades == [] and orders == []
    refused = [p for p in printed if "SIM ONLY" in p]
    assert len(refused) == len(ref) and {p[:10] for p in refused} == {str(r["d"]) for r in ref}
    trades, _, _ = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=1.5, EmergencyStop=0, SimAccountName="TPT50K1", SimOnly=False)
    assert_pairs_match(trades, ref)


def test_emergency_stop(pairsim, tmp_path):
    nq_rows, es_rows, days = synthetic(seed=13)
    ref = {str(r["d"]): r for r in reference(days, 1.0)}
    stop = 60.0
    trades, _, printed = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=1.0, EmergencyStop=stop)
    got = by_day(trades)
    hit = 0
    idx = {str(x["d"]): x for x in days}
    for d, legs in got.items():
        r, x = ref[d], idx[d]
        e = RTH.index(r["entry_mm"])
        pl = [(x["nq"]["c"][q] - r["n0"]) * r["side"] * 2 - (x["es"]["c"][q] - r["e0"]) * r["side"] * 2 * 5 for q in range(e, 78)]
        first = next((q for q, v in enumerate(pl) if v <= -stop), None)
        exit_mm = int(legs[0][5][-5:-3]) * 60 + int(legs[0][5][-2:])
        if first is not None and RTH[e + first] < 950:
            hit += 1
            assert legs[0][8] == legs[1][8] == "Emergency" and exit_mm == RTH[e + first + 1], (d, legs, first)
            assert same(legs[0][6], x["nq"]["o"][e + first + 1]) and same(legs[1][6], x["es"]["o"][e + first + 1])
        else:
            assert legs[0][8] == "15:55 exit", (d, legs)
    assert hit > 0 and sum("emergency stop" in p for p in printed) == hit


@pytest.mark.parametrize("leg", [0, 1])
@pytest.mark.parametrize("hook", ["SimRejectEntries", "SimIgnoreEntries"])
def test_one_leg_only(pairsim, tmp_path, leg, hook):
    nq_rows, es_rows, days = synthetic(seed=12)
    ref = reference(days, 1.5)
    bad = str(ref[1]["d"])
    trades, orders, printed = run_cs(pairsim, nq_rows, es_rows, tmp_path, K=1.5, EmergencyStop=0, **{hook: f"{leg}@{bad}"})
    got = by_day(trades)
    other = 1 - leg
    assert set(got[bad]) == {other}, got[bad]  # only the other leg traded that day
    t = got[bad][other]
    r = ref[1]
    entry = f"{bad} {hhmm(r['entry_mm'])}"
    after = RTH[RTH.index(r["entry_mm"]) + 1]
    assert t[3] == entry and t[8] == "One leg", t
    assert t[5] == f"{bad} {hhmm(after)}", t  # out at the next bar's open: the first bar it can see the lone leg
    if hook == "SimIgnoreEntries":
        assert any(o[2] == "Cancel" and int(o[1]) == leg and o[0].startswith(bad) for o in orders)
    rest = [x for x in ref if str(x["d"]) != bad]
    assert_pairs_match([x for x in trades if x[3][:10] != bad], rest)


def test_defaults_in_the_source():
    """The shipped defaults: 2 MNQ / 3 MES (close to the same dollars at Nov 2026 prices), K 2.0, sim only, the
    emergency stop at $1,000."""
    src = (ROOT / "ninjatrader" / "Strategies" / "MnqMesLeadPair.cs").read_text()
    for want in ("MnqQty = 2;", "MesQty = 3;", "K = 2.0;", "SimOnly = true;", "EmergencyStop = 1000.0;"):
        assert want in src, want
