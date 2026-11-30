// A stand-in for the parts of NinjaTrader 8's API that Strategies/MnqMesLeadPair.cs uses: two instruments (the chart's
// and one AddDataSeries), managed market entries and exits per instrument, order and execution callbacks. Separate
// from tests/Sim/NinjaTraderStubs.cs (the single-instrument stand-in the other strategies use, unchanged). The names
// and signatures follow NinjaTrader's documentation; this is not NinjaTrader and proves nothing about it beyond "the
// strategy's own logic is right".
//
// Fill model: a market order sent during a bar's update fills at that instrument's next bar's open, plus
// SlippageTicks ticks against it (0 by default). Bars of both instruments are processed by time stamp (bar END times
// in the platform's time zone); on a shared time stamp the chart's series (0) updates first, as NinjaTrader does.
// Test hooks: SimRejectEntries / SimIgnoreEntries = "bip@yyyy-MM-dd,...": entries for that series on that New York
// date are rejected / stay working without filling.
using System;
using System.Collections.Generic;
using System.Globalization;

namespace NinjaTrader.Core
{
    public class GeneralOptions { public TimeZoneInfo TimeZoneInfo = TimeZoneInfo.FindSystemTimeZoneById("America/New_York"); }
    public static class Globals { public static GeneralOptions GeneralOptions = new GeneralOptions(); }
}

namespace NinjaTrader.Cbi
{
    public enum MarketPosition { Flat, Long, Short }
    public enum PerformanceUnit { Currency, Points, Ticks }
    public enum OrderState { Initialized, Submitted, Accepted, Working, PartFilled, Filled, CancelPending, Cancelled, Rejected }
    public enum OrderAction { Buy, Sell, SellShort, BuyToCover }
    public enum ErrorCode { NoError, OrderRejected }

    public class Account { public string Name = "Sim101"; }

    public class MasterInstrument
    {
        public double PointValue = 2.0, TickSize = 0.25;
        public double RoundToTickSize(double price) { return Math.Round(price / TickSize) * TickSize; }
    }

    public class Instrument
    {
        public MasterInstrument MasterInstrument = new MasterInstrument();
        public string FullName = "MNQ 12-26";
    }

    public class Order
    {
        public string Name, OrderId, FromEntrySignal = "";
        public OrderState OrderState;
        public OrderAction OrderAction;
        public int Quantity, Filled;
        public double AverageFillPrice;
        public Instrument Instrument;
        internal int Bip;
        internal bool Ignore;
    }

    public class Execution { public Order Order; public double Price; public int Quantity; public DateTime Time; public string Name; }

    public class Position
    {
        public MarketPosition MarketPosition;
        public int Quantity;
        public double AveragePrice;
        public Instrument Instrument;
        public double GetUnrealizedProfitLoss(PerformanceUnit unit, double price)
        {
            if (MarketPosition == MarketPosition.Flat) return 0;
            int dir = MarketPosition == MarketPosition.Long ? 1 : -1;
            double pts = dir * (price - AveragePrice) * Quantity;
            return unit == PerformanceUnit.Currency ? pts * Instrument.MasterInstrument.PointValue : pts;
        }
    }
}

namespace NinjaTrader.Data
{
    public enum BarsPeriodType { Tick, Second, Minute, Day }
    public class BarsPeriod { public BarsPeriodType BarsPeriodType = BarsPeriodType.Minute; public int Value = 5; }
}

namespace NinjaTrader.NinjaScript
{
    public enum State { SetDefaults, Configure, DataLoaded, Historical, Transition, Realtime, Terminated }
    public enum Calculate { OnBarClose, OnEachTick, OnPriceChange }
    public enum EntryHandling { AllEntries, UniqueEntries }

    [AttributeUsage(AttributeTargets.Property)]
    public class NinjaScriptPropertyAttribute : Attribute { }

    public class Series<T>
    {
        internal readonly List<T> Data = new List<T>();
        public T this[int barsAgo] { get { return Data[Data.Count - 1 - barsAgo]; } }
        public int Count { get { return Data.Count; } }
    }
}

namespace NinjaTrader.NinjaScript.Strategies
{
    using NinjaTrader.Cbi;
    using NinjaTrader.Data;

    public class SimTrade
    {
        public int Bip, Direction, Qty;
        public DateTime EntryTime, ExitTime;  // New York, the fill bar's START (a fill at that bar's open)
        public double Entry, Exit;
        public string EntryName, ExitName;
    }

