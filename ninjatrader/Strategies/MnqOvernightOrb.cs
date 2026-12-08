// MNQ Overnight-Bias ORB: the opening-range breakout on the side the overnight session points to (docs/STRATEGY_SEARCH.md
// 213 and 215). A third leg on the same account as MnqCleanBand and MgcOvernightCarry (the user, 2026-12-07: "you can add
// multiple ideas into one strategy"); it runs on its own 5-minute MNQ chart and trades only once the account is
// StartAt $ in profit (default +$3,500), at a fixed Contracts MNQ (default 1).
//
// 5-minute MNQ chart with the overnight session (the CME US Index Futures ETH trading hours), New York times:
//   * the overnight range: the high / low of the bars from 18:00 to 09:29 (at least 12 bars); the 09:30 bar's open in
//     its top third: longs only, its bottom third: shorts only, the middle: no trade;
//   * the opening range: the 09:30-09:45 candle (15-minute candles built from the 5-minute bars, regular hours only);
//   * a later 15-minute candle closing beyond it on the bias side, ending by 15:15, with ADX(14) on the 15-minute candles
//     above AdxMin (20): a market order at that close (filled at the next open);
//   * the stop: that close less r, r = min(K (0.3) x the average true range of the last 15 regular sessions, MaxStop
//     (100 points, $200 a MNQ)); the target: the close plus TargetX (3) x r; both on the tick grid, set with the entry;
//   * out at market at the 15:25 bar's close (filled at the 15:30 open; a holiday's early close: 5 minutes before it);
//     one trade a day (the day's first break only); FOMC statement days and early-close days off; no trade on a day
//     that starts under CushionGuard $ above the account's floor.
// research/zoo/orb_live.py orb_live is the same rule in Python and tests/test_ninjatrader_orb.py holds the two to
// trade-for-trade agreement on the NinjaTrader stand-in.
// RESULT (docs 216, 2026-12-07): optional. In the full stack it never lost an account or brought one closer to its
// floor; it added about $3,900 a year in 2020-25 (91% of 12-month windows) and about nothing in 2011-19. A bet that
// the fast markets of 2020-2026 continue, not a proven edge for every market.
#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.DrawingTools;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class MnqOvernightOrb : Strategy
    {
        // Wilder's ADX on the 15-minute candles, run on from the first candle loaded (research/zoo/iqcapital.py adx)
        sealed class Adx
        {
            const int N = 14;
            bool has;
            int m = -1, dxCount;
            double ph, pl, pc, sTr, sP, sN, dxSum;
            public double Value = double.NaN;

            public void Add(double h, double l, double c)
            {
                if (!has)
                {
                    has = true;
                    ph = h; pl = l; pc = c;
                    return;
                }
                m++;
                double tr = Math.Max(h, pc) - Math.Min(l, pc);
                double up = h - ph, dn = pl - l;
                double pdm = up > dn && up > 0 ? up : 0.0, ndm = dn > up && dn > 0 ? dn : 0.0;
                ph = h; pl = l; pc = c;
                if (m < N)
                {
                    sTr += tr; sP += pdm; sN += ndm;
                    if (m < N - 1)
                        return;
                }
                else
                {
                    sTr = sTr - sTr / N + tr;
                    sP = sP - sP / N + pdm;
                    sN = sN - sN / N + ndm;
                }
                double pdi = 100 * sP / sTr, ndi = 100 * sN / sTr;
                double dx = 100 * Math.Abs(pdi - ndi) / Math.Max(pdi + ndi, 1e-9);
                dxCount++;
                if (dxCount < N) dxSum += dx;
                else if (dxCount == N) { dxSum += dx; Value = dxSum / N; }
                else Value = (Value * (N - 1) + dx) / N;
            }
        }

        sealed class Rth  // a regular session (09:30-16:00): its high, low, last close, bars
        {
            public double H = double.MinValue, L = double.MaxValue, C = double.NaN;
            public int Bars;
        }

        TimeZoneInfo newYork;
        readonly List<Rth> hist = new List<Rth>();  // complete regular sessions (at least 76 five-minute bars)
        readonly Adx adx = new Adx();
        Rth rth;
        DateTime day = DateTime.MinValue;
        double onHigh, onLow, open0 = double.NaN, orHigh, orLow, cH, cL, atr = double.NaN;
        int onBars, bias, candles, cBars, cStart = -1;
        bool tradedToday, fomcToday, allowed, exiting, stopGone, halfDay;
        bool halted;  // docs 217: the account was flattened outside the strategy: no more orders until it is re-enabled
        int pos;
        DateTime posDay = DateTime.MinValue, stopGoneUtc = DateTime.MinValue;
        int exitBar = -1;
        bool exitRefused, entryPart;
        Order entryOrder;
        string status = "waiting for history";
        double hwm = double.NaN, cushion = double.NaN;
        bool guarded, hwmLive;
        HashSet<DateTime> fomcSet;

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "MnqOvernightOrb";
                Description = "The 09:30-09:45 range broken on the overnight session's side, ADX above 20; stop 0.3 ATR (100 points at most), target 3x; out 15:30.";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.UniqueEntries;
                IsExitOnSessionCloseStrategy = true;  // a backstop only: the trade is out by 15:30
                ExitOnSessionCloseSeconds = 60;
                BarsRequiredToTrade = 0;
                StartBehavior = StartBehavior.WaitUntilFlat;
                RealtimeErrorHandling = RealtimeErrorHandling.StopCancelCloseIgnoreRejects;
                // docs 217: the replayed history does not hold the live trade (the profit gate), so a reconnect must not
                // recalculate (that would cancel the live stop and target): keep running with the orders in place
                ConnectionLossHandling = ConnectionLossHandling.KeepRunning;
                K = 0.3;
                MaxStop = 100;
                TargetX = 3.0;
                AdxMin = 20;
                LastSignalAt = 915;  // 15:15: the latest signal candle's end
                ExitAt = 925;        // the 15:25 bar's close: out at the 15:30 open
                Contracts = 1;
                StartAt = 3500;
                StartBalance = 50000;
                StartProfit = 0;
                UseAccountBalanceLive = true;
                PlaceOrders = true;
                CushionGuard = 1500;
                TrailingDrawdown = 2000;
                HighestBalance = 0;
                IntradayTrailing = false;  // docs 224: on for a drawdown that trails open profit (Take Profit Trader Classic PRO)
                FomcSkip = true;
                FomcDates = "2025-01-29,2025-03-19,2025-05-07,2025-06-18,2025-07-30,2025-09-17,2025-10-29,2025-12-10,2026-01-28,2026-03-18,2026-04-29,2026-06-17,2026-07-29,2026-09-16,2026-10-28,2026-12-09,2027-01-27,2027-03-17,2027-04-28,2027-06-09,2027-07-28,2027-09-15,2027-10-27,2027-11-17,2028-01-26";
            }
            else if (State == State.DataLoaded)
            {
                newYork = NewYork();
                sessions = new SessionIterator(Bars);
                fomcSet = new HashSet<DateTime>();
                foreach (string x in (FomcDates ?? "").Split(new[] { ',', ';', ' ' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    DateTime f;
                    if (DateTime.TryParseExact(x.Trim(), "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out f))
                        fomcSet.Add(f.Date);
                    else
                        Print("Overnight ORB: FOMC date '" + x + "' is not yyyy-MM-dd - ignored");
                }
                Print("Overnight ORB settings: " + Instrument.FullName + ", " + BarsPeriod.Value + " " + BarsPeriod.BarsPeriodType +
                      ", account " + (Account == null ? "none" : Account.Name) + ", " + Contracts + " MNQ from +$" + StartAt +
                      ", stop " + K + " ATR (at most " + MaxStop + " points), target " + TargetX + "x, ADX above " + AdxMin);
            }
            else if (State == State.Realtime)
            {
                Gate();  // enabled mid-session: from the account, not the replayed history
                Print("Overnight ORB live: profit over the start balance $" + Profit().ToString("F0", CultureInfo.InvariantCulture) +
                      (allowed ? " - trading" : " - waiting for +$" + StartAt));
            }
        }

        static TimeZoneInfo NewYork()
        {
            try { return TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time"); }
            catch (TimeZoneNotFoundException) { return TimeZoneInfo.FindSystemTimeZoneById("America/New_York"); }
        }

        DateTime ToNy(DateTime t)
        {
            TimeZoneInfo platform = NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo ?? TimeZoneInfo.Local;
            return TimeZoneInfo.ConvertTime(DateTime.SpecifyKind(t, DateTimeKind.Unspecified), platform, newYork);
        }

        // the bar end (New York minutes) by which to be out: ExitAt's bar end, or 5 minutes before an earlier session end
        // in the trading-hours template; the Friday after Thanksgiving and Christmas Eve (13:15 close): 13:10 at the latest
        SessionIterator sessions;
        DateTime flatDay = DateTime.MinValue;
        int flatCached;

        int FlatBy(DateTime barEndPlatform)
        {
            DateTime endNy = ToNy(barEndPlatform);
            if (endNy.Date == flatDay) return flatCached;
            int flat = ExitAt + 5;
            try
            {
                if (sessions != null && sessions.GetNextSession(barEndPlatform, true))
                {
                    DateTime end = ToNy(sessions.ActualSessionEnd);
                    if (end.Date == endNy.Date)
                        flat = Math.Min(flat, end.Hour * 60 + end.Minute - 5);
                }
            }
            catch (Exception)
            {
                // no session information: ExitAt, and the next-day rule as the backstop
            }
            if ((endNy.Month == 11 && endNy.DayOfWeek == DayOfWeek.Friday && endNy.Day >= 23 && endNy.Day <= 29) ||
                (endNy.Month == 12 && endNy.Day == 24))
                flat = Math.Min(flat, 790);
            flatDay = endNy.Date;
            flatCached = flat;
            return flat;
        }

        double CumProfit { get { return SystemPerformance.AllTrades.TradesPerformance.Currency.CumProfit; } }

        // docs 224: a drawdown that trails intraday (open profit included, as Take Profit Trader's Classic PRO account):
        // the high mark also takes the account's equity at each bar's best price for an open position, so the next day's
        // guard measures from the floor the firm uses (as MnqCleanBand's)
        void TrackIntradayPeak()
        {
            if (!IntradayTrailing || double.IsNaN(hwm) || (State == State.Realtime && !hwmLive))
                return;
            MarketPosition m = Position.MarketPosition;
            double best = m == MarketPosition.Flat ? 0 : Position.GetUnrealizedProfitLoss(PerformanceUnit.Currency, m == MarketPosition.Long ? High[0] : Low[0]);
            if (State == State.Realtime && UseAccountBalanceLive && Account != null)
            {
                double liq = Account.Get(AccountItem.NetLiquidation, Currency.UsDollar);
                if (liq > 0)
                {
                    double atClose = m == MarketPosition.Flat ? 0 : Position.GetUnrealizedProfitLoss(PerformanceUnit.Currency, Close[0]);
                    hwm = Math.Max(hwm, liq + best - atClose);
                    return;
                }
            }
            hwm = Math.Max(hwm, StartBalance + StartProfit + CumProfit + best);
        }

        double Profit()
        {
            if (State == State.Realtime && UseAccountBalanceLive && Account != null)
            {
                double liq = Account.Get(AccountItem.NetLiquidation, Currency.UsDollar);
                if (liq > 0) return liq - StartBalance;
            }
            return StartProfit + CumProfit;
        }

        // the day's gate, from the account at the day's start: at least StartAt $ in profit and not near the floor (the
        // floor trails the highest day-start balance by TrailingDrawdown and stops at StartBalance, as MnqCleanBand's)
        void Gate()
        {
            double prof = Profit();
            double bal = StartBalance + prof;
            if (double.IsNaN(hwm) || (State == State.Realtime && !hwmLive))
            {
                hwm = Math.Max(StartBalance, HighestBalance);
                hwmLive = State == State.Realtime;
            }
            hwm = Math.Max(hwm, bal);
            cushion = bal - Math.Min(hwm - TrailingDrawdown, StartBalance);
            guarded = CushionGuard > 0 && cushion < CushionGuard;
            allowed = prof >= StartAt && !guarded;
        }

        void NewDay(DateTime date)
        {
            if (rth != null && rth.Bars >= 76)
                hist.Add(rth);  // only complete regular sessions count, as research/zoo's days
            if (hist.Count > 40) hist.RemoveAt(0);
            rth = new Rth();
            day = date;
            onHigh = double.MinValue; onLow = double.MaxValue; onBars = 0;
            open0 = double.NaN; bias = 0; candles = 0; cBars = 0; cStart = -1;
            tradedToday = false;
            halfDay = false;
            fomcToday = FomcSkip && fomcSet != null && fomcSet.Contains(date.Date);
            atr = double.NaN;
            if (hist.Count >= 16)
            {
                double sum = 0;
                for (int j = hist.Count - 15; j < hist.Count; j++)
                    sum += Math.Max(hist[j].H, hist[j - 1].C) - Math.Min(hist[j].L, hist[j - 1].C);
                atr = sum / 15;
            }
            Gate();
        }

        // docs 178: only a 5-minute MNQ chart; anything else trades nothing and says so
        string WrongSetup()
        {
            if (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 5)
                return "WRONG CHART: use a 5-minute MNQ chart (this one is " + BarsPeriod.Value + " " + BarsPeriod.BarsPeriodType + ") - no trades";
            string root = (Instrument.FullName ?? "").Trim().Split(' ')[0].ToUpperInvariant();
            if (root != "MNQ")
                return "WRONG INSTRUMENT: MnqOvernightOrb trades MNQ only (this chart is " + Instrument.FullName + ") - no trades";
            return null;
        }

        bool wrongSaid;

        protected override void OnBarUpdate()
        {
            string wrong = WrongSetup();
            if (wrong != null)
            {
                if (!wrongSaid) { Print("Overnight ORB: " + wrong); wrongSaid = true; }
                if (State == State.Realtime || CurrentBar >= Bars.Count - 2)
                    Draw.TextFixed(this, "orb_dash", "MNQ Overnight ORB | " + wrong, TextPosition.TopRight);
                return;
            }
            if (!halted)
                Bar();
            TrackIntradayPeak();
            CheckNoStop(true);
            if (State == State.Realtime || CurrentBar >= Bars.Count - 2)
                Draw.TextFixed(this, "orb_dash", "MNQ Overnight ORB | " + status + " | " + Contracts + " MNQ | today $" +
                               (CumProfit - dayCumStart).ToString("F0", CultureInfo.InvariantCulture), TextPosition.TopRight);
        }

        double dayCumStart;

        void Bar()
        {
            DateTime t = ToNy(Time[0]).AddMinutes(-5);  // the bar's start, New York
            DateTime tday = t.AddHours(6).Date;         // the trading day: 18:00 the evening before to 17:00
            int mm = t.Hour * 60 + t.Minute;
            if (rth == null || tday != day)
            {
                NewDay(tday);
                dayCumStart = CumProfit;
            }
            RetryExit();
            if (entryPart && entryOrder != null)
            {
                Print(Time[0] + "  Overnight ORB: cancelling the entry's unfilled rest (" + entryOrder.Name + ")");
                CancelOrder(entryOrder);
                entryPart = false;
            }

            int mp = Position.MarketPosition == MarketPosition.Long ? 1 : Position.MarketPosition == MarketPosition.Short ? -1 : 0;
            if (mp == 0)
            {
                pos = 0;
                exiting = false;
            }
            else if (pos == 0 && !exiting)  // the strategy's own position, however late its fill was reported (docs 217)
            {
                pos = mp;
                posDay = day;
            }
            if (pos != 0 && !exiting && posDay != day)  // the session ended before the exit: out now
                Exit("Session end");
            else if (pos != 0 && !exiting && mm + 5 >= FlatBy(Time[0]) && mm < 1020)
                Exit("Time exit");
            // the bar still counts for the ranges, the candles and the ADX below

            if (mm >= 1080 || mm < 570)  // the overnight session
            {
                onHigh = Math.Max(onHigh, High[0]);
                onLow = Math.Min(onLow, Low[0]);
                onBars++;
                return;
            }
            if (mm >= 960)
                return;
            // the regular session
            rth.Bars++;
            rth.H = Math.Max(rth.H, High[0]);
            rth.L = Math.Min(rth.L, Low[0]);
            rth.C = Close[0];
            if (mm == 570)
            {
                // docs 217: a session ending before 16:00 (a holiday's early close) is not a research day (harness.rth5
                // keeps sessions of 76+ bars): no trade, and its candles stay out of the ADX
                halfDay = FlatBy(Time[0]) < ExitAt + 5;
                open0 = Open[0];
                bias = 0;
                if (onBars >= 12 && onHigh > onLow)
                {
                    double p = (open0 - onLow) / (onHigh - onLow);
                    bias = p >= 2.0 / 3 ? 1 : p <= 1.0 / 3 ? -1 : 0;
                }
            }
            // the 15-minute candle: three bars from :00 / :15 / :30 / :45
            if ((mm - 570) % 15 == 0)
            {
                cStart = mm; cBars = 1; cH = High[0]; cL = Low[0];
            }
            else if (cStart >= 0 && mm == cStart + 5 * cBars)
            {
                cBars++; cH = Math.Max(cH, High[0]); cL = Math.Min(cL, Low[0]);
            }
            else
                cStart = -1;
            if (cStart < 0 || cBars != 3)
                return;
            int end = cStart + 15;
            int j = candles++;
            cStart = -1;
            if (halfDay)
            {
                status = "early close today: no trade";
                return;
            }
            adx.Add(cH, cL, Close[0]);
            if (j == 0)
            {
                orHigh = cH; orLow = cL;
                return;
            }
            if (tradedToday || mp != 0 || exiting || end > LastSignalAt)
                return;
            // the day's first break (the rule takes only the first): it counts even when the day's gate keeps the trade
            // out, so the replayed history after a restart or reconnect never takes a second one (docs 217)
            bool signal = bias != 0 && !double.IsNaN(atr) && bias * (Close[0] - (bias > 0 ? orHigh : orLow)) > 0 && adx.Value > AdxMin;
            bool ready = Ready();  // also the dashboard's reason
            if (!signal)
                return;
            tradedToday = true;
            if (!ready || !PlaceOrders)
                return;
            double r = Math.Min(K * atr, MaxStop);
            double stop = Instrument.MasterInstrument.RoundToTickSize(Close[0] - bias * r);
            double target = Instrument.MasterInstrument.RoundToTickSize(Close[0] + bias * TargetX * r);
            string name = bias > 0 ? "OrbLong" : "OrbShort";
            SetStopLoss(name, CalculationMode.Price, stop, false);
            SetProfitTarget(name, CalculationMode.Price, target);
            if (bias > 0) EnterLong(Contracts, name); else EnterShort(Contracts, name);
            status = "IN A TRADE: " + (bias > 0 ? "long" : "short") + ", stop " + stop.ToString("F2", CultureInfo.InvariantCulture) +
                     ", target " + target.ToString("F2", CultureInfo.InvariantCulture);
            Print(Time[0] + "  Overnight ORB: " + (bias > 0 ? "long " : "short ") + Contracts + " MNQ at the break of the 09:30-09:45 range, stop " +
                  stop.ToString("F2", CultureInfo.InvariantCulture) + ", target " + target.ToString("F2", CultureInfo.InvariantCulture));
        }

        // the day's conditions, with the dashboard's reason when it is not a trading day
        bool Ready()
        {
            if (fomcToday) { status = "FOMC day (14:00 Fed statement): no trade today"; return false; }
            if (guarded) { status = "CUSHION GUARD: $" + cushion.ToString("F0", CultureInfo.InvariantCulture) + " above the floor - no trade today"; return false; }
            if (!allowed) { status = "WAITING: trades from +$" + StartAt.ToString("F0", CultureInfo.InvariantCulture) + " account profit"; return false; }
            if (double.IsNaN(atr)) { status = "NOT READY: " + hist.Count + " complete sessions, needs 16 (load 30 days)"; return false; }
            if (onBars < 12) { status = "NO OVERNIGHT BARS: use the ETH trading hours (CME US Index Futures ETH)"; return false; }
            if (bias == 0) { status = "no bias today (09:30 open in the middle of the overnight range)"; return false; }
            status = "OK: " + (bias > 0 ? "longs" : "shorts") + " only today, waiting for the break";
            return true;
        }

        void Exit(string why)
        {
            int d = Position.MarketPosition == MarketPosition.Long ? 1 : Position.MarketPosition == MarketPosition.Short ? -1 : pos;
            exitRefused = false;
            exitBar = CurrentBar;
            if (d > 0) ExitLong(why, "OrbLong"); else ExitShort(why, "OrbShort");
            exiting = true;
            pos = 0;
            status = "out (" + why + ")";
        }

        void RetryExit()
        {
            int mp = Position.MarketPosition == MarketPosition.Long ? 1 : Position.MarketPosition == MarketPosition.Short ? -1 : 0;
            if (!exiting || mp == 0 || (!exitRefused && CurrentBar <= exitBar))
                return;
            Print(Time[0] + "  Overnight ORB: the exit was not filled - sending it again (" + (mp > 0 ? "long" : "short") + ")");
            exitRefused = false;
            exitBar = CurrentBar;
            if (mp > 0) ExitLong("Exit retry", "OrbLong"); else ExitShort("Exit retry", "OrbShort");
        }

        // a position must never be without its stop: if the broker cancels or rejects it, out at market
        protected override void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled,
                                              double averageFillPrice, OrderState orderState, DateTime time, ErrorCode error,
                                              string comment)
        {
            if (order == null)
                return;
            string nm = order.Name;
            if (nm == "OrbLong" || nm == "OrbShort")
            {
                if (orderState == OrderState.PartFilled) { entryOrder = order; entryPart = true; }
                else if (orderState == OrderState.Working || orderState == OrderState.Accepted) entryOrder = order;
                else if (orderState == OrderState.Filled || orderState == OrderState.Cancelled || orderState == OrderState.Rejected)
                {
                    if (entryOrder == null || entryOrder == order) { entryOrder = null; entryPart = false; }
                }
                return;
            }
            if (nm != "Stop loss" && nm != "Profit target")
            {
                if (orderState == OrderState.Rejected && Position.MarketPosition != MarketPosition.Flat)
                {
                    exitRefused = true;
                    Print(time + "  Overnight ORB: the exit (" + nm + ") was refused (" + comment + ") - it is sent again on the next bar");
                }
                return;
            }
            if (nm != "Stop loss")
                return;
            if (orderState == OrderState.Accepted || orderState == OrderState.Working || orderState == OrderState.Filled)
            {
                stopGone = false;
                return;
            }
            if (orderState != OrderState.Cancelled && orderState != OrderState.Rejected)
                return;
            if (Position.MarketPosition == MarketPosition.Flat || exiting)
                return;
            stopGone = true;
            stopGoneUtc = DateTime.UtcNow;
            Print(time + "  Overnight ORB: the stop was " + orderState + " (" + comment + ") with the position open");
        }

        protected override void OnMarketData(NinjaTrader.Data.MarketDataEventArgs marketDataUpdate)
        {
            if (State == State.Realtime)
                CheckNoStop(false);
        }

        void CheckNoStop(bool atClose)
        {
            if (!stopGone)
                return;
            if (Position.MarketPosition == MarketPosition.Flat || exiting)
            {
                stopGone = false;
                return;
            }
            if (!atClose && (DateTime.UtcNow - stopGoneUtc).TotalSeconds < 2.0)
                return;
            stopGone = false;
            // docs 217: the account flat while the strategy still holds its trade: the account was flattened outside it
            // (Flatten, the prop firm): a market exit now would open a new position with no stop; stop sending orders
            if (State == State.Realtime && PositionAccount != null && PositionAccount.MarketPosition == MarketPosition.Flat)
            {
                halted = true;
                status = "STOPPED: the account was flattened outside the strategy - check Positions, then disable and re-enable it";
                Print(Time[0] + "  Overnight ORB: the stop is gone and the account is flat (flattened outside the strategy) - " +
                      "no exit sent, no more orders until the strategy is disabled and enabled again");
                return;
            }
            Print(Time[0] + "  Overnight ORB: no stop on the open position - closing it at market");
            Exit("No stop");
        }

        #region Properties
        [NinjaScriptProperty]
        [Range(0.05, 2)]
        [Display(Name = "Stop: this many 15-session average true ranges", Order = 1, GroupName = "1. Entry")]
        public double K { get; set; }

        [NinjaScriptProperty]
        [Range(10, 1000)]
        [Display(Name = "Stop: at most this many points (100 = $200 a MNQ)", Order = 2, GroupName = "1. Entry")]
        public double MaxStop { get; set; }

        [NinjaScriptProperty]
        [Range(0.5, 10)]
        [Display(Name = "Target: this many times the stop", Order = 3, GroupName = "1. Entry")]
        public double TargetX { get; set; }

        [NinjaScriptProperty]
        [Range(0, 100)]
        [Display(Name = "ADX(14) on 15-minute candles above", Order = 4, GroupName = "1. Entry")]
        public double AdxMin { get; set; }

        [NinjaScriptProperty]
        [Range(600, 955)]
        [Display(Name = "Latest signal candle end (minutes from midnight New York; 915 = 15:15)", Order = 5, GroupName = "1. Entry")]
        public int LastSignalAt { get; set; }

        [NinjaScriptProperty]
        [Range(600, 955)]
        [Display(Name = "Out at this bar's close (minutes from midnight New York; 925 = the 15:25 bar)", Order = 6, GroupName = "1. Entry")]
        public int ExitAt { get; set; }

        [NinjaScriptProperty]
        [Range(1, 3)]
        [Display(Name = "Contracts (fixed)", Order = 1, GroupName = "2. Size")]
        public int Contracts { get; set; }

        [NinjaScriptProperty]
        [Range(0, 100000)]
        [Display(Name = "Trade only once the account is this $ in profit", Order = 2, GroupName = "2. Size")]
        public double StartAt { get; set; }

        [NinjaScriptProperty]
        [Range(0, 10000000)]
        [Display(Name = "Account start balance $", Order = 1, GroupName = "3. Account")]
        public double StartBalance { get; set; }

        [NinjaScriptProperty]
        [Range(-100000, 1000000)]
        [Display(Name = "Profit already made at the start $ (backtests)", Order = 2, GroupName = "3. Account")]
        public double StartProfit { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Live: the profit from the account's balance", Order = 3, GroupName = "3. Account")]
        public bool UseAccountBalanceLive { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Place orders", Order = 4, GroupName = "3. Account")]
        public bool PlaceOrders { get; set; }

        [NinjaScriptProperty]
        [Range(0, 10000)]
        [Display(Name = "Cushion guard: no trade below this $ above the floor (0 = off)", Order = 1, GroupName = "4. Cushion guard")]
        public double CushionGuard { get; set; }

        [NinjaScriptProperty]
        [Range(100, 100000)]
        [Display(Name = "The account's trailing drawdown $", Order = 2, GroupName = "4. Cushion guard")]
        public double TrailingDrawdown { get; set; }

        [NinjaScriptProperty]
        [Range(0, 10000000)]
        [Display(Name = "Highest end-of-day balance so far $ (from the prop firm's dashboard; 0 = the start balance)", Order = 3, GroupName = "4. Cushion guard")]
        public double HighestBalance { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "The drawdown trails intraday, open profit included (Take Profit Trader Classic PRO; then the highest balance above is the highest including open profit)", Order = 4, GroupName = "4. Cushion guard")]
        public bool IntradayTrailing { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "FOMC days (the 14:00 Fed statement): no trade", Order = 1, GroupName = "5. News")]
        public bool FomcSkip { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "FOMC statement days (yyyy-MM-dd, comma-separated)", Order = 2, GroupName = "5. News")]
        public string FomcDates { get; set; }
        #endregion
    }
}
