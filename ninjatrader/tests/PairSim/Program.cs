// Usage: PairSim <mnq.csv> <mes.csv> <minutes> [Property=value ...]
// Each csv: "yyyy-MM-dd HH:mm,open,high,low,close" per line, bar START in New York time (the stand-in stamps each bar
// with its end time in the platform's zone, London here, like NinjaTrader). Properties: any public property of the
// strategy or the stand-in (e.g. K=1.5, SimAccountName=Live1, SimRejectEntries=1@2026-03-20).
// Prints the trades per instrument (T: bip, direction, qty, entry time, entry, exit time, exit, entry name, exit name;
// times New York, the fill bar's start), the order calls (O) and the strategy's prints (P).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using NinjaTrader.Cbi;
using NinjaTrader.NinjaScript.Strategies;

static class Program
{
    static string F(double x) { return x.ToString("R", CultureInfo.InvariantCulture); }

    static void Load(string path, int minutes, TimeZoneInfo ny, List<DateTime> t, List<double> o, List<double> h, List<double> l, List<double> c)
    {
        foreach (string line in File.ReadLines(path))
        {
            string[] p = line.Split(',');
            DateTime start = DateTime.ParseExact(p[0], "yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture);
            t.Add(TimeZoneInfo.ConvertTime(start.AddMinutes(minutes), ny, NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo));
            o.Add(double.Parse(p[1], CultureInfo.InvariantCulture)); h.Add(double.Parse(p[2], CultureInfo.InvariantCulture));
            l.Add(double.Parse(p[3], CultureInfo.InvariantCulture)); c.Add(double.Parse(p[4], CultureInfo.InvariantCulture));
        }
    }

    static int Main(string[] args)
    {
        int minutes = int.Parse(args[2], CultureInfo.InvariantCulture);
        TimeZoneInfo ny = TimeZoneInfo.FindSystemTimeZoneById("America/New_York");
        NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo = TimeZoneInfo.FindSystemTimeZoneById("Europe/London");
        var t = new[] { new List<DateTime>(), new List<DateTime>() };
        var o = new[] { new List<double>(), new List<double>() };
        var h = new[] { new List<double>(), new List<double>() };
        var l = new[] { new List<double>(), new List<double>() };
        var c = new[] { new List<double>(), new List<double>() };
        for (int i = 0; i < 2; i++) Load(args[i], minutes, ny, t[i], o[i], h[i], l[i], c[i]);
        var inst = new[] { new Instrument { FullName = "MNQ 12-26" }, new Instrument { FullName = "MES 12-26" } };
        inst[1].MasterInstrument.PointValue = 5.0;
        var s = new MnqMesLeadPair();
        s.BarsPeriod.Value = minutes;
        s.Run(t, o, h, l, c, inst, delegate (Strategy x)
        {
            for (int a = 3; a < args.Length; a++)
            {
                string[] kv = args[a].Split(new[] { '=' }, 2);
                PropertyInfo pi = x.GetType().GetProperty(kv[0]);
                if (pi == null) throw new ArgumentException("unknown property " + kv[0]);
                pi.SetValue(x, Convert.ChangeType(kv[1], pi.PropertyType, CultureInfo.InvariantCulture));
            }
        });
        foreach (SimTrade x in s.SimTrades)
            Console.WriteLine(string.Join(",", "T", x.Bip, x.Direction, x.Qty, x.EntryTime.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture),
                F(x.Entry), x.ExitTime.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture), F(x.Exit), x.EntryName, x.ExitName));
        foreach (string x in s.OrderLog) Console.WriteLine("O," + x);
        foreach (string x in s.Printed) Console.WriteLine("P," + x);
        return 0;
    }
}
