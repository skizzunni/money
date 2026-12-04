// MNQ / MES lead pair: Nasdaq's lead over the S&P since the open, followed (docs/STRATEGY_SEARCH.md, 201). SIM ONLY:
// a forward test of a research candidate, NOT a strategy for a funded account (it refuses orders on any account whose
// name does not start with "Sim" while SimOnly is on, the default).
// RESULT (docs 210, 2026-12-04): on 14 years of index data the edge is real (PF 1.04-1.31 in 2011-2019) but small and
// fat-tailed; beside MnqCleanBand it loses 50K accounts or adds nothing. Not for a funded account; a research file.
//
// The chart: MNQ, 5-minute bars, the CME US Index Futures ETH template (New York times below; the chart's own time
// zone is converted). The strategy adds MES (MesInstrument, default "MES 12-26") on the same bar period.
//   * Each session (09:30-16:00 New York), each instrument's 09:30 bar open; at each check (the bars ending 10:00,
//     10:30, ... 14:00) the spread = ln(MNQ close / MNQ open) - ln(MES close / MES open), MNQ's lead over MES.
//   * Sigma at a check: the mean |spread| at that same check over the last Lookback (14) complete sessions (both
//     instruments with the same 09:30-16:00 bars, at least 76 of them); none until there are Lookback of them.
//   * |spread| >= K x sigma (K 2.0) and no pair yet today: buy MnqQty MNQ and sell MesQty MES when MNQ leads (spread
//     > 0), the other way when it lags; market orders at that bar's close (filled at the next open). One pair a day.
//   * Out at market at the close of the bar ending 15:55 (filled at the 15:55 open): flat by 15:55.
// research/zoo/nq_es_spread.py run(..., "follow", k, "none", exit_open=True) is the same rule in Python and
// tests/test_ninjatrader_pair.py holds the two to trade-for-trade agreement on the stand-in (ninjatrader/tests/PairSim).
// The research sized the MES leg to the same dollars (fractional: about 1.7 MES per MNQ) and left at the 15:55 bar's
// close; here the legs are whole contracts and the exit is the 15:55 open.
//
// Safety, NOT in the research (all on by default):
//   * SimOnly: no orders unless the account's name starts with "Sim" (a message is printed once a day instead);
//   * EmergencyStop: both legs out at market once the pair's open P/L at a bar's close is -EmergencyStop $ or worse
//     (0: off);
//   * one leg only: if one entry is rejected or has not filled by the next bar's close while the other filled, the
//     working one is cancelled and the filled one closed at market;
//   * no new pair after the 14:00 check; flat by 15:55 always (a pair still open on a later bar is closed at once).
#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class MnqMesLeadPair : Strategy
    {
        const string NqEntry = "PairNQ", EsEntry = "PairES";
        static readonly TimeZoneInfo NewYork = FindNewYork();

        static TimeZoneInfo FindNewYork()
        {
            try { return TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time"); }
            catch (TimeZoneNotFoundException) { return TimeZoneInfo.FindSystemTimeZoneById("America/New_York"); }
        }

        class Session
        {
            public DateTime Date;
            public double NqOpen = double.NaN, EsOpen = double.NaN;
            public readonly HashSet<int> NqBars = new HashSet<int>(), EsBars = new HashSet<int>();  // bar end minutes, 09:35-16:00
            public readonly Dictionary<int, double> Spread = new Dictionary<int, double>();         // check end minute -> spread
            public bool Done;      // a pair was entered (or refused) today
            public bool Refused;   // SimOnly refused today's pair (the message is printed once)
        }

        Session today;
        readonly List<Session> history = new List<Session>();  // complete sessions, oldest first
        DateTime lastProcessed = DateTime.MinValue;
        Order nqOrder, esOrder;
        bool pairOpen, exiting;
        int entryBarNq = -1;  // the chart bar the entries were sent on

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "MnqMesLeadPair";
                Description = "MNQ / MES lead pair (docs 201), sim-only forward test";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                IsExitOnSessionCloseStrategy = false;
                BarsRequiredToTrade = 0;
                K = 2.0;
                Lookback = 14;
                MnqQty = 2;  // 2 MNQ / 3 MES: close to the same dollars at Nov 2026 prices (MNQ ~$54k, MES ~$34k a contract)
                MesQty = 3;
                MesInstrument = "MES 12-26";
                SimOnly = true;
                EmergencyStop = 1000.0;  // fired on 9 of 215 real 2020-24 pairs at $600 and 1 / 2 contracts, costing ~$1.2k gross
            }
            else if (State == State.Configure)
            {
                AddDataSeries(MesInstrument, BarsPeriodType.Minute, BarsPeriod.Value);
            }
        }

        DateTime Ny(DateTime barEnd)
        {
            TimeZoneInfo platform = NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo ?? TimeZoneInfo.Local;
            return TimeZoneInfo.ConvertTime(DateTime.SpecifyKind(barEnd, DateTimeKind.Unspecified), platform, NewYork);
        }

        void Roll(DateTime date)
        {
            if (today != null && today.Date == date) return;
            if (today != null && today.NqBars.Count >= 76 && today.NqBars.SetEquals(today.EsBars)
                && !double.IsNaN(today.NqOpen) && !double.IsNaN(today.EsOpen))
            {
                history.Add(today);
                if (history.Count > Lookback) history.RemoveAt(0);
            }
            today = new Session { Date = date };
        }

        protected override void OnBarUpdate()
        {
            if (BarsInProgress > 1 || CurrentBars[BarsInProgress] < 0) return;
            // this series' bar: the session's bookkeeping
            DateTime ny = Ny(Times[BarsInProgress][0]);
            int end = ny.Hour * 60 + ny.Minute, start = end - BarsPeriod.Value;
            if (start >= 570 && start < 960)
            {
                Roll(ny.Date);
                if (BarsInProgress == 0) today.NqBars.Add(end); else today.EsBars.Add(end);
                if (start == 570)
                {
                    if (BarsInProgress == 0) today.NqOpen = Opens[0][0]; else today.EsOpen = Opens[1][0];
                }
            }
            // both series at the same time stamp: the pair's logic, once
            if (CurrentBars[0] < 0 || CurrentBars[1] < 0 || Times[0][0] != Times[1][0] || Times[0][0] == lastProcessed) return;
            lastProcessed = Times[0][0];
            OnBothBars(ny.Date, end, start);
        }

        void OnBothBars(DateTime date, int end, int start)
        {
            bool inSession = today != null && today.Date == date && start >= 570 && start < 960;
            bool nqIn = Positions[0].MarketPosition != MarketPosition.Flat, esIn = Positions[1].MarketPosition != MarketPosition.Flat;
            bool check = inSession && end >= 600 && end <= 840 && (end - 600) % 30 == 0
                         && !double.IsNaN(today.NqOpen) && !double.IsNaN(today.EsOpen);
            double spread = double.NaN;
            if (check)  // kept for the average whatever happens below
            {
                spread = Math.Log(Closes[0][0] / today.NqOpen) - Math.Log(Closes[1][0] / today.EsOpen);
                today.Spread[end] = spread;
            }
            if (!nqIn && !esIn && !Working(nqOrder) && !Working(esOrder))  // nothing open or working: no pair
            {
                pairOpen = false;
                exiting = false;
            }

            // one leg only: the other rejected, or not filled by the bar after the entries
            if (pairOpen && !exiting && (nqIn != esIn) && CurrentBars[0] > entryBarNq)
            {
                Print(string.Format(CultureInfo.InvariantCulture, "{0} MnqMesLeadPair: one leg only (MNQ {1}, MES {2}): closing it",
                                    date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture), Positions[0].MarketPosition, Positions[1].MarketPosition));
                CloseAll("One leg");
                return;
            }
            // flat by 15:55, and never a pair carried into a later session
            if ((nqIn || esIn) && !exiting && (!inSession || end >= 955 || (today != null && today.Date != date)))
            {
                CloseAll("15:55 exit");
                return;
            }
            if (!inSession) return;
            if ((nqIn && esIn) && !exiting && EmergencyStop > 0)
            {
                double pl = Positions[0].GetUnrealizedProfitLoss(PerformanceUnit.Currency, Closes[0][0])
                          + Positions[1].GetUnrealizedProfitLoss(PerformanceUnit.Currency, Closes[1][0]);
                if (pl <= -EmergencyStop)
                {
                    Print(string.Format(CultureInfo.InvariantCulture, "{0} MnqMesLeadPair: emergency stop, open P/L {1:F2}",
                                        date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture), pl));
                    CloseAll("Emergency");
                    return;
                }
            }
            // the checks: 10:00 to 14:00 every 30 minutes
            if (!check || today.Done || pairOpen || history.Count < Lookback) return;
            double sum = 0;
            int n = 0;
            foreach (Session s in history)
            {
                double v;
                if (s.Spread.TryGetValue(end, out v)) { sum += Math.Abs(v); n++; }
            }
            if (n < Lookback) return;
            double sigma = sum / n;
            if (sigma <= 0 || Math.Abs(spread) < K * sigma) return;
            if (SimOnly && (Account == null || Account.Name == null || !Account.Name.StartsWith("Sim", StringComparison.Ordinal)))
            {
                if (!today.Refused)
                    Print(string.Format(CultureInfo.InvariantCulture, "{0} MnqMesLeadPair: SIM ONLY, no orders on account {1} (set SimOnly off to trade it)",
                                        date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture), Account == null ? "?" : Account.Name));
                today.Refused = true;
                today.Done = true;
                return;
            }
            today.Done = true;
            pairOpen = true;
            exiting = false;
            entryBarNq = CurrentBars[0];
            if (spread > 0)
            {
                nqOrder = EnterLong(0, true, MnqQty, NqEntry);
                esOrder = EnterShort(1, true, MesQty, EsEntry);
            }
            else
            {
                nqOrder = EnterShort(0, true, MnqQty, NqEntry);
                esOrder = EnterLong(1, true, MesQty, EsEntry);
            }
        }

        static bool Working(Order o)
        {
            return o != null && (o.OrderState == OrderState.Working || o.OrderState == OrderState.Accepted
                                 || o.OrderState == OrderState.Submitted || o.OrderState == OrderState.PartFilled);
        }

        void CloseAll(string why)
        {
            exiting = true;
            if (Working(nqOrder)) CancelOrder(nqOrder);
            if (Working(esOrder)) CancelOrder(esOrder);
            if (Positions[0].MarketPosition == MarketPosition.Long) ExitLong(0, Positions[0].Quantity, why, NqEntry);
            if (Positions[0].MarketPosition == MarketPosition.Short) ExitShort(0, Positions[0].Quantity, why, NqEntry);
            if (Positions[1].MarketPosition == MarketPosition.Long) ExitLong(1, Positions[1].Quantity, why, EsEntry);
            if (Positions[1].MarketPosition == MarketPosition.Short) ExitShort(1, Positions[1].Quantity, why, EsEntry);
        }

        protected override void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled,
            double averageFillPrice, OrderState orderState, DateTime time, ErrorCode error, string comment)
        {
            if (orderState == OrderState.Rejected && (order == nqOrder || order == esOrder))
            {
                Print("MnqMesLeadPair: entry " + order.Name + " rejected: " + comment);
                if (Positions[0].MarketPosition != MarketPosition.Flat || Positions[1].MarketPosition != MarketPosition.Flat)
                    CloseAll("One leg");
            }
        }

        protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity,
            MarketPosition marketPosition, string orderId, DateTime time)
        {
            if (Positions[0].MarketPosition == MarketPosition.Flat && Positions[1].MarketPosition == MarketPosition.Flat
                && (exiting || execution.Order == null || (execution.Order != nqOrder && execution.Order != esOrder)))
            {
                pairOpen = false;
                exiting = false;
            }
            // the other leg rejected earlier: this fill is a lone leg
            if (execution.Order != null && (execution.Order == nqOrder || execution.Order == esOrder))
            {
                Order other = execution.Order == nqOrder ? esOrder : nqOrder;
                if (other != null && other.OrderState == OrderState.Rejected) CloseAll("One leg");
            }
        }

        #region Properties
        [NinjaScriptProperty]
        [Range(0.5, 5)]
        [Display(Name = "Lead at least K x its 14-session average", Order = 1, GroupName = "1. Signal")]
        public double K { get; set; }

        [NinjaScriptProperty]
        [Range(5, 60)]
        [Display(Name = "Sessions in the average", Order = 2, GroupName = "1. Signal")]
        public int Lookback { get; set; }

        [NinjaScriptProperty]
        [Range(1, 10)]
        [Display(Name = "MNQ contracts", Order = 1, GroupName = "2. Size")]
        public int MnqQty { get; set; }

        [NinjaScriptProperty]
        [Range(1, 20)]
        [Display(Name = "MES contracts", Order = 2, GroupName = "2. Size")]
        public int MesQty { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "MES instrument (the current contract)", Order = 3, GroupName = "2. Size")]
        public string MesInstrument { get; set; }

        [NinjaScriptProperty]
        [Display(Name = "Sim accounts only (forward test)", Order = 1, GroupName = "3. Safety")]
        public bool SimOnly { get; set; }

        [NinjaScriptProperty]
        [Range(0, 5000)]
        [Display(Name = "Emergency stop, pair open P/L $ (0: off)", Order = 2, GroupName = "3. Safety")]
        public double EmergencyStop { get; set; }
        #endregion
    }
}