    public class Strategy
    {
        public string Name, Description;
        public State State;
        public Calculate Calculate;
        public int EntriesPerDirection = 1, BarsRequiredToTrade, BarsInProgress;
        public EntryHandling EntryHandling;
        public bool IsExitOnSessionCloseStrategy;
        public int ExitOnSessionCloseSeconds;
        public BarsPeriod BarsPeriod = new BarsPeriod();
        public Account Account = new Account();
        public Instrument Instrument { get { return Instruments[0]; } }
        public Position Position { get { return Positions[0]; } }
        public Instrument[] Instruments = new Instrument[0];
        public Position[] Positions = new Position[0];
        public Series<double>[] Opens = new Series<double>[0], Highs = new Series<double>[0], Lows = new Series<double>[0],
                                Closes = new Series<double>[0];
        public Series<DateTime>[] Times = new Series<DateTime>[0];
        public int[] CurrentBars = new int[0];
        public readonly List<string> Printed = new List<string>();
        public readonly List<string> OrderLog = new List<string>();
        public readonly List<SimTrade> SimTrades = new List<SimTrade>();
        public int SlippageTicks;
        public int SimSlippageTicks { get { return SlippageTicks; } set { SlippageTicks = value; } }
        public string SimAccountName { get { return Account.Name; } set { Account.Name = value; } }
        public string SimRejectEntries { get; set; }
        public string SimIgnoreEntries { get; set; }

        readonly List<string> added = new List<string>();
        readonly List<Order> pending = new List<Order>();
        readonly Dictionary<int, SimTrade> openTrades = new Dictionary<int, SimTrade>();
        int ids;
        DateTime nowNy;

        public void Print(object o) { Printed.Add(o == null ? "" : o.ToString()); }
        public void AddDataSeries(string instrumentName, BarsPeriodType periodType, int period) { added.Add(instrumentName); }

