# ruff: noqa: E501
"""MnqOvernightOrb.cs (the overnight-bias opening-range breakout, docs/STRATEGY_SEARCH.md 213 / 215) against its Python
reference, research/zoo/orb_live.py orb_live, on the NinjaTrader stand-in: the same trades, entry for entry, at the
same prices. Seeded synthetic MNQ sessions (18:00-17:00 New York, 5-minute bars, the overnight session included)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from test_ninjatrader import DOTNET, ENV, sim  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "zoo"))
import iqcapital as IQ  # noqa: E402
import orb_live as OL  # noqa: E402

TICK, PV, FEE = 0.25, 2.0, 0.62
RTH0, RTH1 = 930, 1320  # 09:30 / 16:00 New York, minutes from 18:00 the evening before


def synthetic_mnq(n: int = 160, seed: int = 7, start: str = "2026-01-05") -> list:
    """Seeded MNQ-like trading days (18:00 the evening before to 17:00, 276 five-minute bars); about half drift one way
    overnight and on into the morning, so the open sits at one end of the overnight range and the range breaks."""
    rng = np.random.default_rng(seed)
    days, px = [], 21000.0
    for d in pd.bdate_range(start, periods=n):
        drift = rng.choice((-1, 1)) * rng.uniform(0.0006, 0.002) if rng.random() < 0.55 else 0.0
        o, h, lo, c = [], [], [], []
        for k in range(276):
            m = k * 5
            vol = 0.0005 if RTH0 <= m < RTH1 else 0.00025
            dr = drift / 186 if m < RTH0 else (drift / 60 if m < RTH0 + 300 else 0.0)
            op = px
            cl = op * (1 + rng.normal(0, vol) + dr)
            o.append(op), c.append(cl)
            h.append(max(op, cl) * (1 + abs(rng.normal(0, vol / 2))))
            lo.append(min(op, cl) * (1 - abs(rng.normal(0, vol / 2))))
            px = cl
        r = {k: np.round(np.array(x) / TICK) * TICK for k, x in zip(("o", "h", "l", "c"), (o, h, lo, c), strict=True)}
        r["h"] = np.maximum(r["h"], np.maximum(r["o"], r["c"]))
        r["l"] = np.minimum(r["l"], np.minimum(r["o"], r["c"]))
        days.append({"d": d.date(), "mm": np.arange(0, 1380, 5), **r})
    return days


def write_mnq(days: list, path: Path) -> list:
    """Bars as "yyyy-MM-dd HH:mm,o,h,l,c,v" (the bar's start, New York). Returns (day, bar) by row."""
    rows, idx = [], []
    for di, d in enumerate(days):
        base = pd.Timestamp(d["d"]) - pd.Timedelta(hours=6)
        for k in range(len(d["o"])):
            t = base + pd.Timedelta(minutes=int(d["mm"][k]))
            rows.append(f"{t:%Y-%m-%d %H:%M}," + ",".join(repr(float(d[x][k])) for x in ("o", "h", "l", "c")) + ",1.0")
            idx.append((di, k))
    path.write_text("\n".join(rows) + "\n")
    return idx


def research_days(days: list) -> list:
    """The research form (harness.rth5): the complete regular sessions (76 bars or more), their bars in New York
    minutes, the overnight range as d['on'], the ADX; d['di'] the day's place in `days`."""
    out = []
    for di, d in enumerate(days):
        rth = (d["mm"] >= RTH0) & (d["mm"] < RTH1)
        if rth.sum() < 76:
            continue
        on = (d["mm"] < RTH0)
        rec = {"d": d["d"], "di": di, "mm": (d["mm"][rth] + 1080) % 1440, "s": 1.0, "first": int(np.argmax(rth))}
        for k in ("o", "h", "l", "c"):
            rec[k] = d[k][rth]
        rec["v"] = np.ones(rth.sum())
        rec["on"] = (d["h"][on].max(), d["l"][on].min()) if on.sum() >= 12 else (np.nan, np.nan)
        out.append(rec)
    IQ.add_indicators(out)
    return out


def py_trades(days: list, start: float = 5000.0, start_at: float = 3500.0, guard: float = 1500.0, fomc=(),
              highest: float = 0.0, intraday=None) -> list:
    """The reference: orb_live at 1 MNQ, on a day only when the profit at the day's start is at least start_at and the
    balance is at least `guard` $ above the floor (the highest day-start balance less $2,000, at most $50,000)."""
    rd = research_days(days)
    rows = {}
    pos = 0
    for di, d in enumerate(days):
        for k in range(len(d["o"])):
            rows[(di, k)] = pos
            pos += 1
    out, cum, hwm = [], start, max(50000.0, highest)
    for i, d in enumerate(rd):
        bal = 50000.0 + cum
        hwm = max(hwm, bal)
        if cum < start_at or (guard and bal - min(hwm - 2000.0, 50000.0) < guard) or d["d"] in fomc:
            continue
        for side, kb, e, x, _why, xb in OL.orb_live(rd, i, TICK):
            if intraday is not None:  # docs 224: the high mark takes each bar's best price while the trade is open at its close
                gh, gl = intraday
                ge, gx = rows[(d["di"], d["first"] + kb)], rows[(d["di"], d["first"] + xb)]
                ext = gh[ge:gx] if side > 0 else gl[ge:gx]
                if len(ext):
                    hwm = max(hwm, 50000.0 + cum + float(max(side * (ext - e))) * PV)
            cum += (x - e) * side * PV - 2 * FEE
            out.append((side, rows[(d["di"], d["first"] + kb)], round(e, 6), rows[(d["di"], d["first"] + xb)], round(x, 6)))
            if intraday is not None:
                hwm = max(hwm, 50000.0 + cum)
    return out


def run(sim, path: Path, **props) -> list:  # noqa: F811
    args = [DOTNET, str(sim), str(path), "5", "Strategy=Orb", *[f"{k}={v}" for k, v in props.items()]]
    r = subprocess.run(args, capture_output=True, text=True, env=ENV)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout.splitlines()


def got_trades(lines: list) -> list:
    tt = [x.split(",")[1:] for x in lines if x.startswith("T,")]
    return [(int(t[0]), int(t[1]), round(float(t[2]), 6), int(t[3]), round(float(t[4]), 6)) for t in tt]


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
@pytest.mark.parametrize("seed", [7, 11])
def test_orb_matches_python(sim, tmp_path, seed):  # noqa: F811
    days = synthetic_mnq(seed=seed)
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    lines = run(sim, path, StartProfit=5000, FomcSkip="false")
    got, ref = got_trades(lines), py_trades(days)
    assert len(ref) >= 15
    assert {t[0] for t in ref} == {1, -1}
    assert got == ref
    assert not [x for x in lines if "LOG:" in x or "Exception" in x]
    names = [x.split(",")[6] for x in lines if x.startswith("T,")]
    assert {"Stop loss", "Profit target", "Time exit"} <= set(names)


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_waits_for_the_profit_and_the_cushion(sim, tmp_path):  # noqa: F811
    """No trade below +$3,500 (the default): from +$0 it never starts (its own trades are its only profit here). With
    the start lowered to $0: $800 in profit after a $52,000 high (the floor at $50,000) is under the $1,500 cushion, no
    trade until the cushion is back; trade for trade with the reference; with the guard off it trades from the start."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    lines = run(sim, path, FomcSkip="false")
    assert not got_trades(lines)
    assert any("WAITING: trades from +$3500" in x for x in lines if x.startswith("D,"))
    low = got_trades(run(sim, path, FomcSkip="false", StartAt=0, StartProfit=800, HighestBalance=52000))
    assert low == py_trades(days, start=800.0, start_at=0.0, highest=52000.0)
    free = got_trades(run(sim, path, FomcSkip="false", StartAt=0, StartProfit=800, HighestBalance=52000, CushionGuard=0))
    assert free == py_trades(days, start=800.0, start_at=0.0, highest=52000.0, guard=0)
    assert len(free) > len(low)


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_intraday_trailing(sim, tmp_path):  # noqa: F811
    """Docs 224: IntradayTrailing: the guard's high mark also takes each bar's best price while the trade is open at
    its close (and the balance after each exit). Trade for trade with the reference; it changes the guard's days here;
    off (the default) is the end-of-day reference."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    idx = write_mnq(days, path)
    gh = np.array([days[d]["h"][k] for d, k in idx])
    gl = np.array([days[d]["l"][k] for d, k in idx])
    props = dict(FomcSkip="false", StartAt=0, StartProfit=600)
    eod = py_trades(days, start=600.0, start_at=0.0)
    assert got_trades(run(sim, path, **props)) == eod
    lines = run(sim, path, IntradayTrailing="true", **props)
    ref = py_trades(days, start=600.0, start_at=0.0, intraday=(gh, gl))
    assert got_trades(lines) == ref and ref != eod


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_skips_fomc_days(sim, tmp_path):  # noqa: F811
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    base = got_trades(run(sim, path, StartProfit=5000, FomcSkip="false"))
    idx = write_mnq(days, path)
    traded = sorted({days[idx[t[1]][0]]["d"] for t in base})[:3]
    dates = ",".join(f"{d:%Y-%m-%d}" for d in traded)
    got = got_trades(run(sim, path, StartProfit=5000, FomcDates=dates))
    assert got == py_trades(days, fomc=set(traded))
    assert not {days[idx[t[1]][0]]["d"] for t in got} & set(traded)


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_safety(sim, tmp_path):  # noqa: F811
    """Every entry has its stop and target set first, on the right sides, the stop at most 100 points away; every trade
    is out the same day by the 15:30 open; one trade a day; 1 contract."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    idx = write_mnq(days, path)
    lines = run(sim, path, StartProfit=5000, FomcSkip="false")
    orders = [x.split(",")[1:] for x in lines if x.startswith("O,")]
    stops = {(o[0], o[2]): float(o[3]) for o in orders if o[1] == "SetStopLoss"}
    targets = {(o[0], o[2]): float(o[3]) for o in orders if o[1] == "SetProfitTarget"}
    enters = [o for o in orders if o[1] == "Enter"]
    assert enters
    for o in enters:
        di, k = idx[int(o[0])]
        side = 1 if o[2] == "OrbLong" else -1
        c = days[di]["c"][k]
        st, tg = stops[(o[0], o[2])], targets[(o[0], o[2])]
        assert 0 < side * (c - st) <= 100 + TICK
        assert abs(side * (tg - c) - 3 * side * (c - st)) <= 2 * TICK
        assert o[3] == "1"
    tt = [x.split(",")[1:] for x in lines if x.startswith("T,")]
    for t in tt:
        (d0, _k0), (d1, k1) = idx[int(t[1])], idx[int(t[3])]
        assert d1 == d0 and days[d1]["mm"][k1] <= RTH0 + 360  # by the 15:30 bar
    assert len({idx[int(t[1])][0] for t in tt}) == len(tt)
    assert all(x.split(",")[2] == "1" for x in lines if x.startswith("TN,"))


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_needs_history_and_overnight_bars(sim, tmp_path):  # noqa: F811
    days = synthetic_mnq(n=14)
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    lines = run(sim, path, StartProfit=5000, FomcSkip="false")
    assert not got_trades(lines)
    assert any("NOT READY" in x for x in lines if x.startswith("D,"))
    days = synthetic_mnq()
    for d in days:  # a regular-hours chart: no overnight bars
        keep = d["mm"] >= RTH0 - 30
        for k in ("o", "h", "l", "c", "mm"):
            d[k] = d[k][keep]
    write_mnq(days, path)
    lines = run(sim, path, StartProfit=5000, FomcSkip="false")
    assert not got_trades(lines)
    assert any("NO OVERNIGHT BARS" in x for x in lines if x.startswith("D,"))


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_rejected_exit_retries(sim, tmp_path):  # noqa: F811
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    base = [x.split(",")[1:] for x in run(sim, path, StartProfit=5000, FomcSkip="false") if x.startswith("T,")]
    te = next(t for t in base if "Time" in t[5])
    out = run(sim, path, StartProfit=5000, FomcSkip="false", RejectExitsAt=int(te[3]) - 1)
    hit = next(x.split(",")[1:] for x in out if x.startswith("T,") and x.split(",")[2] == te[1])
    assert hit[5] == "Exit retry" and int(hit[3]) == int(te[3]) + 1
    assert any("was refused" in x for x in out) and any("sending it again" in x for x in out)



@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
@pytest.mark.parametrize("minutes,props,want", [
    (5, {"SimInstrument": "NQ 12-26"}, "WRONG INSTRUMENT: MnqOvernightOrb trades MNQ only (this chart is NQ 12-26)"),
    (1, {}, "WRONG CHART: use a 5-minute MNQ chart (this one is 1 Minute)"),
])
def test_orb_wrong_chart_trades_nothing(sim, tmp_path, minutes, props, want):  # noqa: F811
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    args = [DOTNET, str(sim), str(path), str(minutes), "Strategy=Orb", "StartProfit=5000", *[f"{k}={v}" for k, v in props.items()]]
    r = subprocess.run(args, capture_output=True, text=True, env=ENV)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    out = r.stdout.splitlines()
    assert not [x for x in out if x.startswith("T,")]
    assert sum(want in x for x in out if x.startswith("P,")) == 1


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_live_gate_from_the_account(sim, tmp_path):  # noqa: F811
    """Live, the profit comes from the account's net liquidation (MnqCleanBand's and gold's profits included), not the
    replayed history: switched on at a day's 18:00 with the account at $54,000 it trades from that day on, trade for
    trade with the reference; at $52,000 (under +$3,500) it does not trade."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    idx = write_mnq(days, path)
    r = next(k for k, (di, kb) in enumerate(idx) if di == 60 and kb == 0)
    got = got_trades(run(sim, path, FomcSkip="false", SimRealtimeFrom=r, SimNetLiq=54000))
    ref = [t for t in py_trades(days, start=10.0**6) if t[1] >= r]
    assert len(ref) >= 5 and got == ref
    out = run(sim, path, FomcSkip="false", SimRealtimeFrom=r, SimNetLiq=52000)
    assert not got_trades(out)
    assert any("waiting for +$3500" in x for x in out if x.startswith("P,"))


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_broker_cancelled_stop_closes(sim, tmp_path):  # noqa: F811
    """The broker cancels the stop with the trade open: out at market at the next open ("No stop")."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    base = [x.split(",")[1:] for x in run(sim, path, StartProfit=5000, FomcSkip="false") if x.startswith("T,")]
    t = next(t for t in base if int(t[3]) - int(t[1]) >= 4)
    out = run(sim, path, StartProfit=5000, FomcSkip="false", SimBrokerCancelStopAt=int(t[1]) + 2)
    hit = next(x.split(",")[1:] for x in out if x.startswith("T,") and x.split(",")[2] == t[1])
    assert hit[5] == "No stop" and int(hit[3]) == int(t[1]) + 3
    assert any("no stop on the open position" in x for x in out if x.startswith("P,"))


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
@pytest.mark.parametrize("mode", ["template", "calendar"])
def test_orb_no_trade_on_an_early_close(sim, tmp_path, mode):  # noqa: F811
    """Docs 217: a holiday's 13:15 close is not a research day (harness.rth5 keeps sessions of 76+ bars): no trade on
    it and its candles stay out of the ADX, so every other trade is still the reference's. template: the close in the
    trading-hours template; calendar: not in the template, the Friday after Thanksgiving (2026-11-27)."""
    days = synthetic_mnq(n=200, start="2026-02-02")
    path = tmp_path / "mnq.csv"
    idx = write_mnq(days, path)
    full = got_trades(run(sim, path, StartProfit=5000, FomcSkip="false"))
    i = idx[full[-3][1]][0] if mode == "template" else idx[full[len(full) // 2][1]][0]  # a day with a trade
    if mode == "calendar":  # the sessions dated so day i is 2026-11-27
        start = pd.Timestamp("2026-11-27") - pd.offsets.BDay(i)
        for d, when in zip(days, pd.bdate_range(start, periods=len(days)), strict=True):
            d["d"] = when.date()
        assert days[i]["d"] == pd.Timestamp("2026-11-27").date()
        days = days[:i + 10]  # before Christmas Eve
    keep = days[i]["mm"] < 1155  # the session ends 13:15
    for k in ("o", "h", "l", "c", "mm"):
        days[i][k] = days[i][k][keep]
    idx = write_mnq(days, path)
    early = {"SimEarlyClose": f"{days[i]['d']:%Y-%m-%d} 13:15"} if mode == "template" else {}
    lines = run(sim, path, StartProfit=5000, FomcSkip="false", **early)
    assert not [x for x in lines if "LOG:" in x or "Exception" in x]
    got = got_trades(lines)
    assert not [t for t in got if idx[t[1]][0] == i]
    assert got == py_trades(days)


def second_break_day(days: list) -> tuple:
    """(day, its first break's candle end bar) for a day whose 15-minute candles break the opening range on the bias
    side twice (ADX above 20 both times): the case where a restart after the first must not take the second."""
    rd = research_days(days)
    for i, d in enumerate(rd):
        if i < 16 or not d["on"][0] > d["on"][1]:
            continue
        p = (d["o"][0] - d["on"][1]) / (d["on"][0] - d["on"][1])
        bias = 1 if p >= 2 / 3 else -1 if p <= 1 / 3 else 0
        b = IQ.bars(d, 15)
        if not bias or len(b) < 3:
            continue
        lvl = b[0][1] if bias > 0 else b[0][2]
        hits = [j for j in range(1, len(b)) if b[j][4] <= 915 and bias * (b[j][3] - lvl) > 0 and d["adx15"][j] > 20]
        if len(hits) >= 2 and b[hits[1]][5] - b[hits[0]][5] >= 3:
            return d["di"], d["first"] + b[hits[0]][5], d["first"] + b[hits[1]][5]
    raise AssertionError("no day with two breaks")


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_restart_after_the_first_break_takes_no_second(sim, tmp_path):  # noqa: F811
    """Docs 217: switched on (or reconnected) after the day's first break, with the replayed history under the profit
    gate: no trade that day, even though a later candle breaks again; the next days trade as the reference."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    idx = write_mnq(days, path)
    rows = {v: k for k, v in enumerate(idx)}
    di, first, second = second_break_day(days)
    r = rows[(di, first + 1)]
    lines = run(sim, path, FomcSkip="false", SimRealtimeFrom=r, SimNetLiq=54000)
    got = got_trades(lines)
    assert not [t for t in got if idx[t[1]][0] == di]
    nxt = rows[(di + 1, 0)]
    assert [t for t in got if t[1] >= nxt] == [t for t in py_trades(days, start=10.0**6) if t[1] >= nxt]


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_account_flattened_outside_sends_nothing(sim, tmp_path):  # noqa: F811
    """Docs 217: the account flattened outside the strategy (Flatten, the prop firm) during a trade: the stop is gone
    and the account is flat; the strategy sends no market exit (it would open a new position with no stop), no time
    exit and no new entry, and says so."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    write_mnq(days, path)
    r0 = 276 * 30
    base = got_trades(run(sim, path, FomcSkip="false", SimRealtimeFrom=r0, SimNetLiq=54000))
    t = next(t for t in base if t[3] - t[1] >= 4)
    e = t[1]
    lines = run(sim, path, FomcSkip="false", SimRealtimeFrom=r0, SimNetLiq=54000,
                SimForeignPosition=f"{e + 1}:{10**7}:{-t[0]}", SimBrokerCancelStopAt=e + 1)
    orders = [x.split(",")[1:] for x in lines if x.startswith("O,")]
    assert not [o for o in orders if int(o[0]) > e and o[1] in ("Exit", "Enter")]
    assert any("flattened outside the strategy" in x for x in lines if x.startswith("P,"))
    assert any("STOPPED" in x for x in lines if x.startswith("D,"))


@pytest.mark.skipif(DOTNET is None, reason="needs the .NET SDK")
def test_orb_late_fill_still_out_by_1530(sim, tmp_path):  # noqa: F811
    """Docs 217: an entry whose fill is reported bars later (a slow connection): the 15:30 exit still comes, the trade
    never runs into the evening or the next day."""
    days = synthetic_mnq()
    path = tmp_path / "mnq.csv"
    idx = write_mnq(days, path)
    lines = run(sim, path, StartProfit=5000, FomcSkip="false", SimHoldEntryBars=2)
    tt = [x.split(",")[1:] for x in lines if x.startswith("T,")]
    assert any(t[5] == "Time exit" for t in tt)
    for t in tt:
        (d0, _), (d1, k1) = idx[int(t[1])], idx[int(t[3])]
        assert d1 == d0 and days[d1]["mm"][k1] <= RTH0 + 360