        protected virtual void OnStateChange() { }
        protected virtual void OnBarUpdate() { }
        protected virtual void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled,
            double averageFillPrice, OrderState orderState, DateTime time, ErrorCode error, string comment) { }
        protected virtual void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity,
            MarketPosition marketPosition, string orderId, DateTime time) { }

        static bool Listed(string spec, int bip, DateTime ny)
        {
            if (string.IsNullOrEmpty(spec)) return false;
            string key = bip.ToString(CultureInfo.InvariantCulture) + "@" + ny.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
            return Array.IndexOf(spec.Split(','), key) >= 0;
        }

        Order Submit(int bip, OrderAction action, int qty, string name, string from)
        {
            Order o = new Order { Name = name, OrderId = (++ids).ToString(CultureInfo.InvariantCulture), OrderAction = action,
                                  Quantity = qty, Instrument = Instruments[bip], Bip = bip, FromEntrySignal = from ?? "" };
            bool entry = action == OrderAction.Buy && from == null || action == OrderAction.SellShort;
            OrderLog.Add(string.Join(",", nowNy.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture), bip, action, qty, name));
            if (entry && Listed(SimRejectEntries, bip, nowNy))
            {
                o.OrderState = OrderState.Rejected;
                OnOrderUpdate(o, 0, 0, qty, 0, 0, OrderState.Rejected, nowNy, ErrorCode.OrderRejected, "stand-in: rejected");
                return o;
            }
            o.Ignore = entry && Listed(SimIgnoreEntries, bip, nowNy);
            o.OrderState = OrderState.Working;
            pending.Add(o);
            OnOrderUpdate(o, 0, 0, qty, 0, 0, OrderState.Working, nowNy, ErrorCode.NoError, "");
            return o;
        }

        public Order EnterLong(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, string signalName)
        { return Submit(barsInProgressIndex, OrderAction.Buy, quantity, signalName, null); }
        public Order EnterShort(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, string signalName)
        { return Submit(barsInProgressIndex, OrderAction.SellShort, quantity, signalName, null); }
        public Order ExitLong(int barsInProgressIndex, int quantity, string signalName, string fromEntrySignal)
        {
            Position p = Positions[barsInProgressIndex];
            if (p.MarketPosition != MarketPosition.Long) return null;
            return Submit(barsInProgressIndex, OrderAction.Sell, Math.Min(quantity, p.Quantity), signalName, fromEntrySignal);
        }
        public Order ExitShort(int barsInProgressIndex, int quantity, string signalName, string fromEntrySignal)
        {
            Position p = Positions[barsInProgressIndex];
            if (p.MarketPosition != MarketPosition.Short) return null;
            return Submit(barsInProgressIndex, OrderAction.BuyToCover, Math.Min(quantity, p.Quantity), signalName, fromEntrySignal);
        }
        public void CancelOrder(Order order)
        {
            if (order == null || !pending.Remove(order)) return;
            order.OrderState = OrderState.Cancelled;
            OrderLog.Add(string.Join(",", nowNy.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture), order.Bip, "Cancel", order.Quantity, order.Name));
            OnOrderUpdate(order, 0, 0, order.Quantity, 0, 0, OrderState.Cancelled, nowNy, ErrorCode.NoError, "");
        }

        void Fill(Order o, double open, DateTime startNy)
        {
            Position p = Positions[o.Bip];
            double tick = Instruments[o.Bip].MasterInstrument.TickSize;
            bool buy = o.OrderAction == OrderAction.Buy || o.OrderAction == OrderAction.BuyToCover;
            double px = open + (buy ? 1 : -1) * SlippageTicks * tick;
            o.OrderState = OrderState.Filled;
            o.Filled = o.Quantity;
            o.AverageFillPrice = px;
            if (p.MarketPosition == MarketPosition.Flat)
            {
                p.MarketPosition = buy ? MarketPosition.Long : MarketPosition.Short;
                p.Quantity = o.Quantity;
                p.AveragePrice = px;
                openTrades[o.Bip] = new SimTrade { Bip = o.Bip, Direction = buy ? 1 : -1, Qty = o.Quantity, EntryTime = startNy, Entry = px, EntryName = o.Name };
            }
            else
            {
                p.Quantity -= o.Quantity;
                if (p.Quantity <= 0)
                {
                    p.MarketPosition = MarketPosition.Flat;
                    p.Quantity = 0;
                    SimTrade t = openTrades[o.Bip];
                    t.ExitTime = startNy;
                    t.Exit = px;
                    t.ExitName = o.Name;
                    SimTrades.Add(t);
                    openTrades.Remove(o.Bip);
                }
            }
            OnOrderUpdate(o, 0, 0, o.Quantity, o.Quantity, px, OrderState.Filled, startNy, ErrorCode.NoError, "");
            OnExecutionUpdate(new Execution { Order = o, Price = px, Quantity = o.Quantity, Time = startNy, Name = o.Name },
                              o.OrderId, px, o.Quantity, p.MarketPosition, o.OrderId, startNy);
        }

        // series[i] = (bar END times in the platform's zone, open, high, low, close); instrument names / tick / point value
        public void Run(IList<DateTime>[] t, IList<double>[] o, IList<double>[] h, IList<double>[] l, IList<double>[] c,
                        Instrument[] instruments, Action<Strategy> configure)
        {
            State = State.SetDefaults; OnStateChange();
            configure(this);
            State = State.Configure; OnStateChange();
            int n = t.Length;
            Instruments = instruments;
            Positions = new Position[n];
            Opens = new Series<double>[n]; Highs = new Series<double>[n]; Lows = new Series<double>[n]; Closes = new Series<double>[n];
            Times = new Series<DateTime>[n];
            CurrentBars = new int[n];
            for (int i = 0; i < n; i++)
            {
                Positions[i] = new Position { Instrument = instruments[i] };
                Opens[i] = new Series<double>(); Highs[i] = new Series<double>(); Lows[i] = new Series<double>();
                Closes[i] = new Series<double>(); Times[i] = new Series<DateTime>();
                CurrentBars[i] = -1;
            }
            State = State.DataLoaded; OnStateChange();
            State = State.Historical; OnStateChange();
            TimeZoneInfo ny = TimeZoneInfo.FindSystemTimeZoneById("America/New_York");
            int[] k = new int[n];
            while (true)
            {
                DateTime next = DateTime.MaxValue;
                for (int i = 0; i < n; i++) if (k[i] < t[i].Count && t[i][k[i]] < next) next = t[i][k[i]];
                if (next == DateTime.MaxValue) break;
                for (int i = 0; i < n; i++)  // the opens first: pending market orders fill there
                {
                    if (k[i] >= t[i].Count || t[i][k[i]] != next) continue;
                    DateTime startNy = TimeZoneInfo.ConvertTime(next, Core.Globals.GeneralOptions.TimeZoneInfo, ny).AddMinutes(-BarsPeriod.Value);
                    nowNy = startNy;
                    foreach (Order po in pending.ToArray())
                        if (po.Bip == i && !po.Ignore) { pending.Remove(po); Fill(po, o[i][k[i]], startNy); }
                }
                for (int i = 0; i < n; i++)
                {
                    if (k[i] >= t[i].Count || t[i][k[i]] != next) continue;
                    Opens[i].Data.Add(o[i][k[i]]); Highs[i].Data.Add(h[i][k[i]]); Lows[i].Data.Add(l[i][k[i]]);
                    Closes[i].Data.Add(c[i][k[i]]); Times[i].Data.Add(next);
                    CurrentBars[i]++;
                    k[i]++;
                    nowNy = TimeZoneInfo.ConvertTime(next, Core.Globals.GeneralOptions.TimeZoneInfo, ny);
                    BarsInProgress = i;
                    OnBarUpdate();
                }
            }
            State = State.Terminated; OnStateChange();
        }
    }
}
