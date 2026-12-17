# The strategy search (2026-11-23) and MnqCleanBand

The user: "keep the strategy I gave you in mind ... not just that strategy but every single one ... find something that
works and commit it to an auto-trading NinjaTrader script". The step process, each step committed:

1. **One bench for everything** (`research/zoo/harness.py`). 5-minute regular-hours bars; sets: **dev** NQ 2015-2019,
   **unseen** NQ 2020 - mid 2025 and ES 2020-2024 (MES), **live** the user's MNQ Jun 29 - Nov 20 2026 (NinjaTrader export,
   the days it lacks from Yahoo with a bad-print filter). The account test: a fresh 50K started every month, 12 months,
   the $2,000 end-of-day trailing floor stopping at $50,000, lost when a trade or a day ends at or below it.
2. **Every intraday family** (`research/zoo/strats.py`, `run1.py`, `verification/zoo/stage1_all_families.csv`): the user's
   Clean Noise-Band spec, opening-range breakout (5-60 min), gap fade, gap and go, VWAP reversion, RSI(2) pullbacks,
   last-half-hour momentum (Gao et al.), prior-day high/low break and fade, EMA cross + VWAP, opening drive, Bollinger
   squeeze; 300+ variants at 1 contract. **Only the noise band (PF 1.45-1.61) and gap and go (1.7-2.1) hold on dev and
   unseen**; every other family is near PF 1.0-1.2 or fails unseen.
3. **What breaks the noise band**: at 1 MNQ every NQ start of Jan-Nov 2020 was lost (2020's chop, win rates 5-14% a
   month, a $3,920 drawdown into Feb 2021). Capping losers a day would not help (trades after 1-3 losers still pay).
4. **The fix** (`run2.py`, `verification/zoo/stage2_noise_gap_daystop.csv`, 972 combinations, picked on fewest lost
   then dev median): a $200 hard stop (not $250), the stop to break-even once up half of it, **no entries after the 14:00
   check**, a day stop. **0% of starts lost on dev and on unseen NQ**, PF 1.73 / 1.47, ES 1.18. The gap leg adds money but
   loses 1.8% of unseen starts: left out.
5. **Account protection and size** (`run3.py` and the sizing table below): an equity-curve filter and fewer trades
   while the cushion is small only cut profit. Sizing is what matters:

| contracts | day stop | 50K starts lost (104) | median 12 months |
|---|---|---|---|
| a fixed 3 from day one | none / $600 | 43-56% | -$165 to $7,445 |
| 2, then 3 from +$1,500 or +$3,000 | | 20-39% | |
| 1, 2 from +$1,000, 3 from +$2,500 | | 13-14% | $7,177-7,999 |
| **1, 2 from +$2,000, 3 from +$4,500** | **$600** | **0%** | **$6,426** (break-even 0.5), **$6,652** (0.4, shipped) |

6. **NinjaTrader-exact rules and parity**: the reference was switched to what NinjaTrader executes (the hard stop from
   the expected fill, set with the entry; a moved stop at or past the price exits at market; the 15:55 exit at the next
   open; stops on the tick grid, only ever tightened). `ninjatrader/Strategies/MnqCleanBand.cs`;
   `tests/test_ninjatrader_clean.py` holds it to the Python reference trade for trade (entry bar, entry and exit price,
   contracts) on seeded synthetic sessions and, with `ZOO_DATA`, on the user's live months.

7. **Is it a knife edge?** (`verification/zoo/robustness_neighbours.txt`, `robustness_safe_region.txt`) Every setting
   moved one step: the profit holds everywhere (ES PF 1.07-1.21, live 3.6-4.9), but survival does not on one side: a
   wider hard stop ($225-250), a later break-even (0.6-0.75) or entries to 14:30 bring back 5-11% lost starts. At the
   $200 hard stop every break-even 0.3-0.5 with the last entry at 13:30 or 14:00 loses none, so the shipped
   break-even is **0.4**, the middle of that safe region (its neighbours: 0-4.8% lost; around 0.5: up to 9.6%).
   Read: the survival comes from keeping each trade's risk small, not from a lucky fit, and the risk settings should
   not be loosened.

8. **More money without more risk** (`verification/zoo/stage4_target_and_gap_leg.txt`): a take-profit at 2.5 hard
   stops lifts the win rate (24% to 28%) and the weak starts (25th percentile $2,090 to $3,454); the gap-and-go leg
   (09:35 to 09:55, stop at the 09:30 open, at most 50 points; 30 now, section 29) switched on only once the account is $4,500 up (the floor
   has stopped trailing by then) lifts the median to $8,772. **Every neighbour** (target 2.0-3.0, gap from $4,000-6,000,
   break-even 0.3-0.5, hard stop $175-225) also loses no start: the target makes the risk settings less fragile, not
   more. Caveat: gap and go loses on ES (PF 0.69, 70 trades) while it holds on NQ dev / unseen (1.95 / 1.76) and the live
   MNQ months (2.34); it is one switch ("Gap trade") and never runs before the cushion. The gap trade exits at 09:55
   (not 10:00) so it is never closing on the bar the band's 10:00 entry fills.

9. **More trading days, and the VWAP entry filter** (2026-11-24, the user: "trade every day";
   `verification/zoo/stage5_more_days.txt`, `stage5_no_vwap_entry.txt`). Trading more days costs accounts: without the
   trend filter (61% of days traded) 9.6% of starts are lost, with a lower entry line too (69%) 38%. Without the VWAP
   entry filter (the same days) none is lost and the median rises $8,769 to $9,913 (25th percentile $3,235 to $3,638),
   every neighbour safe but trend 15 (1%); live Jun 29 - Nov 23 at 1 MNQ $5,678 against $6,036. Shipped: the filter off
   (`VwapEntry` false). **A bug the parity test caught first:** without the filter a long can enter below VWAP and the
   VWAP-tightened stop then sat above the fill; the reference booked those as wins at the stop (an earlier run showed
   a $10,649 median, wrong). Now, when VWAP is on the wrong side of the expected fill, the stop at entry is the band
   alone, in all three (Python, NinjaTrader, Pine), and a stop the fill has already passed fills at the open.
   Trades: on about 30% of sessions (31 of 104 live), 2.7 a traded day on average, at most 8.

10. **The MambaFx "2 minute strategy"** (the user's video, 2026-11-24; `research/zoo/sr_break.py`, `twomin.py`,
   `run_sr.py`, `verification/zoo/mambafx_2min_grid.csv`). His rules from the transcript: the 2-minute chart, NASDAQ /
   US30, support and resistance from levels touched several times, enter when a 2-minute candle breaks one, the stop
   just past it, 1:4 (or break-even at 1:2 and trail from 1:4), stop after 2-3 losses a day, risking 2-5% a trade. Made
   mechanical (levels: swing highs / lows of the prior session and today with 2-3 touches within 0.03-0.06%), 320
   variants on 2-minute NQ 2015-25, ES and the live MNQ: it trades 80-100% of days but **no variant makes money on both
   dev and unseen NQ** (best dev PF 1.04, its unseen 0.85, ES 0.73, live 0.75), 41-100% of 50K starts lost; with the
   20-session trend filter 0 of 32 either. His risk (2-5% of the account a trade) would end a 50K with a $2,000 floor in
   one or two losers. Not used.

11. **"The old one made $20K, this one $2K"** (2026-11-24, the user's TradingView Strategy Tester: +$2,212, 25 trades,
   PF 3.61). Both Pine scripts on the same MNQ bars (Jun 29 - Nov 23 2026, the Pine interpreter): the old v4.3 at its
   default **8 MNQ** $22,445 (max drawdown $3,859, worst day -$3,630); at 3 MNQ $8,417. The new one: fixed 3 MNQ
   $16,622 (drawdown $1,522, worst day -$868), fixed 8 $22,298, its default steps (1 MNQ until +$2,000) $8,765. The gap
   is the contract count, not the rules. From a fresh 50K (the bench, 104 starts): the steps lose none (median $9,913);
   2 then 3 from +$2,000 lose 28.8%; a fixed 3 39-41% (median $11-13K); a fixed 8 63.5%. New setting "Fixed
   contracts" (NinjaTrader `FixedContracts`, Pine input; 0 = the steps). An account already up trades 3 by the steps
   once it is +$4,500 (sized from its balance live).

12. **More trades from the same signal: checks every 15 / 10 / 5 minutes** (`verification/zoo/stage6_check_every.txt`,
   `noise(step=...)`). More trades a traded day (2.4 to 3.0 / 3.4 / 4.1 on unseen NQ) but a lower profit factor
   (1.48 to 1.33 / 1.26 / 1.18; ES 1.17 to 1.04 / 0.99 / 0.82) and lost starts (0% to 13.5% / 15.4% / 26.9%). The
   half-hour checks stay. Trades a day (shipped): NQ 2015-25 about 1.0-1.1 a session, on 45% of sessions, 2.3-2.4 a
   traded day; live Jun 29 - Nov 23 2026 0.82 a session: none on 73 of 104 days, 1 on 12, 2 on 3, 3 on 7, 4 on 5,
   5-8 on 4.

13. **A trade for the no-signal days: fading stretches inside the noise area** (2026-11-24, the user: "majority days no
   trade is unacceptable"; `band_fade`, `verification/zoo/stage7_inside_band_fade.txt`). Inside the band (the market's
   own noise), a close k standard deviations from VWAP fades back to VWAP, the stop at the band edge: 48 variants (k 1.5 /
   2 / 2.5, to 12:00 or 15:00, 1 or 3 trades, VWAP or half way, with or without stopping after a breakout). It trades
   10-62% of days, but **0 of 48 make money on both dev and unseen NQ**; the dev-best lose $3,654-21,238 on unseen NQ
   and lose on ES (PF 0.29-0.73); the live months are positive for some (PF up to 1.68, 35-42 days), too few to trust
   against 10 years. Not used. The no-trade days are the strategy declining trades with no edge.

14. **News: fading the 08:30 move at the cash open** (2026-11-24, the user: "it's all about signals and news";
   `research/zoo/news.py`, `news_mom`, `verification/zoo/stage8_news_fade_*`). News days are read from the market (the
   08:30-08:34 volume against 08:20-08:29: first Fridays 8x, Mondays 1.2x), not a calendar. On those days, entering at
   09:30 against the move from 08:29 to 09:29 (a hard stop, out by 09:55-12:00) is **the first new edge that survives a
   dev-only pick**: of the 124 settings robust on 2015-19 (worst one-step neighbour PF > 1.1), 82% also make money on
   2020-25 NQ and on ES; momentum (with the move) does not; the same fade on every day does not. It is small: about
   20-40 trades a year, +$400-2,800 a contract in most years (2019, 2020 slightly down), and the live months are slightly
   negative (5-17 trades, from 5-minute Yahoo pre-open bars). Added to the shipped strategy in place of the gap trade on
   news days (out at 09:55, before the 10:00 entries): from +$4,500 it trades 8% more days with the same median ($9,942
   against $9,913) and no lost start; from the start the 25th percentile rises ($3,638 to $5,280) but 2.9% of starts are
   lost. Recorded, not shipped: it does not move the account.

15. **News days size the band's trades** (2026-11-24; `verification/zoo/stage9_news_size*.txt`). The shipped band's
   trades by the day's 08:30 volume spike: big news (> 6x) PF 3.35 dev / 1.94 unseen NQ ($71 / $34 a trade), quiet days
   1.44 / 1.52, mild news (2-3x) 0.72 / 0.94 (ES weaker: 1.09 / 1.16 / 1.02). Visible in dev alone, held on unseen.
   Rule: a mild-news day has no trades; a big-news day trades a contract more (never past 3). 104 starts: **none
   lost, median $9,913 to $12,418, 25th percentile $3,638 to $6,878**; all 36 neighbours (big at 5-8x, skip from 1.8-2.2x
   to 2.8-3.5x) lose 0-1%, median $9,644-12,962, 25th percentile $4,880-7,133. Against it: the live months (only 52 days
   with pre-open bars, no big-news band trade among them, 9 mild-news trades that made +$617) give $3,961 at 1 MNQ
   against $4,577 without the rule. Shipped on (NinjaTrader `NewsDays`, Pine "News days"; it needs an ETH / extended
   hours chart for the 08:30 bar, else it stays off), with the live caveat stated. Tests: trade for trade with pre-open
   bars in NinjaTrader and Pine.

16. **TJR's New York-morning liquidity sweep** (2026-11-24; the user's video "How To Start Day Trading In 2026 [Full
   Tutorial] | TJR", which YouTube does not serve to this machine, so his widely taught model rather than the video's
   words; `research/zoo/overnight.py`, `tjr_sweep`, `verification/zoo/stage10_tjr_sweep_grid.csv`). Liquidity: the prior
   session's and the overnight high / low; 09:30-11:00 a sweep past one, a break of structure back through the last 3-6
   bars within 6-12 bars, entry at market or at the fair value gap the break left, the stop past the sweep, 2-3R or the
   opposite level. Sweeps happen on 96% of days by 11:00. At market (trades on about 38% of days) PF about 1.0; 192
   variants with stop caps of 80 / 150 points: 35 above 1 on dev and unseen NQ, **none on ES as well**, and those 35
   are the gap entries that trade on 1-2% of days (10-30 trades). No edge as rules; not used. (G14 had rejected the
   evening-session sweep with an inversion gap the same way.)

17. **TJR's strategy as his 2026 tutorial states it** (the user's transcript of the 6.7-hour video; `tjr` in
   `research/zoo/strats.py`, session levels in `overnight.py`, `verification/zoo/stage11_tjr_as_taught.csv`). His
   steps: draws on liquidity (Asia 18:00-03:00 and London 03:00-08:30 session highs / lows, the prior day's), a sweep,
   a 5-minute candle CLOSE through the most recent swing (his "up candle then down candle" high), a retrace to
   equilibrium (50% of the most recent swing) or a fair value gap, a 5-minute candle closing back the trade's way
   (his simpler entry), the stop above the retrace, targets at the next draws on liquidity; manipulation 09:30-09:50,
   entry 09:50-10:10, done by 10:30, one trade. As stated: trades on 6% of days, PF 1.54 dev, 0.82 unseen NQ, 0.82 ES,
   0.57 live. 432 variants (levels, equilibrium or gap, stop at the retrace or the sweep, the first / second draw or
   2R / 3R, done by 10:30 / 11:00 / 12:00, 6-24 bars to break structure): 71 make money on dev and unseen NQ, 25 also
   on ES, **none also on the live MNQ months**; those 71 trade on 4-9% of days (about 20 trades a year) for +$250 to
   +$2,000 a contract over 5.5 years. His discretion (the 1-minute refinement, the daily bias read, SMT with ES) is
   not in rules here; as rules, no usable edge. Not used.

18. **How the shipped strategy's trades end** (2026-11-24, the user: "trade more but try not to make losing ones";
   `verification/zoo/stage12_how_trades_end.txt`). About 170-230 trades a year (0.8-1.1 a session, on 30-45% of days,
   2.4-2.7 a traded day). At 1 MNQ on unseen NQ: 29% scratches (within $10, the break-even stop), 30% small losses
   (under $100), 20% losses of $100 or more, 22% winners (13% over $250, the 2.5x targets and trend days). Red days
   average -$122, green days +$332 (live: 45% red, -$124 against +$485). An earlier break-even (0.3 / 0.2 / 0.15 of the
   hard stop) turns some full losses into scratches (full losses 19% to 16%) but lowers the median ($12,418 to
   $9,342-10,205), and entries to 14:30 lose 3.8-4.8% of starts: the shipped 0.4 and 14:00 stay.

19. **More trading days** (2026-11-24, the user: "I cannot do 73 days of no trade"; `verification/zoo/stage13_*`).
   Trading every day costs accounts: adding the 15-minute opening-range breakout (the best every-day family, PF
   1.13-1.17) to the band, gap and news fade trades 99-100% of days but 70-78% of them red and loses 35-46% of 50K
   starts. With the news-day rule on, the gap trade from day one does not: gap at least 0.5x the 14-session average,
   its stop at most 30 points (it was 1x and 50 points, from +$4,500): **0 of 104 starts lost, median $13,711 (from
   $12,418), 25th percentile $7,471 (from $6,878), days traded 45% on unseen NQ (from 35-40%), 36% live**; every gap
   size tried with the 30-point stop (0.3 / 0.5 / 1x) loses none, the 50-point stop with smaller gaps 1.9-2.9%.
   Shipped: `GapFrom` 0 (= always), `GapK` 0.5, `GapCap` 30; NinjaTrader and Pine trade for trade (20 tests).

20. **Why Nov 9-19 went down, and the day's-range rule** (2026-11-24, the user's TradingView chart;
   `verification/zoo/stage14_day_range_rule.txt`). Trade by trade: on Nov 13 the 10:00 short hit its target after a
   550-point fall, then the band re-shorted at every check while price was bouncing 100-250 points off the day's low (7
   shorts, -$383 at 1 MNQ); Nov 17 the same (the 11:00 short 266 points off the low, then 3 more losers); Nov 20's
   winners entered 38-126 points off the low, pressing it. Rule: an entry needs its close within the last 35% of the
   day's range so far toward its side (long: at least 65% up the range; `range_pos` 0.65). 104 starts: none lost,
   median $13,711 to $14,315, 25th percentile $7,471 to $8,244; band PF dev 1.41 to 1.47, unseen NQ 1.48 to 1.49, ES
   1.17 to 1.22, live 2.85 to 3.88; live Nov 9-19 +$164 to +$580 at 1 MNQ. Every setting from 50% to 20% loses none.
   Shipped (`RangePos` 0.65, NinjaTrader and Pine trade for trade).

21. **Letting winners run** (2026-11-24, the user: "profitable trades should go up higher";
   `noise(tp_frac, runner_lock)`, `verification/zoo/stage15_runners.txt`). Part off at the 2.5x target, the rest on the
   band / break-even stop (or a lock): the best trade doubles or triples ($499 to $1,125-1,794 at 1 MNQ) and the PF
   rises (dev 1.47 to 1.53-1.61), but the median does not (half off: $13,533; a third off: $13,584; no target: $10,744
   against $14,315), live per year falls ($12,913 to $10,462-12,708), and 1-3.8% of starts are lost: after the target
   the move more often turns back than runs. All off at the target stays. Growth comes from the contract steps (1 / 2 /
   3 as profit builds), capped at the user's 3.

22. **No chasing a day that has already run** (2026-11-24; `verification/zoo/stage16_day_move_cap.txt`). The band's
   trades by how far the day had already moved their way (from the open, in units of the last 14 sessions' average
   range): the weakest group on every set is beyond 1.1x (PF dev 1.11, unseen NQ 0.91, live 1.77, against 1.3-1.9 /
   1.4-1.9 / 4.2-5.0 below); trade number, time of day, the previous trade's result and the weekday flip between sets.
   Rule: no entry once the day has moved more than 1.1x its usual range the trade's way (`max_move` 1.1). 104 starts:
   none lost, median $14,288 (from $14,315), 25th percentile $9,373 (from $8,244); PF dev 1.54, unseen NQ 1.59, ES
   1.27, live 4.51 (from 1.47 / 1.49 / 1.22 / 3.88); about 8% fewer trades. 1.0x and 1.3x also lose none. Shipped
   (`MaxMove` 1.1; NinjaTrader and Pine trade for trade).

23. **Scratch exits as small wins** (2026-11-24, the user: "profitable trades is still bad", TradingView's 26%;
   `verification/zoo/stage17_break_even_lock.txt`). About 30% of trades left at the break-even stop, one tick past entry:
   after the stop's slippage and $1.24 of fees each closed at about -$1, counted a loss. The break-even stop at entry
   + 2 points instead (`be_plus` 2): winners 25% / 24% / 26% to **39% / 41% / 41%** (dev / unseen NQ / live), PF and net
   unchanged or better, 0 of 104 starts lost, median $14,288 to $15,275. +1, +3 and +5 points also lose none (at 0.5x
   2.9% are lost, so the trigger stays at 0.4x). Shipped (`BreakEvenPlus` 2).

24. **Counter-trend entries on strong breaks** (2026-11-24, the user's chart: no trades in the Nov 10-12 rally, price
   below its 20-session average; `counter_k`, `verification/zoo/stage18_counter_trend.txt`). Against the trend only
   past a band 1.0-2.5x as wide: days traded 51% to 53-64%, but 6.7-16.3% of starts lost at 1.0-2.0x and the live PF
   falls (3.07 to 1.96-2.48); the loosest, the only one trading Nov 10-12, lost there (4 trades, -$96). 2.5x loses none
   but its neighbour loses 6.7%. The trend filter stays.

25. **Done after a target?** (2026-11-24, Nov 13's re-entries after its 10:00 target: 6 more shorts, -$252;
   `after_target`, `verification/zoo/stage19_after_target.txt`). No more trades that day (or that direction) after a
   target: median $15,275 to $12,944, live per year $12,246 to $8,433 (Nov 20's second and third targets go). Not used.
   TradingView on the user's chart with the shipped rules (Aug 27 - Nov 23 2026): +$5,253, 46 trades, 39% winners,
   PF 3.48, max drawdown $1,084.

26. **The move cap not at 10:00** (2026-11-24, the user's chart: Nov 5 fell 1,500 points with one trade; 
   `move_free`, `verification/zoo/stage20_move_cap_at_ten.txt`). Nov 5 had fallen 1.47x its (quiet) usual range by the
   first check, so the cap blocked every short; the 10:00 short would have hit its target. A break at the first check
   is not a chase: without the cap there, dev, unseen NQ and ES are unchanged to the dollar (it hardly happens), live
   +$1,208 a year at 1 MNQ (Nov 5: 2 trades +$436 against 1, -$63), 0 of 104 starts lost. Shipped (NinjaTrader, Pine).

27. **More work on +$6,322 (TradingView, Aug 27 - Nov 23 2026: 47 trades, 40% winners, PF 3.98)** (2026-11-24).
   A breakdown of the band trades by how far past the band the entry closed, VWAP distance, the gap's and yesterday's
   direction, trend strength and volatility (dev / unseen NQ / live): only the stretch past the band was weak in the
   same place twice (0.1-0.25 sigma: PF 0.89 / 1.22 / 0.55; past 0.5 sigma 1.60-1.96 on all three), and trades with the
   gap beat those against it everywhere (1.62 / 1.63 / 6.37 against 1.33 / 1.56 / 1.79). Tested on the 104 starts, none
   used (`verification/zoo/stage21_*.txt`):
   - a minimum stretch past the band (0.10-0.35 sigma, or only against the gap): win rate up (live 42% to 46% at 0.25)
     but 15-20% fewer trades, the median $15,275 to $13,328-14,169, two settings lose 1.9-2.9% of starts;
   - the move cap measured from the band's reference (max/min of open and prior close: Nov 19's 14:00 short after a
     +472 gap that reversed) or the prior close: median $15,184 / $11,788, live +$4 / -$7,368 a year;
   - no move cap for a re-entry the way of a target already hit that day (Nov 5): 6 trades +$237 against 2, +$436,
     median $14,624;
   - the hard stop (and so break-even and target) 0.25-0.35x the 14-day average range: without bounds 6.7-8.7% of
     starts lost; bounded to 75-150 points the 25th percentile $9,478 to $11,265 but the median $14,417 and live wins
     42% to 36%;
   - limits for chop days like Nov 13 (a 10:00 target, then 3 scratches and 3 losers): no entry after 1 / 2 / 3 losing
     trades that day (median $8,364 / $12,989 / $15,246) or at most 4 / 5 / 6 trades a day (4: live +$623 a year but
     dev and unseen NQ lower, the 25th percentile $8,577; 5 and 6 within $200 a year of 9 everywhere). `max_losses`.

   One live fix from the walk through Nov 13 - 23: the history guard blocked the Mondays after Thanksgiving, Christmas
   and New Year. It counted calendar days (14 complete sessions within 23), but holidays and half days (out of the
   history: under 76 bars) push that to 24-26 on 8-10 days a year in 2015-2025 (Nov 30 2026 would have been one), days
   the backtest trades. It now counts weekdays without a complete session in the 14-session window and blocks only past
   5: holidays leave at most 4 (Jan 2025: Christmas Eve, Christmas, New Year, Jan 9), the Oct 19 - Nov 6 2026 hole 14.
   Tests: a holiday calendar trades exactly the guard-free reference (NinjaTrader, Pine), six missing sessions still
   block. Shipped (NinjaTrader, Pine).

28. **The gap trade's 09:30 bar** (2026-11-24; live since October the gap trade won 2 of 14; `min_body`,
   `verification/zoo/stage22_gap_first_bar.txt`). Its trades split by trend, gap size, opening outside yesterday's range,
   yesterday's direction, news and the 09:30 bar's size (dev / unseen NQ / ES / live): one bucket loses on all four, a
   09:30 bar moving the gap's way by under 3% of the 14-day average range (PF 0.76 / 0.64 / 0.00 / 0.00, 8% / 5% / 0% /
   0% winners). The stop is that bar's open, so a small bar leaves a stop a few points away, inside the noise. With
   the bar at least 3% of the average range: 0 of 104 starts lost, median $15,275 to $15,314, 25th percentile $9,478 to
   $9,620, win rate up 1-3 points on every set, per year at 1 MNQ dev +$31, unseen NQ +$59, ES +$98, live +$118, about 10
   fewer trades a year (0-8% of them winners). Neighbours 2% and 4%: 0 lost, the same way. Only gaps against
   yesterday's direction (live 52% winners, PF 4.46) cost dev and unseen NQ $500-700 a year: not used. Shipped
   (`GapMinBody` 0.03, NinjaTrader and Pine).

29. **The gap trade's size and stop, again** (2026-11-24, after 28; `verification/zoo/stage22_gap_grid*.txt`). With the
   small 09:30 bars out, the gap threshold 0.2-0.5 x the average gap and the stop cap 25-50 points: every 40-point cap
   beats 30, and 50 loses 2.9% of starts at 0.3 and 0.4 (the edge). Shipped: **0.3 and 40 points** (neighbours 0.2 / 0.4
   and 35 / 45: 0 lost, 25th percentile $9,666-10,465): 0 of 104 lost, median $15,314 to $15,719, 25th percentile $9,620
   to $10,873, per year at 1 MNQ dev $5,119 to $5,685, unseen NQ $6,971 to $7,157, ES $679 to $593, live $13,572 to
   $13,698; about 11 more trades a year. The 40-point stop at 3 MNQ risks $240. TradingView with 28 (Aug 27 - Nov 23
   2026): +$6,345, 44 trades, 43% winners, PF 4.02.
   **Taken back the same day.** On the user's TradingView window with 0.3 / 40: +$5,370, 48 trades, 42% winners, PF
   3.14. Gap trades Aug 27 - Nov 23: 19, +$244 at 1 MNQ against 14, +$618: the 5 smaller gaps all lost, and with the
   09:30 bars 60-170 points this autumn the cap is nearly always the stop, so each of 9 stops lost 10 points more. The
   adoption test was not met: live PF 3.34 to 2.94 and ES 1.17 to 1.14 (the per-year net over Jun 29 - Nov 23 hid it).
   A small gain on 2015-2025 does not outweigh a clear loss in the market traded now: back to 0.5 / 30 with 28's rule.

30. **One more contract on a strong break** (2026-11-24, the user: "improve it even more"; `harness.account`'s per-trade
   `add`, `strats.band_stretch`, `zoo/tv_window.py`, `verification/zoo/stage23_strong_break_size.txt`). Band entries
   whose signal close is 1.5 sigma or more past the band: 19 / 17 a year on dev / unseen NQ, 65% / 74% winners, PF
   2.11 / 2.84 (the rest 1.53 / 1.50); live 4 in the TradingView window, 3 targets and a scratch. One contract more on
   those (at most MaxContracts, not with FixedContracts): 0 of 104 starts lost (dev and unseen NQ each 0, the worst
   start up), median $15,314 to $16,030, 25th percentile $9,620 to $11,173; the TradingView window (`tv_window`) +$6,404
   to +$9,224, max drawdown $447 to $670. Neighbours 1.25 and 2.0 sigma: 0 lost; 1.0: 2.9% lost, 0.5: 3.8% (the edge).
   From 2 contracts only: no better. Against it: on ES those entries lose (PF 0.42, about 40 trades), as the gap trade
   does; the bot trades MNQ. Shipped (`StretchAddAt` 1.5, NinjaTrader and Pine; parity tests check every trade's size).

31. **The missed big days** (2026-11-24, the user: "too many missed signals"; `verification/zoo/stage24_trend_misses.txt`,
   `zoo/bench.py`: every gate in one call). TradingView with 30: +$9,186, 44 trades, 43% winners, PF 4.33, max drawdown
   $1,626 (the reference: +$9,224). In that window (62 sessions) 26 traded; of the 36 without a trade 13 moved (half the
   average range open to close or a full range): 6 never closed past the band at a check, 5 against the 20-day trend
   (Nov 2 -583, Oct 8 -260, Sep 3 +282), 1 mild news, 1 the range rule (Nov 17). Tried for the trend ones, none used:
   - the trend over 5 / 10 / 15 / 30 / 50 sessions: 5 loses 3.8% of starts; 10 and 15 the TradingView window
     +$6,314 / +$8,972 and a lower 25th percentile; 30 the window +$11,138 but the 25th percentile $11,173 to $7,778
     and dev $5,119 to $4,581 a year; 50 lower everywhere;
   - against the trend past a band 2 / 2.5 / 3 / 4x as wide: 2x loses 8.7%; 3x the 25th percentile $12,684 but the
     window +$6,761 and live PF 3.34 to 2.73; 2.5x and 4x the window flat and PF lower.

32. **Every setting again, and the size steps** (2026-11-24, the user: "every way and every angle";
   `verification/zoo/stage25_settings_sweep.txt`, `stage25_steps_day_stop.txt`). With 28 and 30 in, each setting one
   step either way (target 2.0-3.5R, break-even 0.3 / 0.5 and its lock 1-8 points, hard stop $175 / $225, last entry
   13:30 / 14:30, move cap 1.0 / 1.2, range rule 0.6 / 0.7, the band 0.9 / 1.1 sigma, a gap target 1-2R or exit at
   10:25): none beats the shipped settings on every gate (the 104 starts and the TradingView window); a wider stop, a
   later break-even and either band width lose 2.9-3.8% of starts. The rules are at their best point.
   The size steps were set before 20-30 made the trades safer. **3 contracts from +$3,500** (was +$4,500): 0 of 104
   lost, median $16,030 to $16,582, 25th percentile $11,173 to $11,321, the TradingView window +$9,224 to +$9,796 (PF
   4.06 to 4.25). Neighbours 3 from +$3,000 / +$4,000 and 2 from +$1,750 / +$2,250: 0 lost. Not used: 2 from +$1,000
   (window +$11,497, 25th percentile lower), 2 from day one (5.8% lost), the day stop $800 (+$400 median and 25th
   percentile, but $1,000 loses 1%: too near the edge).

33. **More angles with 32 in** (2026-11-24; `verification/zoo/stage26_more_angles.txt`; the bench's steps now +$3,500).
   None used: the strong-break contract at 1.25 / 2.0 sigma (both lower), a second contract at 2.5-4 sigma (no change:
   too rare); a bigger target on strong breaks (3R: median -$495; 4R: the TradingView window +$12,423 but median and
   25th percentile -$1,100 to -1,200, a November fit; none: lower); a time stop after 1-4 checks short of break-even
   (1-2: median down, ES negative; 3-4: no change); the VWAP stop off (3.8% lost), the VWAP entry filter on (lower);
   at most 6 trades a day (+$24 median, the window +$111: within noise, as in 27). The news-day rule is still worth
   $2,700 of median. The news fade at the open stays out (its live months were negative, section 14).
   The news thresholds again: skip 2-2.5x / 2-3.5x (median -$900 / -$2,800), no skip (2.9% lost; the window +$11,609),
   one more contract from 4x / 5x (median +$225-235, but the 25th percentile and the window's PF lower), from 8x
   (lower): 2-3x and 6x stay. A warning from it: skipping from 1.75x cuts the window to +$2,644, so live days sit
   near the 2x line; the rule's skip days in the window are the reason it stays at 2x.
   The band from the open alone (not max / min with the prior close: the "never past the band" misses of 31, e.g. Nov
   12's gap down and rally): the TradingView window +$14,807 (PF 5.17, 62 trades) but **17.3% of starts lost** and the
   25th percentile $2,282; half way: 3.8% lost. The prior close in the band is what keeps the account through 2015-25.

34. **More traded days** (2026-11-24, the user: "max 2-3 days no trading", then "not forced trades: more days traded and
   more profit"; `zoo/force.py`, `strats.backup_trade`, `verification/zoo/stage27_more_days.txt`). With the shipped
   rules 37% of the TradingView window's sessions trade (the longest run without a trade 6; 2015-25: 42%, up to 13).
   - A forced trade after 2 quiet sessions (the mild-news skip off that day; if nothing by 15:30 a 1-contract last
     half hour trade the day's way, a 40-70 point stop): 0 of 104 lost, the longest run 2 everywhere, 50% of sessions
     traded, but no more money (median $16,097-16,344, the window +$9,670-9,786; the backups PF 1.1-1.25 on NQ, 0.5
     on ES). Built and taken back: the user asked for real signals, not forced trades.
   - The best other setup of stage 1, the opening drive (the first 15 minutes closing in the top or bottom 30% of
     their range past the prior close, in at 09:45, the stop the range's middle; PF 1.43 / 1.23 / 1.33): with the
     band from day one 8.7-13.5% of starts lost; from a cushion (+$3,500 / 5,000 / 7,500 / 10,000) none lost and about
     20 more traded days a year, but median $14,115-15,261 and the window +$8,166-9,796 (its trades hold the account
     when the band's better ones come); out at 09:55 instead: 0-1% lost, median $14,322-15,555, the window lower. The
     5-minute opening range breakout: 41% lost. (Research fix: `drive` now returns its exit bar for `merge`.)
   None used: every way found to trade more days costs profit or accounts on this data.

35. **A second market for the days Nasdaq chops** (2026-11-24, the user: "if the market is chopped that day we look at
   another market"; `zoo/markets.py`, `verification/zoo/stage28_other_markets.txt`). 1-minute history from histdata
   (Hugging Face elthariel/histdata_fx_1m, UTC, no volume): spot gold (XAUUSD, for MGC) 2009 - Mar 2025, WTI (for MCL)
   2010-23, EUR/USD (for M6E) 2000 - Mar 2025; each market's main session (gold 08:30, crude 09:00, also 09:30) on the
   09:30-16:00 clock, prices rescaled month by month to today's level, the hard stop 0.15-0.25x the recent median day
   range (NQ's $200 is about 0.2x), everything else the shipped band; dev 2009-17, unseen 2018 on.
   - The band: gold PF 0.98-1.05 / 0.91-1.02 (8-10 of 17 years up), crude 0.66-0.74 / 0.90-1.03 (0-3 of 14), the euro
     0.39-0.50 / 0.30-0.35 (0 of 26). Before costs gold is PF 1.13 / 1.16 (13 of 17 years up): a small edge that the
     micro contract's fees and slippage take (MGC's 0.2x stop is about $80 against about $3 of costs; GC's $780 is too
     big for the $2,000 floor). Crude before costs 0.98 / 1.17, the euro 0.83 / 0.64.
   - The other families scaled to each market's range (opening range 5 / 15 / 30 minutes, the opening drive, gap and
     go, the last half hour, the prior day's high / low, VWAP reversion): crude none above PF 1.05 on both; gold only
     a full-day gap and go on 1x gaps (1.62 / 1.26, 20% of days, about $276 a contract a year).
   Not used: the band's edge is Nasdaq's (the intraday momentum the noise-band papers find in equity indices); the
   other index micros (MES, MYM, M2K) chop on the same days and ES is weaker (section 9). A file the user sent,
   "FUND US ARCX MGC", is the Vanguard Mega Cap Growth ETF (daily bars), not micro gold.

36. **The MNQ script as it is on Micro Gold** (2026-11-24; the user ran `pine/mnq_clean_band.pine` on MGC1! 5-minute,
   Aug 27 - Nov 23 2026: +$1,353, 45 trades, 42% winners, PF 2.08; the same run on MNQ1!: +$9,757, PF 4.53, the reference
   +$9,796). Gold 2009 - Mar 2025 with the script's own settings (a $200 stop = 20 MGC points, the gap trade, 09:30-16:00;
   `verification/zoo/stage30_gold_with_mnq_settings.txt`): PF 1.04 / 1.03 (2009-17 / 2018-25), 9 of 17 years up, 2024
   -$439, 2025 Q1 -$827; $150 / $300 stops and an 08:30 session the same (PF 1.01-1.07). Autumn 2026's +$1,353 is gold's
   fall from 4,200 to 3,500 (a trend the band rides), not an edge that lasts: not used.
   Also found by the gold / crude setup search (`verification/zoo/stage29_gold_crude_setups.csv`, 354 variants): gold's
   overnight move carried on from 08:20 (a 1-1.5x average overnight move, the first 15 minutes its way, the stop at the
   08:20 open, out 13:30 or 16:00): PF 1.31-1.46 / 1.23-1.32, 59-71% of years up, but 15% winners and $200-500 a contract
   a year. Crude: nothing above PF 1.15 on both halves with enough trades.

37. **MGC Overnight Carry: a second strategy for more trades** (2026-11-24, the user: "keep working, I need more
   trades"; `ninjatrader/Strategies/MgcOvernightCarry.cs`, `pine/mgc_overnight_carry.pine`, `mk_search.carry`,
   `tests/test_ninjatrader_gold.py`, `tests/test_pine_gold.py`, `verification/zoo/stage31_mnq_plus_gold.txt`). The one
   gold pattern of section 36's search, built for NinjaTrader: gold's move from the prior session's 13:25 close to the
   08:20 open at least 1.5x its 14-session average, the 08:20-08:35 bars closing its way: in at 08:35 its way, the stop a
   tick past the 08:20 open (60% of the way to the signal since section 39), out at 13:30 (14:15 since 41); sized like MNQ (1 / 2 / 3 from +$0 / 2,000 / 3,500); its own chart and
   strategy beside MnqCleanBand on the same account. Gold alone (5-minute bars, as NinjaTrader trades it): about 20
   trades a year, PF 1.29 (2009-17) / 1.54 (2018 - Mar 2025), 65% of years up, the worst trade -$348 a contract. With
   MNQ on one 50K (100 starts 2015 - Mar 2025, gold with no day stop of its own, MNQ's $600 as shipped): **0 lost,
   median $16,727 to $17,090, 25th percentile $11,524 to $11,584, trades a year 217 to 235**; every neighbour (1.25 /
   1.75x, 10 / 20 minutes, out 13:00 / 14:00) loses none. Stress (2009 - Mar 2025, about 4,000 sessions, 316 trades):
   NinjaTrader and the reference trade for trade, sizes too; Pine on the last 500 sessions. Two fixes it found: a
   holiday's early close (Feb 19 2018, Jan 12 2024) left no 13:25 bar, so the trade now goes out on the next trading
   day's first bar (live, NinjaTrader's exit on session close comes first); and a gap in the bars before 13:30 (Feb 21
   2011) exits on the first bar from 13:25 on. No live gold months here (the data ends Mar 2025): check it in
   TradingView on MGC1! before trusting it.

38. **The cushion guard** (2026-11-24; the user's accounts sat $800-1,000 above their floors; `verification/zoo/
   stage32_cushion_guard.txt`). Every test before started with the full $2,000 above the floor. From $1,000-1,200 above
   it the shipped rules lose far more (6-month runs on 2015-2025 NQ, a $48,000 floor): MNQ + gold from $48,806 16.1%,
   from $48,998 7.1%, from $49,500 1.8%. The guard, at each day's start: the floor trails the highest end-of-day balance
   by $2,000 (stopping at the start balance); under $1,500 above it, 1 contract (no strong-break or news contract), a
   day stop of a quarter of the cushion ($100 at least) and no gold trade; normal again once the cushion is back. With
   it: 4.5% / 0.9% / 0.0%; fresh 50K starts still 0 lost, median $17,062 to $16,078 (MNQ alone $16,582 to $14,835:
   the guard also acts after a fresh account's early losses). Tried: triggers $1,000 / $1,250 (fresh median $16,817 /
   $16,221, but $49,500 starts 1.8% / 0.0%), a guard held on until $2,000 (lower medians, no fewer lost), a fixed $150-250
   day stop (2.7% / 2.7% at $200, fresh median lower). Shipped at $1,500 (`CushionGuard`, `GuardDayStopShare`,
   `TrailingDrawdown`, `HighestBalance`; NinjaTrader and Pine, MNQ and gold). NinjaTrader cannot see the prop firm's
   floor: "Highest end-of-day balance so far" is copied from its dashboard, then the strategy raises it from each day's
   starting balance. It overrides FixedContracts near the floor (CushionGuard 0 turns it off). Tests: trade for trade
   with the reference from $800 above the floor and with a higher high-water mark, MNQ and gold, NinjaTrader and Pine.

39. **The gold trade's stop** (2026-11-24, a research round; `mk_search.carry` stop_at / be_r / tp_r,
   `verification/zoo/stage33_gold_stop.txt`). The stop sat a tick past the 08:20 open, as far as the first 15 minutes
   had run. Moved part of the way from the 08:20 open toward the signal close (the 08:30 bar's), gold alone (PF 2009-17 /
   2018 - Mar 2025, the worst trade a contract) and with MNQ on one 50K (100 starts, median / 25th percentile):
   0% (as shipped in 37) 1.24 / 1.54, -$347, $17,062 / $11,581; 40% 1.48 / 1.70, -$209, $16,787 / $11,782; 50% 1.50 /
   1.86, -$175, $17,076 / $11,824; **60% 1.80 / 1.88, -$141, $17,138 / $11,876**; 75% 1.65 / 2.55, -$89, $16,965 /
   $12,326; 0 lost in every case. Every stop from 40% to 75% beats the open; 60% is the middle. Not used: break-even at
   1-2x the risk (PF 1.31-1.34 / 1.66-1.82, the 25th percentile lower at 1.0 and 1.5), a target at 2-4x (PF 0.86-1.10
   on 2009-17). With the 60% stop the other settings again: the move 1.25 / 1.75x, 10 / 20 minutes, out 13:00 / 13:40
   (`StopAt` 0.6 with the shipped 1.5x / 15 / 13:30: all 0 lost). Shipped: `StopAt` 0.6 (NinjaTrader, Pine); tests
   trade for trade on 2009 - Mar 2025 gold.

40. **MNQ's exit details** (2026-11-24, a research round; `noise` be_on / exit_at,
   `verification/zoo/stage34_mnq_exit_details.txt`). Break-even on a bar's high / low instead of its close (still moved at
   the bar's close): 2.9-3.8% of starts lost at 0.4 / 0.5 / 0.6 (it scratches trades that would have run). Out at 15:30 /
   15:40 / 15:45 instead of 15:55: median $16,708 / $16,171 / $16,506 against $16,582, 25th percentile $11,576 / $10,388 /
   $10,987 against $11,321, ES lower in all three: up then down then down, no edge. None used.

41. **Gold's exit time, the gap trade's exit, gold's confirmation** (2026-11-24, a research round;
   `verification/zoo/stage35_gold_exit_gap_exit.txt`). With the 60% stop (39), gold out at (with MNQ, median / 25th
   percentile; gold alone PF 2009-17 / 2018 - Mar 2025): 13:30 $17,138 / $11,876, 1.80 / 1.88; 13:45 $17,213 / $11,942,
   1.86 / 1.85; 14:00 $17,405 / $12,038, 1.84 / 1.90; **14:15 $17,366 / $12,077, 2.02 / 1.84**; 14:30 $17,387 / $12,117,
   1.95 / 1.80; 15:00 $17,277 / $12,083, 1.88 / 1.73; all 0 lost: every exit from 13:45 to 15:00 beats 13:30, and 14:15
   is that plateau's middle. Shipped: `ExitAt` 855 (14:15); the move's reference stays the prior session's 13:25 bar
   (`SettleAt` 810, a separate setting now). Not used: gold confirmed over 10 / 20 minutes (median $16,866 / $16,815, PF
   1.24 / 1.32 on 2009-17); the MNQ gap trade out at 10:00 / 10:10 / 10:15 instead of 09:55 (the window +$289 at 10:00,
   but median -$1,002 and 25th percentile -$790; 10:10 / 10:15 lower everywhere). Re-entries after a target were
   section 25.

42. **Gold's size** (2026-11-24, a research round; `verification/zoo/stage36_gold_sizing.txt`; with the cushion guard).
   With the 60% stop a gold trade risks about $12 a contract (half between $7 and $23, at most $178). Sized to $100-250
   of risk a step but at most 3 MGC: no change (median $16,282 against $16,251, the 25th percentile lower); a contract
   more on big-news days: no change. Above the user's 3-contract rule (not used; the user's to decide): at most 5 MGC
   ($100 a step) median $16,510 / 25th percentile $12,240, at most 10 MGC median $18,132 / 25th percentile $11,421;
   accounts started near the floor unchanged (4.5% / 0.9% lost).

43. **An exponential trend, gold on news days** (2026-11-24, a research round; `noise` trend_ema,
   `verification/zoo/stage37_ema_trend.txt`). The trend filter as an exponential average of the prior closes: EMA 20 every
   set's 1-contract net up (dev $5,119 to $5,407, ES $679 to $974, live $13,572 to $14,162) and the window +$123, but the
   104 starts' median $16,582 to $16,059 and 25th percentile $11,321 to $10,785; EMA 15 median $16,129, the window lower;
   EMA 30 25th percentile $6,459. Not used. Gold by the day's 08:30 news spike (NQ's, 2015 - Mar 2025): mild days (2-3x)
   PF 3.30 on 2015-19 but 0.71 on 2020-25, so no skip; 3-6x days lost in both (PF 0.00 / 0.34) but on 23 trades, a
   bucket picked after the fact: noted, not used. The range rule with the overnight session: not testable here (the NQ
   history is regular hours only).

44. **A weekly loss limit** (2026-11-24, a research round; `verification/zoo/stage38_weekly_limit.txt`; on the shipped
   setup with the cushion guard and gold). No trades for the rest of the week once it is down $600 / $900 / $1,200 /
   $1,500: fresh 50K median $14,658 / $15,822 / $16,483 / $16,251 against $16,251, 25th percentile $10,207 / $11,804 /
   $11,765 / $11,745 against $11,745; accounts started near the floor lose the same (4.5% / 0.9%): the guard already
   covers it, and $1,200's +$232 sits between a lower $900 and no change. Not used. Also not repeated this round: a hard
   stop scaled to the band or the day's range (section 21: lost starts unbounded, mixed bounded) and a contract more on
   very large gaps (section 28's breakdown: gaps over 2.5x are the gap trade's weakest, PF 0.60 unseen NQ, 0.07 ES).

45. **The check times, the target's first bar, gold's window** (2026-11-24, a research round; `noise` check_off,
   `verification/zoo/stage39_check_times_gold_window.txt`). The band's checks moved off the half hour (:05 / :35, :10 /
   :40, :15 / :45): 8.7% / 14.4% / 21.2% of starts lost, the TradingView window +$1,647-3,108 against +$9,796, live PF
   1.54-1.79 against 3.34: the edge is at the half-hour closes (the noise-band papers' times). The take-profit working
   from the next bar (Pine's way) instead of the fill bar: identical results (a 2.5x target is not reached on the fill
   bar), so it is not the reason TradingView and NinjaTrader can differ. Gold's average move over 10 / 20 / 30 sessions
   instead of 14: median $17,295 / $17,454 / $16,694 against $17,366, PF 2.10 / 1.77 / 1.67 on 2009-17 against 2.02;
   no window better on every count. None used.

46. **Strong breaks late or without break-even, gold by weekday** (2026-11-24, a research round; `noise` strong_last /
   be_skip_strong, `verification/zoo/stage40_strong_late_be.txt`). Entries at 14:30 (or 15:00 too) for strong breaks
   (1.5 sigma) only: median $16,212 / $16,049 against $16,582, the window unchanged (they hardly happen that late). No
   break-even for breaks past 1.0 / 1.5 / 2.0 sigma: 3.8% of starts lost in each. Gold by weekday (PF 2009-17 / 2018 -
   Mar 2025): Mon 0.48 / 2.25, Tue 3.63 / 3.34, Wed 4.82 / 0.15, Thu 1.06 / 1.34, Fri 2.42 / 2.52: Monday and Wednesday
   flip, no day loses in both. None used.

47. **The VWAP stop after break-even, gold by limit** (2026-11-24, a research round; `noise` vwap_after_be,
   `carry` limit_entry, `verification/zoo/stage41_vwap_be_gold_limit.txt`). The VWAP tightening of MNQ's stop only after
   break-even: median $16,528 / 25th percentile $11,251 against $16,582 / $11,321, the window -$51. Gold in by a limit at
   the signal close (filled only through it): PF 1.52 / 1.00 against 2.02 / 1.84 (it fills the moves that come back,
   not the ones that run), median $16,482 against $17,366. MNQ's day stop with the open trade counted: no different (it
   enters only flat, so nothing is open when it decides). None used.

48. **Gold's stop idea on MNQ** (2026-11-24, a research round; `gap_go` stop_at, `noise` band_stop_at,
   `verification/zoo/stage42_mnq_stops_part_way.txt`). The gap trade's stop 25-75% of the way from the 09:30 open to the
   signal close: median $15,141-16,377 against $16,582 (the 30-point cap already sets most of those stops); the band
   trade's stop 25 / 40 / 60% of the way from the band (or hard) stop to the signal close: median $13,737 / $11,311 /
   $9,865, 5.8% lost at 60%. What helps gold (a wide first move, the stop at its start) does not carry over. Gold
   confirmed by the overnight VWAP: not testable (the gold history has no volume). None used.

49. **Live-readiness: slippage and shuffled years** (2026-11-24, a research round; `research/stress/montecarlo.py`,
   `verification/zoo/stage43_slippage_montecarlo.txt`; the shipped MNQ + gold with the cushion guard).
   - Slippage: 1 / 2 / 3 / 5 extra ticks a side on every trade: PF dev 1.56 / 1.53 / 1.49 / 1.42, unseen NQ 1.56 /
     1.53 / 1.50 / 1.45, live 3.27 / 3.20 / 3.12 / 2.98 (ES under 1 from 2 ticks); fresh 50K starts still 0 lost, median
     $15,506 / $14,882 / $14,211 / $12,445; from $48,806 / $48,998: 3.6-4.5% / 1.8-2.7% lost up to 3 ticks, 8.9% / 4.5%
     at 5. The edge holds through realistic fills.
   - **Shuffled years** (2,000 runs of 252 days drawn at random from 2020 - Mar 2025, MNQ + gold, the guard): a fresh 50K
     is lost in **6.3%** of years (median +$16,632, the worst 10% +$1,868); from $48,806 **18.9%**, from $48,998
     **14.5%**. The 0 of 104 calendar starts is the history as it happened; drawn in any order, losing days can come
     before the cushion does. That is the realistic risk (the walk-forward of section 7 said 5.7%).
   - Against it, in the same 2,000 runs: the guard from $2,000 / $2,500 / $3,000 (and a 15% day stop) 5.7% / 4.7% / 4.1%
     fresh, 17.8% / 17.1% / 16.8% from $48,806, at $1,500-4,000 of median; only gold (no MNQ) while guarded: 1 MGC
     0.0-0.1% lost but the account barely moves (median +$165), 3 MGC 19-30% lost. Nothing removes the risk without
     removing the profit: none used.

50. **The guard's last tier: strong breaks only** (2026-11-24, a research round; `verification/zoo/stage44_strong_only_tier.txt`).
   Against section 49's risk, while guarded (2,000 shuffled 2020 - Mar 2025 years; blown / median from $50,000,
   $48,806, $48,998): shipped 6.3% / $16,632, 19.7% / $12,581, 14.7% / $13,616; a $150 / $100 MNQ stop 5.5-5.9%,
   16.3-18.1%, 12.8-14.0% (median lower at $100); at most 1 MNQ trade a day 4.9%, 17.0%, 12.6% (median $6,369 from
   $48,806); **only strong breaks (1.5 sigma) and the gap trade** 1.5%, 6.2%, 3.8% but median $13,881 / $6,791 / $8,373.
   As a tier under the guard, with the strategy run again with `min_stretch` 1.5 on those days (exact), strong breaks
   only under $750 / **$1,000** / $1,250 above the floor: 3.6% / **2.7%** / 2.5%, 12.2% / **10.2%** / 8.8%, 8.6% / **6.5%** /
   5.1%, median $16,597 / **$16,017** / $15,218 fresh. In calendar order (104 + 111 + 111 starts): $750 no better near the
   floor (4.5% / 0.9%, $49,500 0.9%); **$1,000: fresh 0 lost, median $16,251 to $15,213, 25th percentile $11,745 to
   $10,135; from $48,806 4.5% to 1.8%, from $48,998 0.9% to 0.0%**; $1,250 the 25th percentile $6,324. Shipped at $1,000
   (`GuardStrongOnlyBelow`, `GuardStrongOnlyStretch` 1.5; NinjaTrader and Pine): a risk cut at a profit cost, the user's
   rule first ("never lose the account"); `CushionGuard` 0 turns the whole guard off. Two catches by the tests: the
   guard's high-water mark came from the replay of the loaded history, so live the floor could sit at the start
   balance (a $49,600 account read as $400 below it: 1 contract, a $100 day stop); at the switch to real time it now
   starts again from "Highest end-of-day balance" (MNQ and gold; a test reads the live dashboard at $49,600 and
   $48,800 and fails without the fix). Rejected with it: gold-only or gold-added modes while guarded (49).

51. **The tier on 2015-19, a careful first month, the floor rule** (2026-11-24, a research round;
   `verification/zoo/stage45_tier_2015_first_month.txt`). Shuffled 2015-19 years (2,000 runs; blown / median from $50,000,
   $48,806, $48,998): without the tier 2.7% / $11,641, 10.8% / $8,714, 7.2% / $9,350; with it 0.8% / $11,386, 6.3% /
   $7,033, 3.8% / $8,136: the same cut as on 2020-25. Strong breaks only from a fresh start until the first +$500 /
   +$1,000: 2020-25 fresh 2.5% / 2.1% lost against 2.7%, but 2015-19 1.1% against 0.8% and medians $1,700-2,800 lower:
   not used. The floor: the prop firm trails it from end-of-day balances, and the guard's high-water mark is each day's
   starting balance (the last end of day), so it matches.

52. **Half days: never held over the weekend** (2026-11-24; `verification/zoo/stage46_half_days.txt`). The torture
   script cut sessions at 13:15 (the Friday after Thanksgiving, Christmas Eve) with a trade open: it was held into the
   next session, which on a real half day is Sunday evening, with only NinjaTrader's session-close exit in the way.
   Now, MNQ and gold: out 5 minutes before the session's end from the trading-hours template (13:15: the 13:10 open;
   COMEX's 13:45: the 13:40 open), by 13:10 on those two dates whatever the template says, and a trade still open after
   any other early close goes out on the next bar (Pine: the calendar and the next bar). Each case has a test that
   fails without it. Half days were never in the research (complete sessions only); from the raw 2015-2025 NQ: 16
   trades, +$353 at 1 contract, PF 1.48: they trade as any day.

53. **One contract off early** (2026-11-24, a research round; `research/zoo/scale_out.py`,
   `verification/zoo/stage47_scale_out.txt`). With 2-3 contracts, one off at 0.5-2x the $200 stop, the rest as shipped:
   median $16,582 to $13,426-15,744, 25th percentile $11,321 to $8,527-11,558, the TradingView window $9,796 to
   $6,948-8,524; none lost either way. Rejected: the early contract is cut from the trades that reach 2.5x.

54. **The day stop's level again** (2026-11-24, a research round; `verification/zoo/stage48_day_stop_level.txt`). With
   the add and the +$3,500 step in: $400 / $500 cut the median to $15,256 / $15,419 and the 25th percentile to $8,987 /
   $9,365 (shipped $600: $16,582 / $11,321); $700 no different; $800 +$157 median but more fresh shuffled years blown
   (6.6% against 6.3%). $600 stays.

55. **A second gap check at 09:35** (2026-11-24, a research round; `research/zoo/gap_second_check.py`,
   `verification/zoo/stage49_gap_second_check.txt`). When the 09:30 bar does not qualify, the 09:35 close the gap's
   way by 3-10% of the average range -> in at 09:40: 2-19 more trades a year, but median $15,870-16,430 against
   $16,582, the 25th percentile and the TradingView window lower at every setting. Rejected.

56. **A second extra contract on very strong breaks** (2026-11-24, a research round; `bench.run(add2_at)`,
   `verification/zoo/stage50_second_add.txt`). Another contract at 1.75-4 sigma past the band (it only matters while
   trading 1): at 1.75 the median $16,994 and the window +$10,746, but 2.25-3.0 lower the 25th percentile or the
   median, and shuffled years blow more accounts from $48,998 (14.8-14.9% against 14.5%) for $35-195 of median. Not
   shipped: the extra size lands where an account is most fragile.

57. **A bar-quality filter** (2026-11-24, a research round; `noise` bar_pos / bar_n,
   `verification/zoo/stage51_bar_quality.txt`). A band entry only when the signal bar (or the half hour) closed in the
   top half / third / fifth of its own range (a short mirrored): 2.9-7.7% of starts lost, median $4,724-11,237 against
   $16,582, the window +$2,949-8,634. Rejected: the weak-closing breaks still pay. The most trades a day (27, 33) and a
   break-even for the gap trade (it has none: its stop stays at the 09:30 open) need nothing new.

58. **A second stop step** (2026-11-24, a research round; `noise` lad_r / lad_lock,
   `verification/zoo/stage52_stop_ladder.txt`). Once a band trade closes 1.25-1.75R up, the stop to entry + 0.3-0.6R:
   the pooled starts better (1.5R / +0.5R: median $16,939, 25th percentile $11,898; none lost; the window unchanged)
   and 2020-25 shuffled years blown 5.6% against 6.3% fresh, but 2015-19 flat to worse ($48,998 7.5% against 7.2%),
   4 of 12 years down $400-480, about +$125 a year a contract. Not shipped: too small and uneven for a new live order
   rule; re-check with live data.

59. **Another target for later entries** (2026-11-24, a research round; `noise` late_at / late_tp,
   `verification/zoo/stage53_late_target.txt`). 1.5 / 2.0 / 3.0R for band entries after 11:00-13:00: median
   $15,411-16,484 against $16,582 and the TradingView window $7,824-9,496 against $9,796. Rejected: afternoon breaks
   reach 2.5R often enough before 15:55.

60. **The gap trade's stop at the prior close; no gap trade on a wild open** (2026-11-24, a research round; `gap_go`
   stop_pc / max_bar, `verification/zoo/stage54_gap_stop_wild_open.txt`). The prior-close stop: lower median, window
   and dev. Skipping the gap trade when the 09:30 bar's range is over 1.5-1.75x its 14-day average: the trades' PF up
   on every set and the window +$125-151, but the account median never above $16,582 ($15,364-16,555) and the 25th
   percentile up and down between neighbours. A near miss, not shipped.

61. **The two near misses together: shipped** (2026-11-24, a research round; `verification/zoo/stage55_ladder_wild_open.txt`).
   The second stop step (58: a close 1.5R up moves the stop to entry + 0.5R) with the wild-open gap skip (60: no gap
   trade when the 09:30 bar's range is over 1.75x its 14-session average). Combining two near misses risks fitting
   noise, so the bar was every gate on both periods. 104 starts: none lost, median $16,582 to $16,931, 25th percentile
   $11,321 to $12,040, the window +$9,796 to +$9,921 (PF 4.25 to 4.43), PF up on dev, unseen NQ and live (ES flat).
   Shuffled years, blown from $50,000 / $48,806 / $48,998: 2020-25 6.3 / 18.9 / 14.5% to 5.0 / 17.2 / 12.7%, 2015-19
   2.7 / 11.5 / 7.2% to 2.3 / 10.8 / 6.5%, medians higher in all six. By year at 1 MNQ: 8 of 12 up, +$2,553 in all
   (about $220 a year; 2015, 2017, 2022 down $217-354). Neighbours (ladder 1.25-1.75R / +0.4-0.6R, skip 1.5-2.0x):
   none lost, the 25th percentile and the window up in all six, the median $16,019-16,937 (three below $16,582). Small
   and not certain: by period (section 68) the 2015-19 starts' 25th percentile is $546 lower ($5,256 against $5,802),
   the 2020-25 one $870 higher; fewer accounts blown in the shuffled years of both. Shipped:
   `LadderAt` 1.5, `LadderLock` 0.5, `GapMaxBar` 1.75 (NinjaTrader and Pine, trade for trade; 0 switches each off).

62. **The target again, with 61 in** (2026-11-24, a research round; `verification/zoo/stage56_target_with_ladder.txt`).
   2.0 / 3.0 / 3.5R against 2.5R: 3.0R the same median ($16,929) and a higher 25th percentile ($12,680) but the window
   +$7,590 against +$9,921; 2.0 and 3.5 lower. 2.5R stays.

63. **Break-even again, with 61 in** (2026-11-24, a research round; `verification/zoo/stage57_break_even_with_ladder.txt`).
   0.3R: median $14,917, 25th percentile $8,803; 0.5R: 3.8% of starts lost. 0.4R stays.

64. **The hard stop again, with 61 in** (2026-11-24, a research round; `verification/zoo/stage58_hard_stop_with_ladder.txt`).
   $175: median $15,624, the window +$8,294; $225: 3.8% of starts lost. $200 stays.

65. **The move cap and the range rule again, with 61 in** (2026-11-24, a research round;
   `verification/zoo/stage59_move_cap_range_with_ladder.txt`). Cap 1.0 / 1.2 and range 0.6 / 0.7: every one lower on
   the median and the 25th percentile (range 0.7: the window +$179, the rest lower). 1.1 and 0.65 stay.

66. **A second stop step for gold** (2026-11-24, a research round; `mk_search.carry` be_lock,
   `verification/zoo/stage60_gold_stop_step.txt`). Once up 1-2x the risk, the stop to entry + 0.3-1.0x: 2009-17 up to
   +$20 a year at 1 MGC, but 2018 - Mar 2025 $164-209 a year against $284 at every setting. Not shipped.

67. **The extra contracts again, with 61 in** (2026-11-24, a research round;
   `verification/zoo/stage61_add_news_with_ladder.txt`). The strong-break add at 1.25 sigma and the big-news add from 5x
   lift the median ($17,529 / $17,745) but lower the 25th percentile ($11,742 / $11,863 against $12,040): more size for a
   weaker tail. 1.75 sigma and 8x no better. 1.5 sigma and 6x stay.

68. **A walk-forward of 61** (2026-11-24, a research round; `research/zoo/walkforward_61.py`,
   `verification/zoo/stage62_walkforward_61.txt`). By period, fresh starts: 2015-19 median $13,058 to $13,639 but the
   25th percentile $5,802 to $5,256 (every setting with the rules lowers it there); 2020-25 median $17,530 to $18,453,
   25th percentile $14,215 to $15,085. Settings picked on 2015-19's median (ladder 1.25 / 0.4, skip 1.75) beat no rules
   on 2020-25; picked on its 25th percentile, no rules. Kept, as a judgment call; `LadderAt` 0 and `GapMaxBar` 0 go
   back to the earlier rules.

69. **61's two halves by period** (2026-11-24, a research round; `verification/zoo/stage63_61_halves.txt`). The skip
   alone: 2015-19 $14,007 / $5,407, 2020-25 $17,224 / $14,111 (median / 25th percentile); the step alone: $13,269 /
   $4,994, $18,476 / $14,987; the pair: $13,639 / $5,256, $18,453 / $15,085; neither: $13,058 / $5,802, $17,530 /
   $14,215. Neither half alone beats the pair; the pair stays. A fixed-point wild-open threshold is not stationary
   (NQ 4,000 to 21,000): the ratio stays.

70. **Extra checks in the first hour** (2026-11-24, a research round; `noise` extra_checks,
   `verification/zoo/stage64_extra_first_hour_checks.txt`). 10:15 (with or without 10:45): 7.3-10.9% of 2020-25
   starts lost. 10:45 alone: none lost, 2015-19 and the window up, but 2020-25 median $17,304 / 25th percentile $13,288
   against $18,453 / $15,085. The half-hour checks stay.

71. **Counter-trend breaks on gap days** (2026-11-24, a research round; `noise` trend_gap_k,
   `verification/zoo/stage65_counter_trend_on_gap_days.txt`). Breaks against the trend on days that opened 1.0-2.0x the
   average gap the break's way: 1.5x better in both periods but the window -$413 (PF 3.88), and 1.0x / 2.0x lower in one
   period each. A lone peak: not shipped.

72. **The noise area's lookback** (2026-11-24, a research round; `noise` sig_n,
   `verification/zoo/stage66_band_lookback.txt`). 10 / 20 / 30 sessions instead of 14: each better on 2015-19 and lower
   on 2020-25 (10: median $17,627 against $18,453; 20 and 30 lose 1.8% / 5.5% of 2020-25 starts). 14 stays.

73. **Holding the gap trade into a same-way band entry** (2026-11-24, a research round;
   `verification/zoo/stage67_hold_gap_into_band.txt`). Joined only when the 10:00 check agrees: +$223 / +$249 a year,
   but that decision would need the 10:00 close at 09:50 (hindsight). The tradeable version (hold every gap trade to
   the 10:00 check): 2015-19 -$137 a year, 2020-25 +$81. The 09:55 exit stays.

74. **The VWAP stop only until 11:00** (2026-11-24, a research round; `noise` vwap_until,
   `verification/zoo/stage68_vwap_stop_until.txt`). Better on both periods' medians and 25th percentiles at 10:30 /
   11:00 and fewer shuffled-year accounts blown in 5 of 6 cases, but only 6 of 12 years up and about $50 a year a
   contract; the window unchanged. Too small for a live change; not shipped. (A small-gap band reference: section 33's
   open-alone band lost accounts, and on small gaps the open and the prior close nearly coincide: not run.)

75. **Calendar effects** (2026-11-24, a research round; `verification/zoo/stage69_calendar_effects.txt`). Turn of the
   month, month ends and starts, options expiry, quarterly expiry, the days around holidays and the weekdays: every
   bucket weak in one period is fine in the other (last day of the month PF 0.46 on 2015-19, 1.40 on 2020-25; quarterly
   expiry 0.51 / 1.95), so nothing to skip. Fridays are above the average in all three sets, but one more contract on
   them loses 1.9% of starts. Nothing used.

76. **Yesterday's trend day and the opening half hour** (2026-11-24, a research round;
   `verification/zoo/stage70_trend_day_and_opening_range.txt`). No bucket weak in both periods (every PF 1.31+). Band
   trades after a wild first half hour (over 1.4x its average range) are strong in all three sets (PF 1.96 / 2.00 /
   8.49), but one more contract on them helps only 2015-19 (median +$1,186) and is flat on 2020-25. Not shipped.

77. **Live drift and gold beside MNQ** (2026-11-24, a research round; `verification/zoo/stage71_live_drift_gold_pairing.txt`).
   Since July 2026 the rules have run better than their history (PF 3.57 against 1.62-1.63; 0.70 trades a day against
   0.94-1.04), so no degradation, but a full year should look like the history (PF about 1.6, losing months like July).
   Gold and MNQ days correlate +0.04 / +0.11: gold diversifies; nothing to change.

78. **Slippage and fees with 61 in** (2026-11-24, a research round; `verification/zoo/stage72_slippage_fees_with_61.txt`).
   Up to 3 more ticks on every entry and stop, and $1.00 a side: no start lost in either period; the 2020-25 median
   $17,136 at +3 ticks. Section 61 leads more as fills worsen (2015-19 25th percentile $4,661 against $3,901 at +3 ticks).

79. **The band entry as a limit** (2026-11-24, a research round; `noise` limit_in,
   `verification/zoo/stage73_band_limit_entry.txt`). A limit at the signal close instead of a market order: 2020-25
   25th percentile $12,838 against $15,085 (the missed breaks are the runners), 2015-19 and the window a little higher.
   Market entries stay.

80. **Gold by the news spike** (2026-11-24, a research round; `verification/zoo/stage74_gold_by_news_spike.txt`). Big-news
   days (6x+): 2 trades on 2015-19 and 9 on 2020-25 with opposite results: no size rule. 3-6x loses in both but on 23
   trades in all (section 43's after-the-fact bucket). Nothing to change.

81. **The trend's slope** (2026-11-24, a research round; `noise` slope_n / slope_mode,
   `verification/zoo/stage75_trend_slope.txt`). The 20-session average rising / falling over 3-10 sessions, with or
   instead of the close past it: median $8,075-15,314 against $13,639 / $18,453 and the window about +$2,700 against
   +$9,921; alone, 5.5% of 2020-25 starts lost. The slope lags the first breaks of a move. Rejected.

82. **A two-check confirmation** (2026-11-24, a research round; `noise` confirm2,
   `verification/zoo/stage76_two_check_confirmation.txt`). Entries only when the close was past the band at the check
   before too: 1.8% of 2020-25 starts lost, medians $10,394 / $12,976 against $13,639 / $18,453, the window +$7,312.
   Rejected.

83. **The guard's level with 61 in** (2026-11-24, a research round; `verification/zoo/stage77_guard_level_with_61.txt`).
   Shuffled years: a $2,000 guard blows 0.4-1.0 points fewer accounts in 5 of 6 cases for about 8% less median; $1,250
   blows more everywhere. $1,500 stays; $2,000 is the user's risk choice (`CushionGuard`), not an improvement.

84. **A hysteresis band on the size steps** (2026-11-24, a research round; `verification/zoo/stage78_step_hysteresis.txt`).
   Stepping down only below +$1,500 / +$3,000 (up at +$2,000 / +$3,500): medians $48-292 higher but more accounts
   blown in all six shuffled-year cases (fresh 2020-25: 5.7% against 5.0%). Rejected: the steps stay symmetric.

85. **A contract fewer after two losing days** (2026-11-24, a research round; `verification/zoo/stage79_streak_step_down.txt`;
   on the real sequence, since shuffled days have no streaks). Medians $12,126 / $15,471 against $13,639 / $18,453 and
   the 25th percentiles $1,221 / $3,060 lower: the strategy recovers right after its losing runs. Rejected.

86. **A contract more after two losing days** (2026-11-24, a research round; `verification/zoo/stage80_streak_step_up.txt`).
   2015-19 median $15,869 against $13,639, but 1.8% of 2020-25 starts lost. Rejected: size after losses is how an
   account near its floor goes under.

87. **The gap trade's minimum gap again, with 61 in: 0.6x** (2026-11-24, a research round;
   `verification/zoo/stage81_gap_min_size.txt`). 0.6x the 14-session average gap instead of 0.5x: better on every gate
   in both periods (medians $14,028 / $18,980 against $13,639 / $18,453, 25th percentiles $5,324 / $15,811 against
   $5,256 / $15,085) and the window +$10,063; 0.55x agrees; fewer shuffled-year accounts blown in all six cases; 9 of
   12 years up, about $54 a year a contract. One setting's default, no new code: shipped (`GapK` 0.6, Pine "Gap at
   least").

88. **The gap stop cap again** (2026-11-24, a research round; `verification/zoo/stage82_gap_stop_cap.txt`). 25 points:
   medians and the window up, both 25th percentiles down; 35: mixed. 30 points stays.

89. **The gap trade's opening body again** (2026-11-24, a research round; `verification/zoo/stage83_gap_min_body.txt`).
   2% / 4% of the average range instead of 3%: both medians lower in both periods. 3% stays.

90. **61's settings again after 87** (2026-11-24, a research round; `verification/zoo/stage84_61_recheck_after_87.txt`).
   The wild-open skip at 1.5 / 2.0x and the stop step at 1.25 / 1.75R: each lowers at least one period's median. 1.75x
   and 1.5R / 0.5R stay.

91. **A walk-forward of 87** (2026-11-24, a research round; `verification/zoo/stage85_walkforward_87.txt`). Picked on
   2015-19 alone (median, or median + 25th percentile), the minimum gap is 0.6x, the shipped value, and it beats 0.5x on
   2020-25 ($18,980 / $15,811 against $18,453 / $15,085). Section 87 holds out of sample.

92. **The first half of 2025** (2026-11-24, a research round; `verification/zoo/stage86_2025_h1.txt`). +$682 at 1 MNQ
   (an average half-year: $3,940): March -$808 and June -$544 on wider, choppier days; every setup weaker, none failed
   alone; the strong-break contracts 9 of 9 won. No rule known in advance avoids it (the weekly loss limit, 44, was
   rejected). Nothing to change: a weak half-year is part of the history's PF of about 1.6.

93. **A monthly loss limit** (2026-11-24, a research round; `verification/zoo/stage87_monthly_loss_limit.txt`). No new
   entries for the month once it is down $1,000 / $1,500 / $2,000: 2020-25 medians $15,740-17,836 against $18,980, and
   $1,500 loses 1.8% of starts. The recovery days come right after the bad ones. Rejected.

94. **Protecting gains with a tighter day stop** (2026-11-24, a research round; `verification/zoo/stage88_profit_protection.txt`).
   $400 from +$5,000 / +$7,500: medians lower and no fewer fall-backs. Rejected. Starts that reached +$5,000 fell back
   under +$3,500 in 4 of 37 / 6 of 55 cases and none was lost.

95. **Gold around holidays** (2026-11-25, a research round; `verification/zoo/stage90_gold_holidays.txt`). No gold trade on
   a half day in 16 years; the days before / after holidays are 16 trades with opposite results by period. Nothing to
   change.

96. **MNQ after holidays and the history guard** (2026-11-25, a research round;
   `verification/zoo/stage91_after_holiday_guard.txt`). The day after a holiday is above average in both periods (PF
   3.17 / 1.84); the guard's worst real window misses 4 weekdays (limit 5), so it blocks no real day, after a holiday or
   not.

97. **Contract roll weeks** (2026-11-25, a research round; `verification/zoo/stage92_roll_weeks.txt`). The 8 days before a
   quarterly expiry are weaker in both periods (PF 1.04 / 1.37 against 1.74 / 1.68) but profitable; skipping them helps
   2015-19 and costs 2020-25 $1,792-2,020 of median. Rejected.

98. **The most trades a day again, with 61 and 87 in** (2026-11-25, a research round;
   `verification/zoo/stage97_gold_pine_and_max_trades.txt`). 5 a day: mixed (2020-25 median -$331, 25th percentile
   +$333); 3: lower everywhere. 9 stays. Gold's Pine inputs match MgcOvernightCarry.cs one for one.

99. **The last entry check again, with 61 and 87 in** (2026-11-25, a research round;
   `verification/zoo/stage98_last_entry.txt`). 13:30: lower everywhere; 14:30: 2020-25 median +$117 but its 25th
   percentile -$1,451 and 2015-19's median -$1,171. 14:00 stays.

100. **The trend length again, with 61 and 87 in** (2026-11-25, a research round; `verification/zoo/stage99_trend_length.txt`).
   15 sessions: both medians and the window lower; 25: 2020-25 25th percentile -$4,429. 20 stays.

101. **The band width again, with 61 and 87 in** (2026-11-25, a research round; `verification/zoo/stage100_band_width.txt`).
   0.95 / 1.05 sigma: lower on every number in both periods and the window. 1.0 stays.

102. **The break-even lock again, with 61 and 87 in** (2026-11-25, a research round;
   `verification/zoo/stage101_break_even_lock.txt`). +1 / +4 / +6 points: +4 helps 2015-19 but costs 2020-25 $2,057 of
   median; the others lower. +2 points stays.

103. **The size steps again, with 61 and 87 in** (2026-11-25, a research round; `verification/zoo/stage102_size_steps.txt`).
   2 from +$1,750 / +$2,250 and 3 from +$3,000 / +$4,000: every one lowers 2020-25's median. +$2,000 / +$3,500 stay.

104. **The mild-news skip again, with 61 and 87 in** (2026-11-25, a research round; `verification/zoo/stage103_news_skip.txt`).
   2-2.5x / 2.5-3.5x / 2-3.5x: every one lowers both periods' medians (2.5-3.5x lifts the window +$2,488, a gain the
   history does not hold). 2-3x stays.

105. **The target's half-steps, with 61 and 87 in** (2026-11-25, a research round;
   `verification/zoo/stage104_target_half_steps.txt`). 2.25R: lower everywhere; 2.75R: 2015-19 up, 2020-25 and the
   window down. 2.5R stays.

106. **Strong breaks only after a stop-out** (2026-11-25, a research round; `noise` reentry_min,
   `verification/zoo/stage105_reentry_after_stop.txt`). After a stop the same day, re-entries only 1.0-2.0 sigma past the
   band: medians $7,194-14,260 against $14,028 / $18,980. The re-entries pay. Rejected.
107. **Contracts by the day's range** (2026-11-25, a research round; `research/zoo/range_sizing.py`,
   `verification/zoo/stage106_range_sizing.txt`). The 14-session average range against its median over the year before.
   One contract fewer over 1.4-2.0x: 2015-19 medians -$1,294 to -$3,148. One more under 0.9x: +$1,458 / +$681, but
   one more on random days at the same rate gives +$734 / +$561, and both are inside that range: it is size, not the
   range. From 0.95x, 5.5% of 2020-25 accounts lost. Rejected. (A band exit at the checks is already in: every check
   to 15:00 moves the stop to the band, and a close back inside exits; after 15:00 the stop holds until 15:55, see 116.)
108. **Gold's settings by period** (2026-11-25, a research round; `research/zoo/gold_recheck.py`,
   `verification/zoo/stage107_gold_recheck.txt`). Gold alone, $ a year a contract, 2009-17 / 2018 - Mar 2025: shipped
   $361 / $286 (PF 2.02 / 1.84). The move at 1.25 / 1.35x: $327 / $445, $318 / $478 (better on one period, worse on the
   other); 1.65-2.0x lower on at least one. Confirmed over 10 / 20 minutes: lower on both. Out 13:45-14:45: 14:15 best
   on 2009-17, 14:00 +$21 on 2018-25. The settings were chosen on these years, so this checks they hold in each half:
   they do. No change.
109. **Gold's stop and its move's reference by period** (2026-11-25, a research round; `gold_recheck.py --stop`,
   `verification/zoo/stage108_gold_stop_reference.txt`). With the 14:15 exit, $ a year a contract, 2009-17 / 2018 -
   Mar 2025: the 60% stop $361 / $286; 70-80% $215-252 / $333-368; 40-50% $290-320 / $312-322: mixed, 60% stays. The
   move from the 13:30 bar's close: $374 / $351, but 13:20 and 13:40 are lower on 2009-17: a spike, under the bar for a
   change. No change.
110. **Gold and MNQ on the same day** (2026-11-25, a research round; `research/zoo/gold_mnq_same_day.py`,
   `verification/zoo/stage109_gold_mnq_same_day.txt`). Gold enters at 08:35, before MNQ, so no gold rule can use
   MNQ's day; the other way, MNQ's day (1 contract) after gold is stopped by 09:30 / still open: 2015-19 $30.6 / $22.8,
   2020-25 $14.6 / $59.3 (13 / 19 days open): opposite by period, too few days. The two days' $ barely move together
   (correlation 0.04 / 0.11); both lose on 22% / 26% of gold days, the worst such day -$582 a contract, inside the
   $600 day stop plus a gold loss. Nothing to use. Found on the way: gold wins only 9% of its trades (316 in 2009 -
   Mar 2025): losers $19.5 a contract on average (83% stopped by 09:30), winners $405. Now in "Running it" step 9.
111. **Gold in again after an early stop** (2026-11-25, a research round; `research/zoo/gold_reentry.py`,
   `verification/zoo/stage110_gold_reentry.txt`). Once, on the first close past the signal close by 09:00 / 09:30 /
   10:00, out at 14:15. With a stop past the extreme since the stop-out the re-entries make $131-277 a year a contract on
   2009-17 but -$33 to +$21 on 2018-25; with the first trade's stop the reverse (-$43 to -$67 / +$44 to +$105). Each
   version fails one period, and the worst gold day deepens (to -$156 to -$268). Rejected.
112. **The gold signal's shape** (2026-11-25, a research round; `research/zoo/gold_signal_shape.py`,
   `verification/zoo/stage111_gold_signal_shape.txt`). Known at the 08:30 close (the 08:35 open is the fill, so not a
   filter): the first 15 minutes' run against the overnight move, and the signal close in the 08:20-08:35 range. By
   terciles both flip between periods (the weakest run tercile PF 0.57 on 2009-17 is the best on 2018-25 at 5.59; the
   low close tercile 0.17 / 2.51), and each holds 1-7 winners. Nothing used.
113. **The band trades after the morning gap trade** (2026-11-25, a research round; `research/zoo/gap_won_add.py`,
   `verification/zoo/stage112_gap_won_add.txt`). Band trades the same way as a gap trade that won: PF 2.43 / 2.49
   (2015-19 / 2020-25) against 1.54 / 1.59 with no gap trade, but ES 1.09. One contract more on them: medians -$925 /
   +$96, inside a placebo's range. After a gap loss PF 1.03 / 1.36 (live 15.5 on 13 trades): no skip. Nothing used.
   The overnight range: section 177 (the NQ 1-minute data does hold the overnight hours).
114. **The opening volume** (2026-11-25, a research round; `research/zoo/open_volume.py`,
   `verification/zoo/stage113_open_volume.txt`). The 09:30-10:00 volume against its 14-session average for the band
   trades: no order that holds (the low tercile best on 2015-19 at PF 1.73, worst on 2020-25 at 1.39). The gap trade
   looks far better on high 09:30-10:00 volume (PF 3.97 / 2.27), but that is hindsight (the trade's own bars); with only
   the 09:30 bar's volume, known at entry, it is gone (over 1.2x 2.04 / 1.68 against 2.15 / 1.69). Nothing used.
115. **Out on a stretched day** (2026-11-25, a research round; `noise` exh_k, `research/zoo/exhaustion_exit.py`,
   `verification/zoo/stage114_exhaustion_exit.txt`). A band trade in profit closed once the day's range reaches 1.5 /
   1.75 / 2.0x its 14-session average: medians -$1,841 / -$1,365 / -$1,036 (2015-19) and -$551 / -$522 / -$225
   (2020-25); 2.5x and up never changes a trade. Stretched days keep running. Rejected.
116. **Checks that only manage the trade** (2026-11-25, a research round; `noise` exit_checks,
   `research/zoo/exit_checks.py`, `verification/zoo/stage115_exit_checks.txt`). The shipped checks run 10:00-15:00 every
   30 minutes; after 15:00 the stop holds to 15:55. Extra checks that move the stop and exit but never enter: after
   15:00 (15:15-15:45) almost no change; every 15 minutes from 12:00 / 10:00 medians -$302 / -$1,209 (2015-19) and -$319
   / -$889 (2020-25). Rejected (section 12 was entries and exits together).
117. **Out late without follow-through** (2026-11-25, a research round; `noise` late_flat / late_mode,
   `exit_checks.py --late`, `verification/zoo/stage116_late_flat.txt`). At 14:30 / 15:00 / 15:30, out if the trade is a
   small winner under the break-even distance, under it at all, or every trade. 15:00 small winners: 2015-19 +$158,
   2020-25 +$14 (p25 -$145), the window -$129; 15:30 every trade: 2020-25 +$924 but 2015-19 -$1,432; the rest lower on
   both. Rejected; 15:55 stays.
118. **The band on gap-trade days** (2026-11-25, a research round; `research/zoo/gap_day_band.py`,
   `verification/zoo/stage117_gap_day_band.txt`). The 10:00 entries on days the gap trade traded are the band's best
   (PF 2.34 / 3.00, ES 1.89), so no later first check. The later entries on those days are weaker in all three history
   sets (1.27 / 1.45 / ES 0.86 against 1.59 / 1.64 / 1.41) but pay on NQ and were live 2026's best (PF 18.3, 13 trades);
   dropping them: medians -$1,219 / -$4,101. Nothing used.
119. **An anchored VWAP for the stop** (2026-11-25, a research round; `noise` vwap_anchor, `exit_checks.py --anchor`,
   `verification/zoo/stage118_anchored_vwap.txt`). The VWAP from the entry / signal bar in place of the session's from
   09:30: medians -$5,932 / -$5,054 (2015-19), -$4,495 / -$3,946 (2020-25), the window $5,218 / $6,981 against $10,063:
   it starts at the entry price and stops the trades out early. Without the VWAP in the stop 7.3% of 2020-25 starts are
   lost. Rejected; the session VWAP stays.
120. **The band's losses by stretch** (2026-11-25, a research round; `research/zoo/stretch_losses.py`,
   `verification/zoo/stage119_stretch_losses.txt`). Analysis only. The deeper past the band, the bigger a loser (-$28 /
   -$41 under 0.25 sigma to -$141 / -$185 at 1.5-2.5, 14-17% at the full hard stop) but the more winners (70% / 78%)
   and $ a trade ($81 / $90): the extra contract's case (30). The shallow third ($2 / $8 a trade) is section 27's
   finding again (a minimum stretch cost the median). Past 2.5 sigma: opposite by period, 15 / 16 trades. Nothing new.
121. **What a normal bad run looks like** (2026-11-25, a research round; `research/zoo/bad_runs.py`,
   `verification/zoo/stage120_bad_runs.txt`). harness.account's loop with the path kept (checked to match it start by
   start), fresh 50K starts, 2015-19 / 2020-25 medians (worst): fall from the high $2,051 / $2,771 ($3,250 / $4,790),
   cushion low $1,175 / $1,245 ($804 / $500), losing days in a row 6 / 8 (8 / 10), trading days without a new high 21 /
   19 (62 / 32), worst day -$772 / -$912 (-$1,085 / -$1,107), worst 5 days -$1,882 / -$2,252 (-$2,597 / -$3,179). MNQ
   alone, no cushion guard (as every account figure here). Now "Running it" step 12.
122. **The bad run with gold** (2026-11-25, a research round; `bad_runs.py --gold`, `verification/zoo/stage120_bad_runs.txt`).
   MNQ + gold (gold as harness.account's extra leg, checked start by start): losing days in a row 7 / 9 (worst 7 / 12),
   days without a new high 24 / 20 (66 / 36), the deepest fall $2,051 / $2,875 ($3,289 / $4,832); the worst days as MNQ
   alone. Gold's frequent small losses lengthen the losing runs. Step 12 now covers both.
123. **The bad run with the cushion guard** (2026-11-25, a research round; `bad_runs.py --guard`,
   `verification/zoo/stage120_bad_runs.txt`). The shipped guard modelled ($1,500: 1 contract, a quarter-cushion day
   stop, no gold; $1,000: strong breaks and the gap trade only, section 50's exact method). It barely changes the bad
   runs: the closest approach to the floor $804 -> $648 (2015-19: one contract recovers more slowly, days without a new
   high median 21 -> 27) and $500 -> $672 (2020-25); falls, losing runs and worst days about the same. Step 12 corrected
   (it said live lows "a little shallower").
124. **How long the size steps take** (2026-11-25, a research round; `bad_runs.py`, `verification/zoo/stage120_bad_runs.txt`).
   Fresh 50K, the guard on, trading days to the first close at +$2,000 / +$3,500: 2015-19 median 93 / 150 (20% never
   reach +$3,500 in 12 months), 2020-25 48 / 82 (all reach both). With gold: 79 / 141 (4% never reach +$2,000, 16%
   never +$3,500) and 41 / 77. Without the guard: 70 / 107 and 42 / 75. A live expectation, now in step 12.
125. **Accounts starting near the floor** (2026-11-25, a research round; `bad_runs.py --guard --start`,
   `verification/zoo/stage120_bad_runs.txt`). From $48,806 / $48,998 against a $48,000 floor, the guard on, 2015-19 /
   2020-25: lost 0.0% / 1.8% and 0.0% / 0.0% (as section 50's calendar check); the guard off again after a median 50 /
   31 and 38 / 21 trading days; +$2,000 after 164 / 105 and 150 / 85 (2015-19: 22% / 18% never in 12 months); the
   closest calls $36-113 above the floor. Now in step 12.
126. **A stricter last tier under $1,000** (2026-11-25, a research round; `research/zoo/near_floor_tiers.py`,
   `verification/zoo/stage121_near_floor_tiers.txt`). MNQ alone, calendar and 2,000 shuffled years per period, from
   $50,000 / $48,806 / $48,998. No gap trade under $1,000: 2020-25 safer (from $48,806 shuffled 6.5% -> 3.1%) but
   2015-19 riskier (4.7% -> 5.5%), medians lower in both. The first trade a day only: the reverse (3.9% / 9.0%).
   Opposite by period: rejected; the shipped tier (strong breaks and the gap trade) stays.
127. **The guard's day stop share** (2026-11-25, a research round; `near_floor_tiers.py --share`,
   `verification/zoo/stage122_guard_day_stop_share.txt`). The first check of the share itself, with the strong-only tier
   in: 0.15-0.35 of the cushion move shuffled-year losses by 0.3 points at most; 0.3 / 0.35 lose 1 of 49 2015-19 calendar
   starts from $48,806 (none at 0.25); 0.15 / 0.2 cut the near-floor medians ($4,669 against $6,230 on 2015-19). 0.25
   stays (`GuardDayStopShare`).
128. **The guard's strong-break stretch** (2026-11-25, a research round; `near_floor_tiers.py --stretch`,
   `verification/zoo/stage123_guard_stretch.txt`). Under $1,000, strong breaks from 1.0-2.0 sigma (section 50 varied
   only the $ level): 1.0 / 1.25 riskier in both periods; 1.75 safer on 2015-19 (shuffled from $48,806 2.9% against
   4.7%) but riskier on 2020-25 (7.8% against 6.5%, calendar 5 of 55 lost); 2.0 the same 2020-25 risk at lower
   medians. 1.5 stays (`GuardStrongOnlyStretch`).
129. **The guard's levels by period** (2026-11-25, a research round; `near_floor_tiers.py --levels`,
   `verification/zoo/stage124_guard_levels.txt`). The guard from $1,250: more profit in both periods for up to 0.3
   points more shuffled risk (not taken: risk first); from $1,750 / $2,000: a little less risk for $370-1,130 less
   median. Strong only from $1,250: 2020-25 safer (6.5% -> 5.1%) but 1 of 49 2015-19 calendar starts lost from $48,806;
   from $750 riskier in both. $1,500 / $1,000 stay (`CushionGuard`, `GuardStrongOnlyBelow`).
130. **The extra contract and the news rule with the guard in** (2026-11-25, a research round; `near_floor_tiers.py
   --extras`, `verification/zoo/stage125_extras_with_guard.txt`). The extra contract from 1.25-2.0 sigma or off: shuffled
   risk flat, 1.5 at or near the best median in both periods. Without the mild-news skip 2015-19 calendar starts are
   lost 4.1% fresh and 14-16% near the floor: essential. No 6x contract: a little safer on 2020-25 only, lower medians
   in both. Skip 1.75-3x / 2-4x: opposite by period or lower medians. No change.
131. **The size steps with the guard in** (2026-11-25, a research round; `near_floor_tiers.py --steps`,
   `verification/zoo/stage126_steps_with_guard.txt`). Earlier steps (+$1,500 / +$3,000): more profit for a little more
   risk; later (+$2,500 / +$4,000): the reverse. 3 from +$3,000: the same shuffled risk, +$70-194 shuffled median, but
   lower calendar medians (as 103); 3 from +$4,500: lower medians. +$2,000 / +$3,500 stay.
132. **The day stop with the guard in** (2026-11-25, a research round; `near_floor_tiers.py --day-stop`,
   `verification/zoo/stage127_day_stop_with_guard.txt`). $400 / $500: lower medians in both periods at the same risk.
   $700 / $800: 2020-25 calendar higher (+$980 / +$1,455 fresh), 2015-19 lower (-$443 / -$274), a little more 2020-25
   shuffled risk (1.5% -> 1.7%), as section 54 found. $600 stays.
133. **Gold's effect on the risk, by period** (2026-11-25, a research round; `near_floor_tiers.py --gold`,
   `verification/zoo/stage128_gold_shuffled.txt`). Shuffled years with the guard, gold as it trades live (no news
   rule, none while guarded): lost 0.4% / 4.6% / 2.5% against 0.4% / 4.7% / 2.6% (2015-19, fresh / $48,806 / $48,998)
   and 1.4% / 6.3% / 3.6% against 1.5% / 6.5% / 3.7% (2020-25); medians +$246-356 and +$620-716. Gold lowers the risk a
   little and adds profit on both periods. (bad_runs.py --gold uses harness.account's convention, which applies the
   news rule to gold; noted.)
134. **Gold's size, by period** (2026-11-25, a research round; `near_floor_tiers.py --gold PATH --gold-size`,
   `verification/zoo/stage129_gold_size.txt`). Gold always 1 MGC: the same risk as the steps for less profit; always 2
   / 3: +$12-283 of median for up to 0.3 points more risk in most cells. Gold stays on the steps (1 / 2 / 3).
135. **Gold while guarded** (2026-11-25, a research round; `near_floor_tiers.py --gold PATH --gold-guarded`,
   `verification/zoo/stage130_gold_guarded.txt`). 1 MGC while guarded but not under $1,000: +0.1 points of risk on
   every 2015-19 cell, mixed on 2020-25, about the same median. 1 MGC at any cushion: riskier on both (from $48,806
   5.1% / 6.8% against 4.6% / 6.3%). Gold's frequent small losses hurt a cushion being rebuilt. No gold while guarded
   stays.
136. **"The result" verified on the final code** (2026-11-25, a research round; `research/zoo/verify_result.py`,
   `verification/zoo/stage131_verify_result.txt`). Every figure in "The result" (the pooled starts, both periods, the
   table, the years, the TradingView window +$10,063 / 50 trades / PF 4.66) reproduces exactly after sections 107-135's
   default-off research parameters.
137. **The gap trade's exit by period** (2026-11-25, a research round; `research/zoo/gap_exit_by_period.py`,
   `verification/zoo/stage132_gap_exit_by_period.txt`). Out at 09:45 / 09:50: lower everywhere. 10:00: 2020-25 up
   (+$137, the window +$289), 2015-19 down (-$1,294). 10:05: the gap trade alone better on both (PF 2.04 / 1.90) but the
   accounts worse (-$1,846 / -$2,962): it blocks the band's best entries, the 10:00 ones on gap days (118). 09:55 stays.
138. **One more contract on the gap trade** (2026-11-25, a research round; `near_floor_tiers.py --gap-add`,
   `verification/zoo/stage133_gap_add.txt`). Medians up in both periods (+$533 to +$1,263) for the same or slightly
   more risk (2015-19 fresh shuffled 0.4% -> 0.7%). Against 5 placebos (one more on random trades at the same rate): it
   beats every one on 2015-19 but sits inside their range on 2020-25. One period only; otherwise just more size.
   Not shipped. (Sections 87 / 88 / 98 already cover the gap minimum, the stop cap and the trades a day by period.)
139. **Break-even, the hard stop, the move cap and the range rule by period** (2026-11-25, a research round;
   `research/zoo/risk_settings_by_period.py`, `verification/zoo/stage134_risk_settings_by_period.txt`). Sections 63-65
   were pooled. By period: break-even 0.3R lower on both, 0.5R loses 7.3% of 2020-25 starts; $175 lower on both, $225
   loses 7.3%; cap 1.0 up on 2020-25's median only (the window -$3,071), 1.2 lower on both; range 0.6 / 0.7 lower medians
   on both. All stay. Every shipped setting now has a by-period check (the index under "The result").
140. **Two settings at once** (2026-11-25, a research round; `research/zoo/pair_grids.py`,
   `verification/zoo/stage135_pair_grids.txt`). 3 x 3 grids by period, the shipped cell in the middle: break-even
   0.35-0.45R x the hard stop $190-210 (the 0.45R row loses 7.3% of 2020-25 starts; 0.35R cuts 2015-19; no cell better on
   both); the target 2.25-2.75R x the second stop step 1.25-1.75R (the shipped cell the best on 2020-25; 2.75R better
   on 2015-19 only). No interaction the one-at-a-time checks missed. Both stay.
141. **Two more pairs** (2026-11-25, a research round; `pair_grids.py k_move / range_trend`,
   `verification/zoo/stage136_pair_grids_2.txt`). The band width 0.95-1.05 sigma x the move cap 1.0-1.2: the shipped
   cell has the best 2015-19 median and window (cap 1.0 better on 2020-25 only). The range rule 0.6-0.7 x the trend
   15-25 sessions: the shipped cell has the best median in both periods. Four pairs now checked; both stay.
142. **The gap trade's pairs** (2026-11-25, a research round; `pair_grids.py gap_cap / body_bar`,
   `verification/zoo/stage137_gap_pairs.txt`). The gap 0.55-0.65x x the stop cap 25-35: 0.65x lifts both medians
   (+$222 / +$281 at cap 30) but 2015-19's 25th percentile and the window slip and 0.7x is lower (87): a near-miss, not
   shipped. The body 2-4% x the wild open 1.5-2.0x: the shipped cell the best on 2015-19's median and 2020-25's 25th
   percentile. Six pairs checked; all stay.
143. **The 0.65x near-miss with the guard** (2026-11-25, a research round; `near_floor_tiers.py --gapk`,
   `verification/zoo/stage138_gapk_guarded.txt`). Shuffled years by period: 0.65x lowers 2020-25's risk (fresh 1.5% ->
   0.8%, from $48,806 6.5% -> 5.5%) and lifts its medians, but on 2015-19 the risk is the same and the medians lower
   (-$32 to -$451). One period only: closed, 0.6x stays.
144. **Gold's pairs** (2026-11-25, a research round; `gold_recheck.py --pairs`, `verification/zoo/stage139_gold_pairs.txt`).
   The move 1.35-1.65x x the stop 50-70%: 1.5x / 60% the best on 2009-17 ($361 a year a contract); 1.35x better on
   2018-25 only ($478-503 against $286; more in total over 2009-2025, almost all after 2018). The confirmation 10-20
   minutes x the exit 14:00-14:30: 15 / 14:15 the best on 2009-17, 14:00 +$21 on 2018-25. Both stay.
145. **Gold at 1.35x on the account** (2026-11-25, a research round; `near_floor_tiers.py --gold PATH --gold-k`,
   `verification/zoo/stage140_gold_k_account.txt`). With MNQ and the guard, shuffled years: both MNQ periods' medians up
   (+$149 to +$772) at about the same risk. By year, though, 1.35x beats 1.5x in only 5 of 17 years and is lower in 12
   (all of 2009-14); 2024 alone is +$927 of 2020-25's +$965. A gain carried by a year or two: not shipped, 1.5x stays.
146. **The near-misses by year** (2026-11-25, a research round; `research/zoo/near_miss_years.py`,
   `verification/zoo/stage141_near_miss_years.txt`). 1 contract, 2015-2026, against the shipped: the move cap 1.0 up in
   5 of 12 years (-$1,667 in all), the stop step from 1.75R 3 of 12 (-$590), the gap 0.65x 7 of 12 but by little (-$206),
   the trend 15 2 of 12 (-$1,887). Every one loses money in total: the rejections stand.
147. **The strategy year by year** (2026-11-25, a research round; `research/zoo/year_profile.py`,
   `verification/zoo/stage142_year_profile.txt`). At 1 contract the band made money every year 2015-2026; its weakest
   were 2017 (PF 1.20, the calmest year, day range 0.78%) and 2025 H1 (PF 1.16, the worst month on record, March 2025
   -$1,104). The gap trade lost only in 2025 H1 (PF 0.96, -$42). A usual worst month: -$300 to -$620 a contract (band).
   Now in step 12.
148. **March 2025, the worst month** (2026-11-25, a research round; `research/zoo/march_2025.py`,
   `verification/zoo/stage143_march_2025.txt`). 35 trades, -$808 at 1 contract: nearly all short with the falling
   market, stopped again and again (6 full $200 stops, up to 7 trades a day), 8 of 12 days lost, none past -$412. Strong
   breaks only after a stop fixes the month (+$7) but costs $16,750 over 2015-2026 (up in 1 of 12 years); at most 2
   losers a day makes it worse; 3 is noise (+$65 in 12 years). Nothing to change: this is the cost of the strategy.
149. **The band in calm and wild markets** (2026-11-25, a research round; `research/zoo/calm_band.py`,
   `verification/zoo/stage144_calm_band.txt`). By the band's width at 12:00 (terciles per period): calm PF 1.59 / 1.97,
   at the hard stop 1% / 3%; wild PF 1.47 / 1.26 with the most hard stops (9% / 12%) but still $22 / $14 a trade. Calm
   markets are not the weak spot (2017's weakness is that year's); wild ones pay least, and sizing down there was
   section 107's loss. Nothing to use.
150. **A wider hard stop on wild days only** (2026-11-25, a research round; `risk_settings_by_period.py --widen`,
   `verification/zoo/stage145_hard_widen.txt`). The hard stop at 0.25 / 0.3x the 14-day range, never under 100 points,
   at most 125 / 150: 2015-19's median up (+$905 to +$1,548) but every version loses 7.3% of 2020-25 starts (as $225 in
   139). Rejected; $200 stays.
151. **A tighter hard stop on calm days only** (2026-11-25, a research round; `risk_settings_by_period.py --tighten`,
   `verification/zoo/stage146_hard_tighten.txt`). 0.2 / 0.25x the 14-day range, at most 100 points, at least 75 / 85:
   both medians lower in every version (-$289 to -$2,020), the window lower; break-even and the target shrink with the
   stop and cut the winners. With 150: the flat $200 beats a scaled stop either way.
152. **A scaled stop alone** (2026-11-25, a research round; `noise` hard_stop_only, `risk_settings_by_period.py
   --stop-only`, `verification/zoo/stage147_stop_only_scaled.txt`). The hard stop at 0.2-0.3x the 14-day range within
   75-150 points, break-even / the target / the stop step kept on $200: no version loses a start in either period. The
   best, 0.25x within 75-150: medians +$1,109 / +$851, 25th percentiles -$30 / +$65, the window -$63; its neighbours
   mixed. A candidate: a grid around it, the years, shuffled years with the guard and the walk-forward come next.
153. **The scaled stop's grid and years** (2026-11-25, a research round; `research/zoo/stop_only_grid.py`,
   `verification/zoo/stage148_stop_only_grid.txt`, `stage148_stop_only_years.txt`, `stage149_stop_only_best_years.txt`).
   27 cells (0.2-0.3x, 70-80 / 140-160 points): none loses a start, 2015-19's median up in all, 2020-25's in 24; 0.3x
   within 70-150 raises all four numbers (medians +$747 / +$1,238). But by year it is up in only 5 of 12 (2022 alone
   +$1,795 of +$2,616; about +$75 a year otherwise), the window -$63. A one-year gain needing new order code: not
   shipped; the flat $200 stays, `hard_stop_only` documented (default off).
154. **The scaled stop with the guard** (2026-11-25, a research round; `near_floor_tiers.py --stopcell`,
   `verification/zoo/stage150_stopcell_guarded.txt`). Shuffled years by period: higher medians but more risk (2015-19
   fresh 0.4% -> 0.7%, from $48,806 4.7% -> 5.3%; 2020-25 fresh 1.5% -> 1.8%). With 153's years: closed, $200 stays.
155. **Long against short** (2026-11-25, a research round; `research/zoo/long_short.py`,
   `verification/zoo/stage151_long_short.txt`). The band's longs and shorts: PF 1.53 / 1.55 (2015-19), 1.77 / 1.54
   (2020-25), each up in 11 of 12 years; the trend filter puts it on the year's side (2022 the shorts' +$6,106, 2023 the
   longs' +$5,871). The gap trade pays both ways on NQ. Nothing to use.
156. **Ready for Monday Nov 30** (2026-11-25, a research round; `verification/zoo/stage152_nov30_readiness.txt`). The
   files sent on Nov 24 differ from the repo only in two header comments; every MNQ and gold default, the half-day
   13:10 and the history guard match step 11 and the Pine inputs. One stale text fixed: gold's description said
   "held to 13:30" (it exits at 14:15, as coded). No reinstall needed.
157. **The gap trade's sides by year** (2026-11-25, a research round; `research/zoo/gap_sides.py`,
   `verification/zoo/stage153_gap_sides.txt`). With / against the 20-session trend: opposite by period (PF 1.77 / 2.27
   on 2015-19, 1.81 / 1.59 on 2020-25), each up in 10 of 12 years at nearly equal totals; long / short up in 10 / 11 of
   12. Nothing to filter.
158. **The band by entry check, by year** (2026-11-25, a research round; `research/zoo/check_times.py`,
   `verification/zoo/stage154_check_times.txt`). Every check from 10:00 to 14:00 pays in both periods; the strongest
   10:00 and 13:30 (up in 11 of 12 years), the weakest 14:00 (PF 1.29 / 1.18, 6 of 12), still positive (and section 99
   found dropping it costs). Nothing to change.
159. **Missing bars in the data** (2026-11-25, a research round; `research/zoo/data_gaps.py`,
   `verification/zoo/stage155_data_gaps.txt`). 2015-19 and ES: none. 2020-25: 4 days, each a real exchange halt (the
   market-wide circuit breakers of March 9, 12, 16 and 18 2020, 15 minutes each); live 2026: 2026-10-30 lacks the
   14:55 bar. The strategy keys on bar times, and no trade on those days was mis-timed. The data is clean.
160. **Halts and missing bars live** (2026-11-25, a research round; `verification/zoo/stage156_live_halts.txt`, by
   reading MnqCleanBand.cs). Resting stops fill at the reopen (possible slippage); the 09:55 and 15:55 exits are "at or
   after", so a missing bar only delays them; a missing check bar skips that check, and because each check's sigma
   needs all 14 prior sessions, it stays off for 14 sessions (the research model does the same). Advice: reload the
   chart's history after a day with a feed drop or a halt (step 11). A code fix (10 of 14 sessions) noted, not made.
161. **Sigma from 10 of 14 sessions** (2026-11-25, a research round; `noise` sig_min,
   `verification/zoo/stage157_sigma_min_sessions.txt`). The fix for 160 measured: every set's trades identical (no day
   differs), so neutral on the backtests; live it keeps a check working after a missing bar. Gold has the same rule but
   reports it in its status. To be built into MnqCleanBand.cs and Pine with a missing-bar parity test.
162. **The missing-bar fix shipped** (2026-11-25, a research round; `verification/zoo/stage158_sigma_fix_shipped.txt`).
   `SigmaMinSessions` 10 (NinjaTrader; Pine "Sigma needs at least"): each check's sigma from the sessions that have
   that bar, at least 10 of the 14, so one missing bar (a halt, a feed drop) no longer turns a check off for 14
   sessions; an Output line names any check still off. Neutral on every backtest ("The result" exact); parity tests
   with a missing 10:00 bar for NinjaTrader and Pine.
163. **The other bars it needs, live** (2026-11-26, a research round; `verification/zoo/stage159_other_missing_bars.txt`,
   by reading MnqCleanBand.cs). A missing 09:30 bar makes the 09:35 open the day's open (the bands, the moves and the
   gap all measured wrong, silently; the gap trade itself skips): to fix (no trades that day). Missing news bars make
   the news rule "n/a" (trades normally): to add a warning. The trend and the average range use complete sessions
   only: safe. Monday Nov 30's prior close is Wednesday's, as in every backtest.
164. **A missing 09:30 bar: no trades that day** (2026-11-26, a research round;
   `verification/zoo/stage160_missing_open_bar.txt`). NinjaTrader and Pine: a session whose first bar is not 09:30
   places no trade and stays out of the history ("NO TRADING TODAY" on the dashboard, an Output line); an Output line
   also warns when an ETH chart's news bars are incomplete. No backtest can change (every day starts at 09:30); parity
   tests with the 09:30 bar removed.
165. **A normal week** (2026-11-26, a research round; `research/zoo/weekly_activity.py`,
   `verification/zoo/stage161_weekly_activity.txt`). About 4 trades on 2 of 5 days a week; only about half the weeks
   end up (52%; 45% live), the typical week small, the profit from fewer big weeks; live 2026 had 32% of weeks without
   a trade (7-8% in the history). Now in step 12.
166. **Gold after holidays** (2026-11-26, a research round; `mk_search.carry` ref_min,
   `verification/zoo/stage162_gold_holiday_windows.txt`). Gold's 14-session average needs every session's move, and 133
   holiday sessions lack the 08:20 or 13:25 bar, so gold sits out the 14 sessions after each (15% of sessions; live and
   the backtests agree, and the status line says so). Averaging over 10-12 of 14: 4-5 more trades a year that break
   even (2018-25 worse, 11 of 17 years down). Not shipped.
167. **The live order path** (2026-11-26, a research round; `verification/zoo/stage163_order_path.txt`). A cancelled or
   rejected stop and the target's OCO are covered by tests. Probed: a rejected entry is safe; a rejected 15:55 exit left
   the position open overnight (the "exiting" flag silences every later guard), and a partial entry whose rest never
   fills stopped the bot from trading again. Both to fix in the order handling, with tests.
168. **The order-path fixes** (2026-11-26, a research round; `verification/zoo/stage164_order_path_fixed.txt`).
   MnqCleanBand.cs: a refused exit is sent again at the next bar ("Exit retry"), so a refused 15:55 exit can no longer
   hold a position overnight; a part-filled entry's unfilled rest is cancelled, so the bot keeps trading. Tests for both
   on the NinjaTrader stand-in; no backtest trade changes.
169. **Gold's order path** (2026-11-26, a research round; `verification/zoo/stage165_gold_order_path.txt`). The same two
   gaps in MgcOvernightCarry.cs: a refused 14:15 exit held the position overnight (closed next day by its stop), and a
   part-filled entry's unfilled rest stopped all later gold trades. A refused entry is safe. To fix as in 168.
170. **Gold's order-path fixes** (2026-11-26, a research round; `verification/zoo/stage166_gold_order_fixes.txt`). As 168
   in MgcOvernightCarry.cs: a refused exit is sent again, a part-filled entry's rest is cancelled, now in both
   strategies even when the filled part is already out (most gold trades stop on their entry bar). Tests for both; no
   backtest trade changes.
171. **Restarts and reconnects with a trade open** (2026-11-26, a research round; `verification/zoo/stage167_reconnects.txt`,
   by reading the code). Both strategies start "wait until flat" and do not adopt the account's position, so after a
   restart or a long disconnect mid-trade the real position keeps its broker-side stop and target but gets no time
   exit from the strategy. Not testable here; a manual check added ("Running it" step 13).
172. **Pine's status table** (2026-11-26, a research round). Pine had no on-chart status; on a TradingView chart without
   extended hours its news rule is silently off (it trades the mild-news days NinjaTrader skips). Now a top-right table:
   Setup (OK / NOT READY / NO TRADING TODAY: no 09:30 bar), the news rule ("n/a - turn on extended hours"), any check
   that is off. No trade changes; a test reads the table. The TradingView section now says to turn on extended hours.
173. **TradingView against NinjaTrader: a checklist** (2026-11-26, a research round). Pine's costs checked ($0.62 a
   side, 1 tick of slippage on every fill: the research's figures). The six differences by design (extended hours, the
   target's first bar, size from the account vs the Strategy Tester, costs set in the Properties tab, the data at the
   roll, broker events) are now listed under "TradingView", so a mismatch can be told apart from a bug.
174. **The user's TradingView charts, trade by trade; the bands as level lines** (2026-11-26, a research round;
   `verification/zoo/stage168_tv_window_trades.txt`). The Pine script run on the live set (regular hours, as the user's
   chart) gives the same days, sides and exits as the user's TradingView charts for Oct 5 - Nov 20 (Oct 5's four longs,
   Oct 14's target, Oct 15-16, Oct 20, Oct 22, Oct 30, Nov 5, Nov 9's gap long, Nov 13, Nov 16, Nov 19-20); only the
   sizes differ, by the Strategy Tester's start (checklist item 3). The user's chart is regular hours ("news n/a"), so
   it trades two news days NinjaTrader skips: Oct 22 (+$1,001 at 3 contracts) and Nov 5 (+$1,496 at 3); Sep 16 (-$40)
   too. In this window the news rule would have given up about $2,450 at these sizes; it was chosen on 2015-2025 and
   kept (one window is not a test), but the TradingView number for this window is that much above what the live bot
   would have made. The plotted bands drew a diagonal from each day's 15:00 check to the next day's 10:00 check; now
   each check's level is held until the next check and the line breaks between sessions (display only, no trade
   changes; a test checks the held levels and the break).
175. **A live-against-backtest checker** (2026-11-26, a research round; `research/live_check.py`,
   `tests/test_live_check.py`, `verification/zoo/stage169_live_check.txt`). After a session, NinjaTrader's trade export
   is checked against the rules the strategies keep (entry names and times, at most 3 contracts, no loss past the hard
   stop + 4 points of slippage, out by 15:55 / 14:15 and never overnight, at most 9 trades, the $600 day stop, the exit
   names, the safety-net exits flagged), and with a 1-minute bars export each day is matched to the reference trade by
   trade, in points (side, entry bar, entry and exit prices, the exit; a mild-news day says so; each band trade's
   stretch shows whether the cushion guard would take it). The reference reproduces the Pine run's trades on the live
   set (Oct 16, Nov 13, Nov 20; Nov 5 a news day). A synthetic export tests it: a clean day matches at +0.00 points
   and is not flagged; a manual trade, a 120-point loss, a 15:58 exit and a news-day trade are flagged.
176. **The pre-open move and the band trades** (2026-11-26, a research round; `research/zoo/preopen_align.py`,
   `preopen_add.py`, `verification/zoo/stage170_preopen_move.txt`). The move from 08:29 to 09:29 (known before the
   open, every day, not only news days; section 14 traded it on news days). Band trades the move's way are better than
   those against it in both periods (PF 1.79 / 1.79 against 1.28 / 1.44; 9 of 11 years, not 2024 or 2025), but the
   trades against it still make money (+$4,382 / +$10,383 a contract), and in the live 2026 months the trades against
   it did better (14 trades). On the account with the guard: one more contract on the trades the move's way is no
   better than one more on random band trades at the same rate (shuffled-years medians $11,941 / $16,581 against
   placebos $11,648-12,258 / $16,010-16,575 from $50,000), with more accounts lost (0.4% to 0.8%, 1.5% to 2.4%): it
   is only more size. No band trade against the move lowers the median in both periods ($11,322 to $8,538, $15,582 to
   $11,622) and loses more of the near-floor calendar starts in 2020-25 (1.8% to 14.5%, 0% to 7.3%). Both rejected;
   nothing changes.
177. **The overnight range** (2026-11-26, a research round; `research/zoo/overnight_range.py`,
   `verification/zoo/stage171_overnight_range.txt`). Section 113 said the overnight range could not be tested; it can
   (the NQ 1-minute data holds 18:00-09:29, `zoo/overnight.py`). Band trades entering beyond the overnight high (a
   long) / low (a short) against inside it: PF 1.52 / 1.77 (2015-19), 1.64 / 1.55 (2020-25), ES 1.25 / 1.49; 90% of
   band trades are beyond, and the inside ones (83 / 109) are better in 5 of 11 years. The gap trade: 2.04 / 1.99,
   1.62 / 1.79. No side holds across the periods: nothing to filter or size on. Nothing changes.
178. **The wrong chart trades nothing** (2026-11-26, from the user's setup screenshots: MgcOvernightCarry added from
   Control Center > Strategies with Instrument MNQ DEC26, 1-minute bars, 5 days to load, Sim101, Highest end-of-day
   balance 0). Both strategies already did nothing on a non-5-minute chart, silently (the chart's "WRONG CHART" text
   was never drawn); neither checked the instrument, so the gold strategy on 5-minute MNQ would have traded MNQ (with
   gold's rules, beside MnqCleanBand on the same account). Now MnqCleanBand trades only MNQ and MgcOvernightCarry only
   MGC (not NQ / GC: 10x the risk a contract), on 5-minute bars; anything else trades nothing, prints "WRONG
   INSTRUMENT" / "WRONG CHART" once in the Output window and shows it on the chart. Tests: both strategies on the
   other's instrument, on the full-size contract and on 1-minute bars (no trades, one message), and on the right
   chart (trades). "Running it" step 4 and 9 now say to add each from its own chart and check the Data Series.
179. **A third guard tier deep near the floor** (2026-11-26, a research round; `research/zoo/deep_tier.py`,
   `verification/zoo/stage172_deep_tier.txt`). Under $500 above the floor one hard stop is 40% of what is left. Under
   $300 / $500 / $700: the gap trade only (a 30-point stop), or no trade at all; shuffled years from $50,000 /
   $48,500 / $48,806 / $48,998. The gap trade only under $500: lost 4.7% to 2.1% / 6.5% to 5.0% from $48,806
   (2015-19 / 2020-25) and 2.6% to 1.2% / 3.7% to 3.4% from $48,998, medians $487 / $598 and $293 / $91 lower; from
   $48,500 no better in 2020-25 (14.2% to 14.3%). No trade under the line loses nothing by construction, but only by
   parking the account: under $300 14% / 17% of the runs from $48,806 are parked within the year (against 4.7% /
   6.5% lost without the line), so most parked accounts would have climbed back; trading one again brings the risk
   back. Neither is a clear gain over the shipped two tiers (a smaller loss share for a lower median, mostly in
   2015-19); not shipped. A pause line stays the user's own decision (stop the strategy by hand under a level).
180. **No trading on FOMC days: shipped** (2026-11-26, a research round; `research/zoo/fomc_days.py`,
   `verification/zoo/stage173_fomc_days.txt`). The Fed's scheduled 14:00 statement days (`research/fomc_dates.csv`,
   published a year ahead, so no hindsight). The shipped trades on those days lose in every set: PF 0.02 (2015-19, 16
   trades, -$819 a contract), 0.40 (2020-25, 32, -$793), ES 0.11 (7), live 2026 0.56 (5); 10 of 11 years lost (2022
   +$262). Almost all are entries before 14:00 (the morning breaks fail while the market waits for the statement).
   No trading on those days, on the account with the guard (shuffled years, from $50,000 / $48,806 / $48,998):
   2015-19 lost 0.4% / 4.7% / 2.6% to 0.4% / 3.8% / 2.1%, medians $11,322 / $7,580 / $8,414 to $11,810 / $8,008 /
   $8,835; 2020-25 lost 1.5% / 6.5% / 3.7% to 1.3% / 5.8% / 3.4%, medians $15,582 / $11,551 / $12,272 to $16,201 /
   $11,922 / $12,872; the calendar starts also better or equal. Skipping as many random days (5 draws): medians
   $9,430-11,472 / $5,631-7,800 / $6,418-8,600 and $14,376-15,581 / $10,029-11,355 / $10,905-12,066, all under the
   FOMC skip's. Flat before 14:00 or no entry after 13:00 on those days does almost nothing (the losses come earlier).
   Shipped in MnqCleanBand.cs and the Pine script ("FOMC days: no trades", on; the dates as an editable list from
   2011 to Nov 2027, federalreserve.gov's calendar, the 2027 dates tentative until confirmed): no trades that day, the
   day kept in the history; the chart says "FOMC day: no trades today". Next: 2026-12-09. Each year add the next
   year's dates (step 11). Tests: NinjaTrader and Pine against the reference (the list's days and three traded days
   as FOMC days), the default lists equal the csv; live_check.py says so on an FOMC day. Gold is unchanged (section
   181).
181. **Gold on FOMC days** (2026-11-26, a research round; `verification/zoo/stage174_gold_fomc.txt`). Gold's trade is
   held to 14:15, through the 14:00 statement, but it fires on only 9 of 113 FOMC days in 2009 - Mar 2025: 2009-17
   4 trades +$419 (one +$453 winner in 2011), 2018-25 5 trades -$74 (all small stops). Too few to tell, and the
   periods disagree: gold keeps trading FOMC days. Nothing changes.
182. **ISM days (10:00)** (2026-11-26, a research round; `research/zoo/ism_days.py`,
   `verification/zoo/stage175_ism_days.txt`). The ISM manufacturing number comes out at 10:00, as the first check
   fires (`research/ism_dates.csv`: the first business day of February-December, by rule). ISM days as a whole make
   money: PF 2.10 (2015-19, 72 trades) and 1.14 (2020-25, 59); no trading on them lowers the median in both periods
   ($11,322 to $9,115, $15,582 to $15,219 from $50,000) and is no better than skipping as many random days. The 10:00
   entry on those days is weak (PF 0.94 / 0.06 / ES 0.45) but is only 13 / 5 / 2 trades (-$71 / -$85); without it the
   loss share falls in 2015-19 (4.7% to 3.6% from $48,806) and rises in 2020-25 (6.5% to 7.0%). Not FOMC's case:
   nothing changes.
183. **The days next to an FOMC day** (2026-11-26, a research round; `research/zoo/fomc_neighbours.py`,
   `verification/zoo/stage176_fomc_neighbours.txt`). The day before: PF 2.09 (2015-19, 23 trades), 0.67 (2020-25, 51;
   4 of 6 years down), ES 1.80: the periods disagree; skipping it helps 2020-25 (lost 6.5% to 5.0% from $48,806,
   median $11,551 to $11,814) but not 2015-19 (median $11,322 to $11,048 from $50,000). The day after: PF 1.62 /
   1.99 / ES 1.64, as good as any day; skipping it costs in both periods. Nothing changes: only the statement day
   itself (section 180) is skipped.
184. **Jobs-report (NFP) days are already the news rule's** (2026-11-26, a research round;
   `verification/zoo/stage177_nfp_overlap.txt`). The 08:30 volume spike sees every NFP day in 2015-25 (none n/a): 41 of
   58 (2015-19) and 48 of 63 (2020-25) are big-news days (6x and up: a contract more), 3 each mild (no trades), the
   rest as usual. A separate NFP rule would re-test the news rule (sections 15, 104); not run. CPI and the other 08:30
   releases are the same case.
185. **A warning before the FOMC list runs out** (2026-11-26, a research round). Section 180's list ends with the last
   date entered (now Nov 17 2027); past it the FOMC skip would stop without a word. From 30 days before the list's
   last date (or with an empty list), MnqCleanBand's chart says "ADD NEXT YEAR'S FOMC DATES (the list ends ...)" and
   the Output window says so once. No effect on the trades; a test checks the warning, its silence on the shipped
   list and with the skip off, and that the trades do not change.
186. **"The result" with the FOMC skip** (2026-11-26, a research round; `zoo/verify_result.py --fomc`,
   `verification/zoo/stage178_result_fomc.txt`). Every number in "The result" recomputed with no trades on FOMC days:
   still none of 104 fresh starts lost; median $17,032 to $17,899, 25th percentile $12,433 to $12,810, 10th $3,526 to
   $4,097; every year but 2022 a little higher; the TradingView window unchanged. The table now shows these numbers
   (the earlier ones kept beside them).
187. **ES as a confirmation for the band entries** (2026-11-26, a research round; `research/zoo/es_confirm.py`,
   `verification/zoo/stage179_es_confirm.txt`). Where NQ and ES overlap (Nov 2020 - Jul 2024), at each NQ band entry
   was ES past its own band the same way? The opposite of a confirmation holds: NQ breaking alone (ES inside its band)
   PF 2.47 ($51 a trade, 122 trades) against 1.56 ($28, 237) with ES along, in both halves (2020-22 2.35 / 1.45,
   2023-24 2.61 / 1.67) and each year 2021-24. So no ES filter (removing the NQ-alone entries: median $17,943 to
   $14,388). One more contract on the NQ-alone entries: median $17,598 to $17,907 from $50,000, inside five placebos
   of as many random band trades ($17,050-18,400), with a little more lost (1.8% to 1.9%). Only 3.7 years of overlap
   and a second data series live. Nothing changes.
188. **A smaller hard stop for late entries** (2026-11-26, a research round; `noise` late_hard_at / late_hard,
   `research/zoo/late_hard.py`, `verification/zoo/stage180_late_hard.txt`). $100 / $150 instead of $200 for band
   entries after 11:30 / 12:30 (break-even, target and the stop step still on $200). Every variant is lower in both
   periods: band PF 1.56 / 1.66 to 1.50-1.53 / 1.59-1.65, shuffled-years medians from $50,000 $11,810 / $16,201 to
   $10,550-11,047 / $14,519-15,959; the loss share moves both ways by a few tenths. The tighter stop is hit by the
   noise before the trade works. ES unchanged (its band stop is always inside $200). Rejected; $200 stays.
189. **What the worst days share** (2026-11-26, a research round; `research/zoo/worst_days.py`,
   `verification/zoo/stage181_worst_days.txt`). The 20 worst traded days per period at 1 contract (FOMC and mild-news
   days left out, as the strategy skips them): -$5,880 (2015-19) and -$7,668 (2020-25). In both periods they are
   mostly short days (65% against 39% of all traded days; longs 25% against 59%) with more trades (median 4 against 2)
   and a little wider ranges (1.11-1.12x the 14-day average against 1.03-1.04x); weekday, big-news days and the gap
   trade look like any day. Overall the shorts pay as the longs do (section 155), so this is about how short days
   lose: several entries in a falling, swinging market. A candidate for the next rounds: fewer re-entries or a smaller
   day stop on short days, tested by period with a placebo. Descriptive; nothing changes.
190. **Fewer re-entries on short days** (2026-11-26, a research round; `research/zoo/short_day_cap.py`,
   `verification/zoo/stage182_short_day_cap.txt`). Section 189's candidate. On days whose first band trade is short:
   at most 2 / 3 band entries, or at most 2 losing band trades. Every variant cuts profitable trades: at most 2 costs
   $3,850 / $6,935 a contract (2015-19 / 2020-25), medians from $50,000 $11,810 to $8,825 and $16,201 to $13,689,
   below the placebo (the same cap on random days: $10,460-10,968 / $13,957-15,384); at most 3 and 2 losers also
   lower in both periods. The re-entries on short days pay for themselves; the bad short days are their price, and the
   day stop already bounds them. Rejected; nothing changes.
191. **live_check.py on a real NinjaTrader export; the defaults audit** (2026-11-26, a research round;
   `verification/zoo/stage183_live_check_real_export.txt`). The checker run end to end on the real MNQ 12-26 1-minute
   export (Jun 28 - Oct 16 2026) with a trades file in NinjaTrader's format for the last 25 sessions: all 22 trades
   matched at 0.00 points, none flagged, none on one side only. Two fixes: an exact match on a short printed "-0.00"
   (now "+0.00"); that export has no volume, so the news rule cannot be read from it, and the checker now says so (a
   mild-news day would show as reference-only trades). Also checked: every MnqCleanBand default equals the Pine input's
   and the "Defaults" paragraph (trend 20 ... FOMC skip on); gold's as the user's screenshot. Test added.

192. **The news straddle from a short trading video: rejected** (2026-11-30, from a video the user sent;
   `research/news_straddle.py`, `verification/zoo/stage184_news_straddle.txt`). The idea: one minute before a release,
   a buy-stop N points above and a sell-stop N below, target +50 points (+$3,000 on 3 NQ), the other side's order as
   the stop. Rules fixed before running; NQ 1-minute 2015-2025, 324 releases with dates in the repo (125 jobs reports,
   116 ISM, 83 FOMC; CPI has no date source here). As shown (30 / 50 points): mean -2.6 points per release, PF 0.84,
   even with no slippage and the target taken first whenever a bar covers both; -7.1 (PF 0.64) with the stop first;
   -4.9 to -13.3 with 2-5 points of slippage a stop fill, which news minutes really cost. Both sides filled on 19-21%
   of releases (35-38% since 2020), losing up to 120-140 points. The same shape at today's price level (0.10% /
   0.17%) is +1.8 points (PF 1.19) only with no slippage and the best-case order, and below zero in every other
   line (-1.9 to -15.8). Nothing kept: the 30-point straddle was wider than the news move in 2015-19 (3% both-sided)
   and is now too narrow (38%); the video shows the releases where it worked. The bot keeps sitting out mild-news
   mornings and FOMC days.

193. **The Asia / London session sweep from a short video, all day and with the inverse gap: rejected** (2026-11-30,
   from a video the user sent; `research/zoo/session_sweep_allday.py`, `tjr(..., cof=)` in `research/zoo/strats.py`,
   `verification/zoo/stage185_session_sweep_allday.txt`). The video: wait for a London or Asia session high / low to
   be swept, a change in order flow (a break of structure or an inverse fair value gap), a continuation into a fair
   value gap or equilibrium, confirmation, target the other highs / lows; every weekday, NASDAQ and S&P. Section 17
   tested this model in the New York morning; new here are the inverse gap as the trigger (`cof` "ifvg" / "either")
   and entries until 12:00 or 15:00. Grid fixed before running, 48 variants (Asia / London levels only; trigger bos /
   ifvg / either; equilibrium or gap; stop at the retrace or the sweep; the first or second draw as target): PF > 1 on
   dev NQ in 26, unseen NQ in 10, ES in 7, the live MNQ months in 3, **all four in none**. Median PF by trigger: bos
   1.04 / 0.79 / 0.69 / 0.22 (dev / unseen / ES / live), ifvg 1.09 / 0.77 / 0.84 / 0.49; the longer window is no
   better (0.98 / 0.79 / 0.65 / 0.36 to 15:00). Not used. (The same video maker's other two videos: Nasdaq's planned
   23-hour stock session changes stock hours, not CME futures, which the bots trade; nothing to change.)

194. **The prior day's value area (market profile): rejected** (2026-11-30, the user: "need more ideas and more
   innovations"; `research/zoo/value_area.py`, `verification/zoo/stage187_value_area.txt`). Never tested here before.
   The prior session's volume profile from its 5-minute bars (bins of 0.02% of price), the point of control and the 70%
   value area; one trade a day, the stop capped at 100 points ($200 on 1 MNQ), out at 15:55. Grid fixed before running,
   30 variants: the 80% rule (open outside, 1 / 6 / 12 closes back inside, target the far edge or the POC, two stops,
   until 14:00 / 15:00), fading a poke outside the value area on days that open inside, and acceptance (outside the
   whole first hour, trade its way at 10:30). PF > 1 on dev NQ in 6, unseen NQ in 6, ES in 21, live MNQ in 9; **all
   four in none**. Median PF dev / unseen / ES / live: 80% rule 0.81 / 0.85 / 1.40 / 0.74 (works on ES only); fade 1.12
   / 0.70 / 0.71 / 0.16; acceptance 1.24 / 0.98 / 0.93 / 1.06 (2015-19 only). Not used.

195. **The same strategy on MES beside MNQ: rejected** (2026-11-30, a new idea for the user;
   `research/zoo/mes_beside_mnq.py`, `verification/zoo/stage188_mes_beside_mnq.txt`). Never tested before (35 tried
   gold / crude / the euro, 187 used ES only as a confirmation). The shipped band + gap strategy, no FOMC days, on ES
   at $5 a point, on the 458 sessions both sets have (2020-11 to 2024-07). Gate fixed before running: the MES leg PF > 1
   on both halves, and the account no worse. MES: 387 trades, PF 1.16, +$1,113 a contract (MNQ on the same days: 477,
   PF 1.69, +$14,438); to 2022-09 PF 1.52, **from 2022-10 PF 0.99 (-$55)**, so it fails. The two legs' days correlate
   0.29 (0.33 on days both traded), the worst day together -$703 against MNQ's -$734. The ES set's gaps (about 124
   sessions a year) leave no 12-month window for the account simulation. Not used; MNQ's edge is much the larger.

196. **A machine-learning filter on the band trades (meta-labeling): rejected** (2026-11-30, a new idea for the user;
   `research/zoo/meta_filter.py`, `verification/zoo/stage186_meta_filter.txt`, features in
   `stage186_meta_filter_features.csv`). Never tried here before. Per band trade, features known at entry (minute, side,
   stretch past the band in sigma, sigma against its 60-day median, the open gap, the move to entry, yesterday's return
   and range, the entry bar's range and volume, weekday, the trade's number in the day, the gap trade so far, the
   09:30-10:00 range); gradient-boosted trees or a logistic baseline, trained on 2015-19 only with time-ordered folds;
   skip the bottom 10 / 20 / 30% of scores (cutoff set on dev); frozen, then unseen NQ, ES and live. The baseline
   reproduces "The result" (865 / 1,067 / 299 / 49 band trades, PF 1.56 / 1.66 / 1.29 / 5.49). Gate fixed before
   running: net and PF up on unseen NQ and live and in both halves of 2020-25, and the account no worse. **All six
   versions fail**: dev improves a lot (in-sample), but unseen NQ net falls in every one ($27.8k-$30.8k against
   $32.1k) and live net in all six. The win / loss classifier ranks trades out of sample (AUC 0.66 unseen, 0.67 live)
   almost entirely through the stretch past the band, which the shipped extra contract on strong breaks already uses;
   the $ model is no better than the same pipeline on shuffled labels (rank correlation 0.044 against -0.02 to 0.08),
   and the regressor at 20% loses 3 unseen starts (0 shipped). Not used.

197. **Late-day momentum into the close (hedging demand): rejected** (2026-11-30, a new idea for the user;
   `research/zoo/late_momentum.py`, `verification/zoo/stage189_late_momentum.txt`, `stage189_late_momentum_check.txt`).
   Baltussen et al. 2021: the day's move so far predicts the rest of it, as option dealers hedge the same way into the
   close. Section 2 tested only the first half hour as the signal; the afternoon after the band's last entry was
   unused. Grid fixed before running, 24 variants (signal to 15:00 / 15:30, from the prior close / today's open, move
   above 0 / 0.3% / 0.6%, stop 40 / 80 points; in at the signal, out at 15:55): PF > 1 on dev in 16, unseen in 14,
   ES in 11, **live in 1**; one variant passed all four (15:00, from the open, move > 0.6%, stop 80: PF 1.21 / 1.12 /
   1.07 / 1.13), about what chance gives in 24. Checked further: with the FOMC skip it is PF 1.05 on 2020-25, losing
   in 2015, 2016, 2019, 2020, 2024 and 2025 (2018 alone made $7,936 of dev's $5,795); beside the shipped strategy
   (same sizes and day stop) the median 12 months rises (dev $14,090 to $18,786, unseen $19,067 to $21,429) but
   **3 of 55 unseen starts are lost** (0 shipped) and the unseen 10th percentile falls from $13,418 to $7,609. Not
   used: it fails the account rule.

198. **The shipped band on MNQ's London session: rejected** (2026-11-30, a new idea for the user;
   `research/zoo/london_band.py`, `verification/zoo/stage190_london_band.txt`). Never tested before (35 ran the band on
   other markets' main sessions; 176 / 177 used the overnight move and range only as filters). The 1-minute clock moved
   6.5 hours so 03:00-09:30 New York runs the shipped band unchanged (band from the 03:00 open and the prior London
   close, checks 03:30-07:30, $200 hard stop, break-even, target, trend), out at 09:25 or 08:25; it would add trades in
   hours the bot sits out and is flat before New York opens. Grid fixed before running: k 1.0 / 0.8 x out 09:25 / 08:25.
   Dev NQ PF 1.10 in all four (+$1,749 to +$2,071), but unseen NQ 0.73-0.85 (-$4,041 to -$8,844), ES 0.38-0.48 and live
   MNQ 0.36-0.60 (48-57 trades, -$567 to -$792). The band's edge is New York's session. Not used.

199. **The prior week's and month's high / low: nothing to use** (2026-11-30, a new idea for the user;
   `research/zoo/weekly_levels.py`, `verification/zoo/stage191_weekly_levels.txt`, `stage191_weekly_levels_account.txt`).
   Never tested before. Band trades (FOMC days off) by whether the entry is past the prior calendar week's (month's)
   high / low the trade's way. Rules fixed before running: skip a bucket only if PF < 1 on dev and unseen; one more
   contract only if PF is above the set's on dev, unseen and live, then the account test against random trades. No
   bucket is below 1 anywhere on NQ. Past the prior week: PF 1.67 / 1.71 / 27.2 live against 1.56 / 1.66 / 5.49 (ES
   1.07 against 1.29); the month the other way on dev (1.22). One more contract there: medians +$1,082 dev and +$1,332
   unseen, inside what the same rate (57%) of random band trades gives (dev $13,231-$15,840, unseen $19,071-$21,227),
   and **1 of 55 unseen starts lost** (0 shipped). It is size, not the level. Not used.

200. **The Sunday-evening open: rejected** (2026-11-30, a new idea for the user; `research/zoo/sunday_open.py`,
   `verification/zoo/stage192_sunday_open.txt`, `stage192_sunday_open_check.txt`). Never tested before. The weekend gap
   (the 18:00 Sunday open against Friday's close), traded inside the same CME day: in at 18:01, fade (target Friday's
   close) or go (the gap's way), stop 1x / 2x the gap (at most 100 points), out 20:00 Sunday or 09:25 Monday. Grid fixed
   before running, 24 variants: PF > 1 on dev 13, unseen 10, ES 12, live 17; two pass all four, the same trade (fade a
   gap of 0.4%+ to Friday's close, out 09:25 Monday; the 100-point cap makes the two stops one): dev 41 trades PF 1.66
   +$2,298, unseen 52 PF 1.10 **+$596 in 5.5 years** (2022 -$1,190), ES 35 PF 3.29, live 5 +$1,379. The smaller gaps
   lose on unseen NQ (0.79-0.82). Beside the shipped strategy (on Monday's date, before Monday's trades): dev median
   +$534, unseen **-$668** ($19,067 to $18,399) and the 10th percentile lower on both. About 9 trades a year with no
   edge since 2020. Not used.

201. **NQ against ES intraday (relative value): a real edge, too small for the account (section 210)** (2026-11-30, a new
   idea for the user; `research/zoo/nq_es_spread.py`, `verification/zoo/stage193_nq_es_spread.txt`,
   `stage193_nq_es_spread_recent.txt`). Never tested before (187 used ES only to confirm band entries). The spread: NQ's
   lead over ES since the 09:30 open; at the band's checks (10:00-14:00) past k x its 14-session average at that time,
   one dollar-neutral pair a day (1 MNQ against 2 x NQ / (5 x ES) MES), out at 15:55; both legs' fees and a tick of
   slippage a side. Grid fixed before running, 12 variants on the 458 sessions with both (2020-11 to 2024-07), halves
   to / from 2022-10. **Fading the lead loses in all six** (PF 0.37-0.69); **following it wins in five of six, in both
   halves, more the stronger the lead**: k 1.0 PF 1.12 (1.20 / 1.07), k 1.5 PF 1.34 (1.47 / 1.25, 215 trades,
   +$4,961), k 2.0 PF 1.83 (2.13 / 1.66, 132 trades, +$5,730). The last 60 days (Yahoo NQ=F / ES=F 5-minute, Sep 21 -
   Nov 25 2026, 34 sessions after the warm-up): follow k 1.0 PF 1.43 (27 trades), k 1.5 PF 1.51 (22, +$632), k 2.0 0.96
   (14); fade 0.30-0.80 throughout. Not a disguised market bet: its P/L correlates -0.11 with ES's day (PF 1.80 on ES
   down days, 1.07 up), 0.21 with the shipped strategy's day. Why not used yet: 3.9 years of paired data with no
   12-month window for the account test (the ES set's gaps), no live MES, and beside the shipped strategy at 1 contract
   each the drawdown rises from $1,474 to $2,244 for +$4,960 (profit per drawdown 9.8 to 8.6): weaker than the band, so
   it would have to run small. Next: more MES 1-minute history (NinjaTrader's Historical Data export of MES covers years),
   then the account test with the pair at 1 MNQ / 2 MES beside the shipped sizes.
   Robustness (a research round, `stage193_nq_es_spread_robust.txt`, fixed before running): follow with k 1.25 /
   1.5 / 1.75 x checks every 15 / 30 / 60 minutes: **PF > 1 in both halves in 9 of 9** (PF 1.20-1.65, +$3,711 to
   +$6,286); at k 1.5 / 30 minutes random sides on the same trades beat it 5.7% of 20,000 times and a bootstrap of its
   trades is below $0 in 5.7%. A plateau, not a spike, but the sample is still one 3.9-year stretch.
   MNQ alone on the same signal (long when NQ leads, short when it lags; `stage193_nq_es_lead_single.txt`): without
   a stop PF 1.18-2.02 but single trades of -$1,632 to -$2,700 on 1 MNQ (more than the $2,000 floor); with a 100-point
   stop PF 1.26-1.37, both halves above 1. Account check fixed before running (4,000 synthetic 12-month accounts drawn in
   5-day blocks from the 458 paired sessions, the shipped 1 / 2 / 3 steps on each day's P/L; an approximation with no
   intraday floor or day stop, so shipped alone shows a 2.4% breach where the real test shows 0): **MNQ alone fails
   badly** (breach 21.8-49.3%, daily correlation 0.25-0.32 with the shipped strategy: it is more of the same direction).
   The pair: k 1.5 at full size 15.0%; **k 2.0 at full size 4.2% (median $16,902 to $25,637), at half size 2.5% (median
   $21,409, p10 $5,274 to $8,763)**: the one shape worth the real account test once there is more MES history.
   The real account test is ready for the MES export (`research/zoo/nq_es_pair_account.py MES_*.txt`, pre-registered
   in its docstring: no more starts lost, median up, 10th percentile not lower, the pair PF > 1 in each half); a dry run
   on the ES set in NinjaTrader's format reproduces the numbers above. It needs real (unadjusted) MES prices.
   Forward paper-trading from 2026-11-30 with the rules frozen (`research/zoo/pair_paper.py <store dir>`: Yahoo
   NQ=F / ES=F 5-minute bars stored day by day outside the repo, every paper trade since Nov 30 listed), so a true
   out-of-sample record builds while the MES history is pending.
   A caution (`stage193_nq_es_concentration.txt`): the profit leans on a few big days. k 1.5: without its best 5 trades
   PF 1.12, without the best 10 PF 0.99; k 2.0: 1.45 and 1.19. By year (k 2.0) 2021 +$2,356, 2022 +$2,499, **2023
   -$695**, 2024 +$1,570; 20 of 35 months up, worst month -$775, worst trade -$465. A fat-tailed edge: it waits for
   the days one index runs away from the other, and needs the longer MES history before any money goes on it.
   **Built for a Sim forward test** (`ninjatrader/Strategies/MnqMesLeadPair.cs`, its own two-instrument stand-in
   `ninjatrader/tests/PairSim`, `tests/test_ninjatrader_pair.py`, 18 tests): the C# matches the reference pair for pair
   (date, side, sizes, both legs' entry and exit times and prices) on seeded synthetic data and on all 458 real
   2020-24 paired days (215 pairs at K 1.5, 132 at K 2.0, the research's counts). Out at the 15:55 bar's open (flat
   by 15:55; `run(..., exit_open=True)`: $4,914 / PF 1.34 and $5,586 / PF 1.82 instead of $4,961 and $5,730). Whole
   contracts, default 2 MNQ / 3 MES (close to the same dollars at Nov 2026 prices; the research's legs were fractional).
   Safety not in the research, all on: SimOnly (no orders unless the account's name starts with "Sim"), an emergency
   exit of both legs at -$1,000 open P/L (at $600 and 1 / 2 contracts it fired on 9 of 215 real pairs and cost about
   $1,200 gross), one leg filled and the other not by the next bar: the filled one closed, no pair after 14:00.

202. **The "81% win rate" opening-range breakout from a short video: rejected** (2026-11-30, from a video the user
   sent; `research/zoo/orb_small_target.py`, `verification/zoo/stage194_orb_small_target.txt`). The range of the
   first two 15-minute candles (09:30-10:00); a 15-minute close outside it, in its way; the stop at the range's other
   end; take profit 10 points (the video's chart and fills are MES: +$170-180 wins, -$545-565 losses on 4 contracts).
   Grid fixed before running, 8 variants (10 points or 0.13% of price; the range stop or capped at 100 points; entries
   until 12:00 or 15:45). **The win rate is real, the money is not**: 64-90% winners everywhere (88-90% on NQ with 10
   points), but PF 0.25-0.95 on every set and variant: dev NQ 0.45-0.89, unseen NQ 0.32-0.89, ES (the video's market)
   0.85-0.95, live MNQ 0.25-0.78; at 10 points on NQ one range-stop loss (up to -$2,005 on 1 MNQ) wipes out about 100
   wins. A high win rate with small wins and big losses is how this loses. Nothing kept.

203. **Order flow "absorption" from a short video: not testable on bars** (2026-11-30, from a video the user sent;
   `research/zoo/absorption.py`, `verification/zoo/stage195_absorption.txt`). Real absorption needs bid / ask volume
   (ticks with the aggressor side), which this repo does not have. The bar proxy, fixed before running (8 variants): a
   5-minute bar at a new high / low of the day with volume at least 2-3x and range at most 0.6-0.8x its time-of-day
   average, faded (stop past the bar, 1R / 2R). It almost never happens on 5-minute bars (0-12 trades in five years of
   NQ: heavy volume comes with a big range), so nothing to judge; the few trades lose. A fair test would need tick
   data with bid / ask (NinjaTrader's Tick Replay / Order Flow+ history). The same user's other video (a GitHub "day
   trader" skill pack for Claude) is for US stocks with no futures rules to test; its "replay the session 10,000 times"
   is what the fresh-start account runs here already do. Nothing changes.

204. **The lead pair on hourly bars and other index pairs: the hourly test cannot see it** (2026-11-30, a research
   round; `research/zoo/index_pairs_hourly.py`, `verification/zoo/stage196_index_pairs.txt`). Yahoo's hourly bars (Jul
   2024 - Nov 2026, after the ES set ends) for NQ / ES / YM / RTY, rules fixed before running (the lead from the 10:00
   close, hourly checks 11:00-14:00, out 16:00): NQ-ES follow PF 0.84 / 0.71 (k 1.5 / 2.0), every other pair 0.49-0.91.
   But the same hourly rules on the 2020-24 5-minute data, where docs 201's rules make PF 1.34 / 1.83, also lose (0.82 /
   0.77): the edge is in the lead from the 09:30 open, which hourly bars cannot measure, so this neither confirms nor
   refutes 201. On the last 60 days of 5-minute bars the other pairs lose (NQ-YM 0.77-0.90, NQ-RTY 0.87-0.93, ES-RTY
   0.65-0.71, YM-RTY ~0.7); only NQ-ES k 1.5 is above 1 (1.51). 201 still waits on MES history.

205. **4 / 5 / 6 contracts once the cushion is large: +51% median, no start lost; shipped as an option, OFF**
   (2026-11-30, the user: "more profitable"; `research/zoo/bigger_sizes.py`, `verification/zoo/stage197_bigger_sizes.txt`,
   `MnqCleanBand.cs` Step4At / Step5At / Step6At, `tests/test_ninjatrader_clean.py::test_clean_band_bigger_sizes_optional`).
   Never tested before (the user keeps 3 contracts). The $2,000 trailing floor locks at $50,000 once the account is
   $2,000 up; after that every dollar of profit is cushion. Fixed before running: the shipped strategy and account rules
   with 4 contracts from +$6,000, 5 from +$8,500, 6 from +$11,000; as the bot runs it, the strong-break and big-news
   contract up to that top and, above 3 contracts, the day stop $600 x contracts / 3 ($800 / $1,000 / $1,200). Pooled
   104 fresh 50K starts, 12 months:
   | schedule | lost | median | 25th pct | 10th pct | worst |
   |---|---|---|---|---|---|
   | shipped 1 / 2 / 3 | 0 | $17,899 | $12,810 | $4,097 | $1,437 |
   | + 4 from +$6,000 | 0 | $21,708 | $14,950 | $4,047 | $1,437 |
   | + 5 from +$8,500 | 0 | $24,679 | $16,167 | $4,047 | $1,437 |
   | + 6 from +$11,000 | 0 | $27,041 | $17,397 | $4,047 | $1,437 |
   Both periods gain (dev median $14,090 to $19,165, unseen $19,067 to $28,286). The smallest cushion at the end of any
   day at 4+ contracts: $2,664 (a big-news day at the 3-contract level; with a flat $1,200 day stop and the research's
   news cap at 3 it was $4,299). The sizes step back down by themselves when profit falls under a step. In the bot:
   Step4At / Step5At / Step6At, all 0 (off) by default; "Most contracts" now allows up to 6, and above 3 only as far as
   the steps are on (raising it alone never trades more than 3); NinjaTrader matches the reference trade for trade and
   contract for contract at 4, 5 and 6. Pine stays at 3. Check the account's own position limit before turning it on.
   With the gold carry on the same account (`research/zoo/bigger_sizes_gold.py`, `stage197_bigger_sizes_gold.txt`,
   fixed before running; gold first in the day, the scaled day stop across both): gold kept at 3 (as built) 0 of 104
   lost, median $18,736 (shipped with gold) to $27,910 at 6 contracts, p25 $13,146 to $17,208, p10 and worst unchanged
   ($4,275 / $1,420); gold scaled to 6 as well adds only +$527 at the median, so gold's strategy stays at 3.
   Plateau (fixed before running, `stage197_bigger_sizes.txt`): the steps earlier (4 / 5 / 6 at +$5,000 / 7,000 /
   9,000), later (+$8,000 / 11,000 / 14,000) and much earlier (+$4,000 / 5,000 / 6,000): 0 of 104 lost in all, medians
   $28,537 / $25,508 / $28,966 against the chosen $27,041, p10 $4,023-4,047. Not a knife edge; the chosen levels stay
   (the middle, with a cushion of at least 2x the 6-contract day stop before each step).
   What the bad stretches look like with it on (all 104 starts, `stage197_bigger_sizes.txt`): worst day -$2,214
   (shipped -$1,107; the day stop counts closed trades, so the last one can overshoot it), worst 5 days -$5,052
   (-$2,526), worst 20 days -$7,695 (-$3,766), deepest fall from a high -$9,579 (-$4,790): about twice as large, from
   a cushion that is by then $11,000+; none reaches the floor because the size steps back down as the profit falls.

206. **Docs 197's late-day trade only once the account is far ahead: rejected** (2026-11-30, a research round;
   `verification/zoo/stage198_gated_late.txt`, run inline with `research/zoo/bigger_sizes.py`'s account). 197 lost
   starts because it added risk near the floor; gated to +$6,000 or +$11,000 of profit it loses none, but it lowers
   the median every time (shipped sizes $17,899 to $17,113 / $17,663; with the 205 option $27,041 to $25,198 / $26,025)
   and the 25th percentile more ($17,397 to $11,385 / $14,426). Since 2020 it has no edge (PF 1.05); safe is not
   enough. Not used. (Written up 2026-12-04: the Nov 30 edit was lost to a failed shell command.)

207. **The "world champion's" two-candle momentum trigger from a YouTube video: rejected** (2026-12-04, from the video
   the user sent, IQCapital "Ex-Hedge Fund Manager VS. World Champion (Live Trading)"; `research/zoo/two_candle_momentum.py`,
   `verification/zoo/stage199_two_candle_momentum.txt`). His rule as stated on camera: in a directional session, two
   consecutive candles the trade's way of at least 60 ticks (15 NQ points) each, 15-minute candles (5-minute on the day),
   in at the close, stop beyond the first candle, target 1.5R, adding on each new pair; his own numbers: 0.12R a trade,
   "made for prop firms, will not beat the benchmark". Grid fixed before running, 8 variants (15 / 5 minutes; 15 points
   or 0.06% of price; no filter or only the way of the move from the open); one position at a time. 15-minute: PF 1.07-
   1.12 dev, 1.12-1.14 unseen NQ (+$46-50k on 1 MNQ in 5.5 years), **0.94-0.98 live**; 5-minute: 1.06-1.09 / 1.02-1.04 /
   0.96-1.03; winners 43-49%, not his 55-60%. One variant (5-minute, 15 points, no filter) is above 1 everywhere, by
   1.02-1.09. On the account with the $2,000 floor it fails badly: 1 MNQ, 15-minute, **31-38 of 49-55 fresh starts
   lost**, medians below zero, max drawdown $5.8k-16.9k, worst day -$1,604 to -$2,681 (the shipped strategy on the same
   days at 1 contract: 0 lost, max drawdown $1.1k-1.6k, worst day -$576 to -$734). A thin edge with wide stops; his
   "pyramiding" would make the swings larger. Not used.

208. **207's trigger as a filler on the days the bot sits out: rejected** (2026-12-04, the user: "make trades day after
   day but winning ones"; `research/zoo/two_candle_momentum.py` cap / first / max_n, `verification/zoo/stage200_filler_two_candle.txt`).
   Fixed before running: 15-minute, 15 points, the stop capped at 50 / 100 points, target 1.5R, at most one trade, only
   14:00-15:00 (after the band's last entry) and only on days with no band / gap trade; no filter or the way of the move
   from the open. Trading days rise from 45% to 65-79%, but the filler loses: PF 0.87-1.05 dev, **0.91-0.93 unseen**,
   0.43-1.01 live (winners 24-45%). Beside the shipped strategy: unseen median -$1,425 to +$170, the 10th percentile
   $13,418 down to $7,009 / -$348, and up to 8 of 55 starts lost (dev up to 3 of 49). The idle days are idle because
   nothing in the tested families has an edge on them. Not used.

209. **The shipped band on Bitcoin (CME Micro Bitcoin, New York hours): rejected** (2026-12-04, the user: "keep working
   until u find something better"; `research/zoo/btc_band.py`, `verification/zoo/stage201_btc_band.txt`). A new market
   for the days the MNQ band sits out. History: Binance BTCUSDT perpetual 1-minute bars Jan 2020 - Nov 2026 (it tracks
   CME's price intraday), 09:30-16:00 New York, weekdays, 1,804 sessions. Fixed before running: the shipped band
   unchanged (bench.BAND), MBT $0.10 a point, tick 5, $2.50 a side, hard stop $200 or $400 a contract. It trades on 34%
   of days but loses everywhere: 18% winners, **PF 0.71 (2020-22), 0.86 (2023-25), 0.83 (2026)** at $200, 0.66 / 0.85
   / 0.77 at $400, no year above 0.96. Bitcoin's US-hours breaks do not follow through the way NQ's do. Not used
   (Take Profit Trader's allowed products would also need checking).

210. **The NQ / ES lead pair (201) on 14 years: a real edge, too small for the account; not used** (2026-12-04, the
   user: "keep working until u find something better"; `research/zoo/nq_es_pair_long.py`,
   `stage202_pair_long.txt`; `research/zoo/nq_es_pair_account_long.py`, `stage204_pair_account_long.txt`). 201 waited
   on more history. histdata's 1-minute Nasdaq 100 and S&P 500 index CFDs (Hugging Face elthariel/histdata_fx_1m, Nov
   2010 - Mar 2025) give 3,207 paired sessions. Their stamps are New York wall time stored as UTC-5 all year (summer
   bars an hour late); after that fix the 5-minute returns match the futures sets at correlation **0.999 (NQ) / 0.998
   (ES)**, and the same-day pair P/L at 0.93-0.97. Rules fixed before running: 201 unchanged (follow, k 1.5 / 2.0, no
   stop, out at the 15:55 bar's open).
   - A first run on the raw index prices said it fails in 2011-2015 (PF 0.46 / 0.51) and was committed that way; it was
     wrong. Raw 2011 prices are an eighth of today's, so the fixed costs weighed eight times as much. Scaled as the
     futures set (each month x 30,661 / its first close) with the costs on the strategy's 1.5 MES a MNQ: **2011-2015 PF
     1.04 / 1.10, 2016-2019 1.31 / 1.22** (k 1.5 / 2.0), 2020 1.10 / 1.18, Aug 2024 - Mar 2025 1.31 / 0.85; k 1.5 up in
     13 of 15 years (2015 -$1,450 the worst); before costs 1.20-1.49 in every stretch. The lead does follow through,
     in every era: 201's edge is real, but its 2020-24 PF (1.34 / 1.82 on the futures) was the good end of it.
   - The pre-registered account test (201: the pair at 0.5 / 1x MNQ-notional per shipped contract beside the shipped
     strategy, fresh 50K starts, adopted only with no more starts lost, the median higher and the 10th percentile not
     lower on every set), pair from the CFDs, the bot from the futures sets: dev 2015-19 passes at k 1.5 (median $12,377
     to $15,188-15,798, 0 lost), but **unseen 2020 - Mar 2025 fails at every size: 2-15 of 37 starts lost** (shipped
     0), the 10th percentile $11,491 down to $9,130 / -$1,590. Its single bad days come early, while the cushion is thin.
   - A follow-up fixed before running: the pair on its own at a fixed 1 or 2 MNQ-notional, only once the account is
     +$3,500 / +$6,000 (8 variants). No start lost anywhere, but the median moves -$660 to +$1,900 and the 10th
     percentile drops in most (unseen $11,491 to $9,129-11,157): **none passes both sets**. About $1,300 a year a
     1-MNQ pair is too little against its swings on this account.
   Not used. `MnqMesLeadPair.cs` stays a Sim-only research file; the MES export and the forward paper record are no
   longer needed for a decision.

211. **The shipped strategy on 2011-2014, four years before its dev set: it holds** (2026-12-04;
   `research/zoo/band_2011.py`, `verification/zoo/stage203_band_2011.txt`). The same Nasdaq 100 CFD (210's clock fix,
   scaled as the futures set). Fixed before running: the shipped gap trade and band, FOMC days off, 1 MNQ, the
   harness's costs; no volume in the CFD, so the VWAP stop is time-weighted, and no news rule. Checks first: on the
   futures 2015-25 the time-weighted stop changes nothing (PF 1.67 against 1.68, daily correlation 0.99); the CFD on
   the futures' dates gives PF 1.66 against 1.70 (daily correlation 0.90). **2011-2014: 875 trades, PF 1.34, +$11,049
   at 1 MNQ, every year up** (2011 1.37, 2012 1.16, 2013 1.07, 2014 1.75); on the CFD every year 2011-2024 is up but
   2023 (0.96 on the CFD, up on the futures). The band's edge is not a 2015-2025 accident: 14 years, 13-14 of them up.

212. **The 50K account on 2011-2014: a weak era, survived only with the news rule** (2026-12-04;
   `research/zoo/era_2011_account.py`, `verification/zoo/stage205_era_2011_account.txt`). 211's CFD on the account
   (bad_runs.runs: fresh starts every month, the $2,000 trailing floor, the shipped steps, day stop, strong-break
   contract and cushion guard, FOMC days off). Steps fixed before running, each after the last result:
   - Without a news rule (the CFD has no 08:30 volume): **6 of 39 starts lost** (5 without the guard), median $1,217,
     against 0 of 104 on 2015-25. All six start Feb - Jul 2011 and die in the same stretch, Jul 19 - Sep 22 2011 (the
     US downgrade: 45 trades, 29% winners, mostly stops; -$1,621 at 1 MNQ, the worst 1-contract drawdown is $1,791 in
     14 years). The account had crept to +$1,000-2,000 without locking the floor, so the floor had trailed up behind it.
   - Not a size problem: later 2 / 3 steps, even 1 contract always (the strong-break contract still makes 2) lose the
     same 6; no protection until the floor locks (no strong-break contract, a $400 day stop, both, the guard at $2,000)
     saves one. Docs 205's 4 / 5 / 6 option never switches on in 2011-14 (identical to shipped there) and lifts the
     2020-25 median $17,813 to $22,175: it adds nothing to the bad era's risk.
   - With the news rule from a price stand-in (the 08:30-08:34 range against 08:20-08:29, cut-offs mapped to the
     futures' shares; Spearman 0.83 with the volume rule, but it flags only 163 of the 376 no-trade days the real rule
     does): **0 of 39 lost, median $1,359, 10th percentile $130**. On 2015-25 the stand-in is no better than none (its
     10th percentile lower), so read 2011 as between 0 and 6 lost: the news rule matters, and a year like 2011 is about
     flat for this strategy, not a loss of size.
   Nothing to change in the code: no tested setting fixes 2011 without costing 2015-25. What it means live: across 14
   years the bot's fresh 50K starts were lost only in one 2011 cluster, and only if the news rule had not been there;
   keep the news rule on and the FOMC list current.

213. **The IQCapital channel (56 videos): one strategy with a real edge, a near miss on the account; not used yet**
   (2026-12-04, the user: "ANALYZE ALL THE VIDEOS", youtube.com/@IQCapital_io; `research/zoo/iqcapital.py`,
   `research/zoo/iq_orb_checks.py`, `verification/zoo/stage206_iqcapital.txt` - `stage209_iq_orb_follow.txt`). YouTube
   refuses this machine the videos and their transcripts, so the rules come from public written summaries of each
   video (youtubesummary.com, videohighlight.com, a TradingView port), not checked against the videos. Of 56 videos
   (43 hours) about 20 are order flow / footprint / Bookmap / gamma (not testable on bars: Fabio Valentini, Robert
   Rother, Chris Creamer, Pietro Valastro, Matthias Fernholz, Darius Kehlmann, Zach Boydgen ...), about 20 are
   discretionary or give no rules in writing, the rest talk / industry; 2WZ137MtCiw was 207. Six coded, rules fixed
   before running (the docstring lists them and every deviation the data forces), 1 MNQ, PF on dev 2015-19 / unseen
   2020 - Jun 2025 / live 2026:
   - Matteo Conti's Vault Break (midnight-Central price + 0.3 ATR barrier, VWAP, 30-minute bars, +40 / -75 points):
     1.04 / 1.09 / **0.79**. Conti's Drift VWAP (80 / 40-50 points): 0.93 / 0.94 / 0.99 (scaled to price 1.00 / 1.09 /
     0.84). Conti's VWAP pullback (on 5-minute bars, not his 1-minute): 0.78 / 0.86 / 0.84. Mike Babayan's candle range
     (sweep and close back inside, 1.5R): 0.54 / 0.46 / 0.44. Harry Sharp's "70%" bias breakout (the PyneSys port's
     definitions): 11 / 16 / 1 trades, too few to judge. Rejected.
   - **Conti's overnight-bias opening-range breakout passes**: where 09:30 sits in the overnight range (top third long
     only, bottom third short only), a 15-minute close beyond the 09:30-09:45 range with ADX(14) > 20, stop 0.3 x the
     15-session ATR, target 3x, one a day, flat 15:30: **PF 1.22 / 1.60 / 1.86** (473 / 538 / 36 trades, +$10,784 /
     +$44,383 / +$3,307), 2011-14 on the CFD 1.10 (2013 0.84); every neighbour (k 0.25-0.35, ADX 0-25, target 2-4x)
     above 1 on dev, unseen and live. But it is not independent of the band: daily correlation 0.31, half its days are
     band days, and on the band's idle days dev PF 0.70.
   - On the 50K account (harness.account, the shipped steps, day stop, news rule): **alone it loses 7 of 49 / 15 of
     55 starts; beside the bot the median nearly doubles ($14,090 to $25,151, $19,067 to $29,463) but 2 / 14 starts
     are lost** (shipped 0): its stop (0.3 ATR, about $270 a contract) is too wide for the trailing floor. Fails.
   - A follow-up fixed before running: the stop capped at 100 points (the shipped $200), target 3x, as its own
     strategy at 1 fixed MNQ: PF 1.21 / 1.67 / 1.49 and **1.22 on 2011-14** (positive in every era). From +$0 it loses
     2 / 4 starts. **From +$3,500: 0 lost on dev and unseen, median $14,090 to $14,497 and $19,067 to $21,959, the 10th
     percentile $13,418 to $16,908 on unseen but $2,514 to $2,505 on dev** ($9 lower: by the rule fixed beforehand a
     fail, in practice neutral there); 2011-14 unchanged (5 lost as shipped without the news rule). The best new
     candidate since 205, worth about +$2,900 a year at the 2020-25 median; not shipped, as it missed its own bar and
     would need building (a second MNQ strategy on the same account nets positions with the band on 3-5% of days).

214. **Everything from 209-213 combined into the shipped strategy: nothing passes; the shipped defaults stay**
   (2026-12-04, the user: "combine all ur knowledge see what u make better in our current"; `research/zoo/combine.py`,
   `verification/zoo/stage210_combine.txt`). Fixed before running, on the account with the guard, the news rule and
   FOMC days off (2011-14 with 212's news stand-in), adopted only with no more starts lost, the median higher and the
   10th percentile not lower on dev, unseen and 2011-14:
   - V1 skip band / gap trades against 213's overnight bias: dev median $12,976 to $10,643, unseen p10 $12,272 to
     $9,316. Fails (177 found the same: the trades against it still pay).
   - V2 one more contract on trades the bias's way: medians up ($14,608 / $19,922 / $1,759) but the 10th percentile
     down on unseen ($10,556) and 2011-14 (-$320). Fails.
   - V3 the capped ORB as a third leg inside the bot (one position at a time): unseen 1 start lost, p10 $5,342; live
     2026 PF 3.98 to 1.95 and $5,985 to $4,823 a contract (its 09:45-10:00 entries take the place of better band
     trades). Fails.
   - V4 = V3 only from +$3,500: unseen median $17,813 to $22,775 and p10 $12,272 to $14,621, but dev p10 $2,632 to
     $2,538 and 2011-14 the same as shipped (median -$1). Fails, and V3's live result says the ORB displaces the
     band's best trades once on.
   The shipped strategy is at a local best on everything tested; the one change with no start lost and a large gain
   is still 205's 4 / 5 / 6 contract option (off until the user switches it on; 212: it never engages in a 2011-like
   year).

215. **The whole toolbox stacked on one account: band + gap, gold, 4 / 5 / 6 contracts and the capped ORB as its own
   strategy; no start lost anywhere, the 2020-25 median $17,813 to $30,870 (216: the ORB's share holds in 2020-25
   only)** (2026-12-07, the user: "there are more
   ways than one ... you can add multiple ideas into one strategy ... work towards that goal";
   `research/zoo/max_config.py`, `research/zoo/orb_live.py`, `verification/zoo/stage211_max_config.txt`,
   `stage212_orb_live.txt`). 214 added one idea at a time inside the bot; here every piece with an edge runs at once,
   each as it would on the account: the shipped band + gap trade (FOMC days off, news rule, strong-break contract,
   cushion guard, $600 day stop), the gold carry (MgcOvernightCarry, at most 3 MGC), 205's 4 / 5 / 6 contract steps
   (+$6,000 / +$8,500 / +$11,000, the day stop x contracts / 3), and 213's overnight-bias ORB with the stop capped at
   100 points, as its own strategy at 1 fixed MNQ once the account is +$3,500 (not while guarded, FOMC days off). As
   its own strategy the ORB does not take the place of band trades (214 V3's problem): both run, the account nets the
   positions. Fixed before running: the pick is the highest dev + unseen median among the configurations with no more
   starts lost than shipped on every set.

   | configuration | dev 2015-19 median / p10 / worst | unseen 2020-25 median / p10 / worst | 2011-14 median | sessions traded / green (unseen) |
   |---|---|---|---|---|
   | C0 shipped | $12,976 / $2,632 / $1,423 | $17,813 / $12,272 / $7,010 | $1,359 | 40% / 16% |
   | C2 + 4/5/6 | $17,872 / $2,632 / $1,423 | $26,362 / $15,886 / $7,453 | $1,361 | 40% / 16% |
   | C3 + gold + 4/5/6 | $17,696 / $2,068 / $1,019 | $26,911 / $17,606 / $7,539 | (no gold data) | 43% / 17% |
   | **C4 + gold + 4/5/6 + ORB** | $17,992 / $2,055 / $1,019 | **$30,870 / $22,171 / $10,238** | (no gold data) | 54% / 22% |
   | C5 + 4/5/6 + ORB | $18,198 / $2,604 / $1,423 | $30,112 / $19,315 / $8,873 | $1,494 | 51% / 21% |

   No configuration loses a start on any set (49 dev, 55 unseen, 39 2011-14 twelve-month runs). C4 has the highest
   median; its dev 10th percentile is below shipped ($2,055 vs $2,632), which is gold's doing (C1, gold alone: $2,068),
   not the ORB's; C5 (no gold) keeps the dev 10th percentile. The ORB alone at 1 MNQ, the rule the strategy trades
   (below): dev 461 trades PF 1.22 $9,163; unseen 513 PF 1.65 $34,839; live 2026 35 PF 1.48 $1,724; 2011-14 388 PF
   1.20 $7,460. Caveats: dev and 2011-14 are modest (PF 1.2); the unseen set has been looked at many times by now, so
   its 1.65 is the optimistic end; on the MNQ Dec 26 contract Jun 29 - Oct 16 2026 its 24 trades netted -$4.

   The ORB as NinjaTrader trades it (`ninjatrader/Strategies/MnqOvernightOrb.cs`; `research/zoo/orb_live.py` the
   same rule in Python): the fill price is not known when the order goes in, so the stop and target come from the
   signal candle's close (stop = close less min(0.3 x 15-session ATR, 100 points), target 3x, on the tick grid, set
   with the entry), the target may fill on the entry bar, out at the 15:30 open. Against the research rule: the same
   trades, PF 1.22 / 1.65 / 1.48 / 1.20 vs 1.21 / 1.67 / 1.49 / 1.22; the stack C4 $17,992 / $30,870 vs $17,970 /
   $31,067; passes the fixed check (no start lost, medians above the stack without it). `tests/test_ninjatrader_orb.py`
   holds the C# to the Python trade for trade (two seeded synthetic sets with longs, shorts, stops, targets and time
   exits; the profit gate, the cushion guard, FOMC days, a refused exit, wrong charts, too little history, a
   regular-hours chart); on the real MNQ Dec 26 bars, Jun 29 - Oct 16 2026: 24 of 24 trades the same.

   Setup for C4 (all three on the same account, each on its own chart; 216: the 4 / 5 / 6 steps recommended, the ORB optional): MnqCleanBand on its 5-minute MNQ chart with
   "4 contracts from" 6000, "5 contracts from" 8500, "6 contracts from" 11000 and "Most contracts" 6 (off by default:
   the user's choice); MgcOvernightCarry on a 5-minute MGC chart; MnqOvernightOrb on a second 5-minute MNQ chart with
   the ETH trading hours (it needs the overnight bars), defaults as shipped (1 MNQ from +$3,500, cushion guard $1,500,
   "Highest end-of-day balance" from the prop firm's dashboard as for the other two).

216. **Stress test of 215 (fixed before running): the 4 / 5 / 6 steps are solid; the ORB's gain is an era bet (2020-26
   yes, 2011-19 nothing); the ORB is optional, not recommended by the rule** (2026-12-07, the user: "until it's
   perfect, until there's 0 mistakes"; `research/zoo/stack_stress.py`, `verification/zoo/stage213_stack_stress.txt`).
   Pass rule: every ORB setting one step either side (start +$2,000 / +$5,000, cap 75 / 125 points, ADX 15 / 25, stop
   0.25 / 0.35 ATR, target 2.5x / 3.5x) and every leg a tick worse each side ($1 a MNQ, $2 a MGC round trip): no start
   lost and the median above the same stack without the ORB, on dev, unseen and 2011-14.
   - No start lost in any variant on any set; the lowest end-of-day cushion is the same with and without the ORB (dev
     $648, unseen $733, 2011-14 $154; with the extra tick $631 / $709 / $74): it never brings the account closer to
     its floor.
   - Unseen 2020-25: every variant beats the stack without the ORB (medians $30,003-31,739 vs $26,911; with the extra
     tick $28,232 vs $23,444). Dev 2015-19 and 2011-14: 6 of 10 variants and the extra tick fail (dev start +$2,000
     $13,472, ADX 15 $15,585, extra tick $14,544 against $16,380). **Fails.**
   - Window by window (C4 less C3; 2011-14 C5 less C2): unseen the ORB helps in 91% of 55 windows, mean +$3,914; dev in
     41% of 49, mean -$7; 2011-14 in 23% of 39, mean +$329 (most windows never reach +$3,500). With the extra tick: 89%
     +$3,919 / 35% -$245 / 18% +$132.
   - 2026-06-29 to 11-23 (one path, report only): from $53,500, shipped $14,755, + ORB $16,015, + 4/5/6 $25,370,
     both $26,629; from $50,000: $11,892 / $13,423 / $13,189 / $16,749. The ORB alone 35 trades, $1,724.
   - The 4 / 5 / 6 steps with the extra tick: dev $12,772 to $16,380 with gold (C3), unseen $16,388 to $23,444,
     2011-14 $1,125 to $1,176; none lost; 205's plateau (steps earlier / later) already held.
   Reading: the ORB earns in fast trending markets (2020-2026) and does nothing on average in quiet ones; it never
   threatened an account. The 4 / 5 / 6 steps are the robust gain. Recommendation: switch on the 4 / 5 / 6 steps
   (205); the ORB (MnqOvernightOrb) is built, tested and optional, the user's call as a bet that 2026's market
   continues; not part of the recommended setup by the rule fixed before running.

217. **An independent review of MnqOvernightOrb, and the same gaps closed in MnqCleanBand and MgcOvernightCarry**
   (2026-12-07; a review agent read the C# against the Python reference without seeing my conclusions; every finding
   checked, fixed and held by a test that fails on the old code and passes on the new):
   - **Restart / reconnect after the day's first break (ORB):** the replayed history never trades under the +$3,500
     gate, so a restart after a stopped-out trade could take the day's second break (the rule takes only the first),
     and NinjaTrader's default reconnect (Recalculate) would cancel a live trade's stop and target while the replay
     shows no trade. Fixed: the day's first break counts whether or not the gate lets it trade; the ORB keeps running
     through a connection loss with its orders in place (ConnectionLossHandling KeepRunning).
     `test_orb_restart_after_the_first_break_takes_no_second`.
   - **A fill reported late (all three):** the time exit (ORB 15:30, band 15:55, gold 14:15) knew of the position only
     if its fill showed on the very next bar; a fill reported later (a slow connection) left the trade to the
     session-close backstop or the next day. Fixed: the exit goes by the strategy's position, whenever its fill came
     (the band closes an unidentified position whole at 15:55). `test_orb_late_fill_still_out_by_1530`,
     `test_clean_band_late_fill_still_out_the_same_day`, `test_gold_late_fill_still_out_by_1415`.
   - **The account flattened outside the strategy (all three):** a manual Flatten or the prop firm closing the
     position cancels the strategy's stop; the "No stop" safety exit then sent a market order against a position that
     no longer existed, opening a new one with no stop. Fixed: when the stop is gone and the account is flat, no order is
     sent; the strategy stops sending orders, the chart says STOPPED, the Output window says why; disable and enable it
     to resume. `test_*_account_flattened_outside_sends_nothing`. One case it cannot tell apart: MnqCleanBand and the
     ORB holding exactly opposite sizes (the account flat) when the broker cancels one stop; the strategy then stops
     rather than send an order, and says so; check Positions when the chart says STOPPED.
   - **Holiday early closes (ORB):** the research never trades a session under 76 bars; the ORB traded them. Fixed: no
     trade on a day the session ends before 16:00, and its candles stay out of the ADX (both agree with the reference
     again, trade for trade). `test_orb_no_trade_on_an_early_close`.
   - Checked and fine: the ADX's seeding and indexing, the ATR's sessions, the overnight range's bars, the candles,
     the stop and target, DST, Sunday's open, a missing 09:30 bar (no trade), the two MNQ strategies' separate
     positions. The 2027 FOMC days match the Fed's revised calendar (announced 2026-11-12: Jan 27, Mar 17, Apr 28,
     Jun 9, Jul 28, Sep 15, Oct 27 (a strategy-only meeting, skipped anyway), Nov 17); 2028-01-26 added to every list.

218. **Take Profit Trader's news rule, and when to take payouts** (2026-12-08; the user: "any new ideas"):
   - **The news rule.** Third-party summaries of TPT PRO's rules (its help center refuses automated reads) list a
     news rule: no open position and no working order from 1 minute before to 1 minute after the FOMC statement
     (14:00 ET), NFP and CPI (08:30 ET). MnqCleanBand trades only from 09:30 and takes no trade on FOMC days (section
     180); MnqOvernightOrb enters from 09:45 and skips FOMC days. **MgcOvernightCarry held its trade from 08:35 to
     14:15 on FOMC days too, through the 14:00 statement.** Fixed: gold takes no trade on FOMC days (FomcSkip, on by
     default, and the same FomcDates list as the band, group "5. News"); the chart says so. `test_gold_skips_fomc_days`.
     Its cost in the research (Apr 2009 - Feb 2025): 9 gold trades on FOMC days, 1 winner, together +$345 a contract out
     of the gold's $5,294 a contract, given up for keeping the account inside the rule. Check the exact news rule in
     your TPT dashboard: if your product lists more releases, the 08:35 gold entry and the 09:30 MNQ entries are
     still outside a 1-minute window round 08:30.
   - **When to take payouts** (`research/zoo/payouts.py`, `verification/zoo/stage214_payouts.txt`). TPT PRO pays
     daily, 80% to the trader, only from the balance above $52,000. A payout lowers the balance, and with it the bot's
     size (it sizes from the profit over $50,000) and the guard's cushion. Fixed before running: at each week's last
     session, take out everything above $50,000 + keep, for keep $2,000 (the buffer: the most cash soonest), $3,500
     (3 contracts stay), $6,000 / $8,500 / $11,000 (4 / 5 / 6 stay), $15,000, or never; cash over a 12-month start =
     80% of the payouts + 80% of the balance above $52,000 at the end (a lost account keeps only its payouts). Pick:
     the highest dev + unseen median cash among the keep levels that lose no more starts than never, on every set.
     Median cash over 12 months (10th percentile):

     | keep in the account | dev 2015-19, sizes 1-3 | unseen 2020-25, sizes 1-3 | dev, + 4/5/6 | unseen, + 4/5/6 |
     |---|---|---|---|---|
     | $2,000 (take all) | $5,000 ($445) | $5,705 ($4,752) | $5,074 ($445) | $5,523 ($4,655) |
     | $3,500 | $8,145 ($368) | $9,944 ($6,812) | $7,844 ($368) | $9,804 ($7,371) |
     | $6,000 | | | $8,380 ($366) | $13,597 ($8,746) |
     | $8,500 | | | $9,152 ($366) | $15,859 ($10,831) |
     | $11,000 | | | $12,120 ($366) | $18,577 ($11,879) |
     | $15,000 | $8,591 ($366) | $12,878 ($8,898) | $12,557 ($366) | $18,791 ($12,183) |
     | never (until the year's end) | $8,591 ($366) | $12,878 ($8,898) | $12,557 ($366) | $19,675 ($12,485) |

     No start was lost at any keep level on any set (2011-14 included, where the account mostly stays under $52,000
     and every level pays about $0). **Taking everything above the buffer each week costs about half the year's
     cash** ($5,000-5,700 against $8,600-19,700), because the size and the cushion go with it. The pick: **leave the
     profit in** (sizes 1-3: keep $15,000, the same as never on dev and unseen; with the 4 / 5 / 6 steps: never).
     If you want money out during the year, keep at least $11,000 in with the steps on: it pays out a median $12,070
     in-year on unseen and costs about 6% of the year's median ($18,577 against $19,675). The research cannot price
     what money left in a prop account risks outside the strategy (a rule breach, the firm's own terms); payouts are
     the only money that is yours, so that trade-off is yours to make. It assumes an end-of-day trailing floor that
     stops at $50,000 (TPT's lock at the start balance); an intraday-trailing product would need its own run.

219. **Passing the Classic 50K Test** (2026-12-08; the user is in TPT's Classic Test now). The Test, from
   third-party summaries (TPT's own pages refuse automated reads; check your dashboard): pass at +$3,000; a $2,000
   drawdown trailing end-of-day balances; the 50% consistency rule (no day may be half or more of the total profit:
   a $1,800 day means the Test needs more than $3,600); 3 or 5 trading days at least (5 used); up to 6 contracts;
   sources disagree on a $1,000 daily loss limit (checked as a variant: no change to any result, the $600 day stop ends the day first).
   `research/zoo/eval_pass.py`, `verification/zoo/stage215_eval_pass.txt`: a Test started every 5th session, run to
   126 sessions (the Test has no time limit, only its monthly fee); pick fixed before running: the highest pass rate
   within 60 sessions on the worst set. (Corrected after the first run, before any pick: that run's "3 contracts"
   let strong breaks take a 4th, past the user's 3; the sizes are now the step settings, never past 3.)

   | MnqCleanBand sizes in the Test | passed within 1 / 2 / 3 / 6 months, dev 2015-19 | unseen 2020-25 | 2011-14 | failed |
   |---|---|---|---|---|
   | shipped steps (1, 2 from +$2,000) | 0 / 6 / 17 / 50% | 4 / 23 / 42 / 84% | 1 / 3 / 7 / 25% | 0% |
   | Step2At 0 (2 from day one) | 3 / 19 / 34 / 66% | 8 / 31 / 48 / 78% | 5 / 17 / 23 / 46% | 0% |
   | Step2At 0 and Step3At 0 (3 from day one) | 5 / 20 / 34 / 64% | 12 / 37 / 50 / 78% | 7 / 18 / 23 / 38% | 0% |

   - **No Test start failed at any size**, because the cushion guard is on (1 contract once the balance is within
     $1,500 of the floor, strong breaks only within $1,000). The check without the guard: 3 contracts from day one
     fail 11% (dev), 20% (unseen), 22% (2011-14). **Keep the guard on and "Highest end-of-day balance" current.**
   - **The shipped steps are slow in the Test**: they trade 1 contract until +$2,000, and the Test ends at +$3,000.
     The pick: 2 or 3 contracts from day one tie on the worst set (32%, gold on; 22-23% MNQ alone on 2011-14); 3 from
     day one passes sooner (median 44 sessions on unseen against 48-53 for 2, 64 for the shipped steps) at the same 0%
     failed, and is within the user's 3. Gold changes little (on or off).
   - The consistency rule binds often: with 3 contracts about half the Tests have a $1,500+ day and then need more
     than twice that day in total; nothing to set, it only makes the Test longer.
   - **After passing, set the steps back** (Step2At 2000, Step3At 3500): the PRO account starts again at $50,000
     with real money at stake, and sections 1-218 measured the shipped steps there. On the Classic plan the PRO
     account's drawdown reportedly trails intraday (open profit included) until it reaches $50,000, which sections
     1-218 did not model (they used end-of-day balances); measured next.

220. **The order block toward the Asia high / low (the "CST model" clip): rejected** (2026-12-08; a TikTok clip
   the user sent of a paid indicator, "TJR loves viewer's indicator": a long from a 5-minute order block / fair value
   gap, the stop under it, the Asia high as the target, 4.8R). Sections 16, 17 and 193 had rejected the sweep / break
   of structure / gap / equilibrium entries toward session levels; the order block as the entry is new. The
   indicator's rules are not public: the standard order block on 5-minute bars (the clip's 15- and 30-second blocks
   need tick data). `research/zoo/order_block.py`, `verification/zoo/stage216_order_block*.{csv,txt}`. Rules: a
   5-minute fair value gap with a displacement candle, the last opposite candle of the 3 before it as the block, only
   toward an untaken Asia high / low at least 1R away; a limit at the block's top or middle within 12 bars, the stop a
   tick past the block (4-150 points), one trade a day, out at 15:55. Grid fixed before running, 24 variants (entry
   top / mid, target the Asia level / 2R / 3R, a sweep of the other side first or not, entries until 11:00 / 15:00);
   a pass needs PF > 1 on dev NQ, unseen NQ, unseen ES and the live MNQ months. (Corrected after the first run, before
   any pick: the limit needs a tick through, and a bar reaching both the limit and the target fills; 4 passed before,
   3 after.)
   - **3 of 24 pass all four** (about 1.5 would by chance), all with the middle entry until 11:00. The best (middle,
     Asia target, sweep first): PF 1.48 / 1.29 / 1.12 / 1.19 (dev / unseen / ES / live, 301 / 301 / 39 / 30 trades),
     18% of trades win; on 2011-14 (fixed as a check) PF 1.07, +$772 a contract in 4 years; the no-sweep one 1.05, the
     3R one 0.78.
   - **The account test (fixed before running: added only if no set loses more starts and the median rises on all
     three): fails.** Beside the band and gold on 12-month starts: dev median $12,739 to $15,927 but the worst start
     $1,019 to $629; unseen $18,098 to $18,920 with the 10th percentile $13,122 to $10,798 and the worst $7,616 to
     $3,217; 2011-14 median $1,359 to $1,002. No starts lost either way. An 18% win rate on a $2,000 cushion makes
     the bad years worse for little more in the median. Not used.

221. **The carousel's trading rules: none added** (2026-12-08; a TikTok carousel the user sent: "the only strategies
   you need: opening range breakout, pullback to VWAP, failed breakout" and "the only trading rules you need: trade
   only 09:30-11:00, at most 2 trades a day, at most $500 daily loss, a 30-minute cooldown after a loss"). The three
   setups were tested before: the opening range breakout (MnqOvernightOrb, sections 207-217), the VWAP pullback and
   the failed breakout (section 211: Conti's VWAP pullback PF 0.78 / 0.86 / 0.84, the sweep and close back inside
   0.54 / 0.46 / 0.44). The rules on the shipped setup (band + gold, the guard, the news rule) over 12-month starts,
   fixed before running (`research/zoo/carousel_rules.py`, `verification/zoo/stage217_carousel_rules.txt`; added only
   if no set loses more starts and the median rises on dev, unseen and 2011-14). Median change against shipped:

   | rule | dev 2015-19 | unseen 2020-25 | 2011-14 |
   |---|---|---|---|
   | no entry from 11:00 | -$9,833 | -$9,106 | +$1,739 |
   | at most 2 trades a day | -$4,927 | -$4,743 | +$2,026 |
   | 30-minute cooldown after a loss | +$228 | -$1,430 | +$923 |
   | $500 day stop (shipped $600) | -$1,409 | -$37 | -$1 |
   | all four | -$8,677 | -$10,060 | +$2,001 |

   No starts lost either way. The rules help only in the weak 2011-14 era and cost half the year or more in 2015-25:
   half the band's trades and most of its profit come after 11:00 or after the second trade. The bot already keeps
   the discipline these rules are for (a day stop, no revenge trades: it trades only its rules). None added.

222. **"Absorption bubbles" on 1-minute bars: rejected** (2026-12-08; a TikTok the user sent: TradingView's
   community "Absorption Bubbles" / "Pro Scalper" on NQ 1-minute charts, BUY at a heavy-volume bubble at the low after
   a selloff, "win rate 82.35%, +$5,840"). Section 203 had tested absorption on 5-minute bars, where it almost never
   happens; this is the 1-minute version on NQ 2015-25 and ES 2020-24 1-minute history (the live MNQ export has no
   volume: no live check). `research/zoo/absorption_1m.py`, `verification/zoo/stage218_absorption_1m.csv`. Rules fixed
   before running, 16 variants: a bar at a new low (high) of the day from 09:35 to 15:00 with volume 3x / 5x its
   minute's 14-session average, any range (the climax) or at most the average range (absorption), faded at the next
   open or after a bar closing the trade's way, the stop past the bubble bar (2-40 points), 1R / 2R, up to 3 a day; a
   pass needs PF > 1 on all three sets and 100+ dev trades. **0 of 16 pass; none makes money on unseen NQ.** The climax
   fade: PF 0.50-0.96 dev, 0.52-0.91 unseen, 0.44-0.79 ES, 21-46% of trades win (not 82%). Heavy volume with a small
   range is rare even on 1-minute bars (33-52 trades in five years at 3x, none at 5x) and those lose on unseen NQ and
   ES. A screen of picked chart moments is not a record. Not used.

223. **A day profit cap for the Test: added as an option** (2026-12-08, the user: "any new ideas?").
   `research/zoo/eval_cap.py`, `verification/zoo/stage219_eval_cap.txt`. The Test's 50% consistency rule (section 219)
   raises the target after a $1,500+ day, which half the Tests with 3 contracts have. A cap: no new MNQ entry once
   MnqCleanBand's own closed P/L for the day is +$cap (gold is a separate strategy; the trade that crosses the cap
   keeps its full result). Fixed before running: caps $1,000 / $1,200 / $1,400 against none, 3 or 2 contracts from day
   one, the guard on, section 219's Tests; worth adding only if the pass rate within 60 sessions rises on every set
   with no more failed. (The first run counted gold's P/L toward the cap; rerun with the band's own P/L, as the C#
   counts it, before building: the same results within a point.)

   | Tests passed within 1 / 2 / 3 / 6 months | dev 2015-19 | unseen 2020-25 | 2011-14 |
   |---|---|---|---|
   | 3 contracts from day one, no cap | 6 / 22 / 34 / 64% | 12 / 35 / 47 / 73% | 7 / 18 / 23 / 38% |
   | 3 contracts from day one, $1,000 cap | 9 / 27 / 39 / 68% | 20 / 42 / 57 / 82% | 7 / 18 / 23 / 40% |
   | 2 contracts from day one, $1,000 cap | 5 / 20 / 35 / 68% | 14 / 41 / 60 / 87% | 6 / 17 / 25 / 46% |

   No Test failed with or without a cap. The $1,000 cap with 3 contracts: the pass within 60 sessions +5 points (dev),
   +10 (unseen), +0 (2011-14, a tie: so by the rule as written it does not clear the bar); with 2 contracts +1 / +6 /
   +1 (clears it). Neither is worse anywhere; 3 contracts and the cap pass soonest on dev and unseen (median 40
   sessions on unseen, against 44 without the cap). Added to MnqCleanBand.cs and the Pine band as "Day profit cap"
   (group "2. Risk", 0 = off, the default): `test_clean_band_day_profit_cap` and a Pine parity case, each failing
   with the cap's check removed. Recommended **only during the Test** ($1,000); off in the PRO account (sections 1-218
   measured no cap, and section 94 found protecting gains lowers the year).

224. **The PRO account's drawdown trailing intraday: the guard must see it** (2026-12-08). Take Profit Trader's
   Classic plan reportedly trails the PRO account's $2,000 drawdown intraday, open profit included, until it reaches
   the $50,000 start (third-party summaries and a search snippet of TPT's own plans page). Sections 1-223 used
   end-of-day balances. `research/zoo/pro_intraday.py`, `verification/zoo/stage220_pro_intraday.txt`: each trade's
   best open profit from its bars (the exit bar's range counted, gross: a higher, conservative peak), the shipped setup
   (band + gold, the guard) on 12-month starts, the end-of-day mode checked to reproduce `bad_runs.runs` exactly.
   Modes fixed before running:

   | the floor / what the guard reads | dev 2015-19 lost, median, worst | unseen 2020-25 | 2011-14 |
   |---|---|---|---|
   | end-of-day / end-of-day (sections 1-223) | 0/49, $12,739, $1,019 | 0/55, $18,098, $7,616 | 0/39, $1,359, -$681 |
   | **intraday / end-of-day (the bots as set up)** | **1/49**, $12,739, -$581 | 0/55, $18,098, $7,616 | **6/39**, $1,359, -$1,574 |
   | intraday / intraday (the guard sees the true floor) | 0/49, $12,457, $1,090 | 0/55, $17,752, $8,210 | 0/39, $1,449, -$309 |

   On an intraday-trailing account the guard reading end-of-day balances thinks the cushion is bigger than it is: 7
   starts lost (in the weak 2011-14 years and one in 2015-19). With the guard reading the floor the firm uses, none,
   for $282 / $346 of median on dev / unseen (2011-14 +$90).
   - **Added to all three bots: "The drawdown trails intraday" (IntradayTrailing, group "7. Cushion guard" in
     MnqCleanBand, "4. Cushion guard" in MgcOvernightCarry and MnqOvernightOrb; off by default).** On, the guard's high
     mark also takes the account's equity at each bar's best price while a trade is open at the bar's close, and the
     balance after each exit; the next day's guard then measures from the floor the firm uses. Live it reads the
     account's net liquidation value (every strategy's open trades, at the bar's close) plus this position's extra
     at the bar's high / low. `test_clean_band_intraday_trailing`, `test_gold_intraday_trailing`,
     `test_orb_intraday_trailing`: trade for trade (and contract for contract) with a reference raising its high mark
     on the same bars; each fails with the tracking switched off, the band's also with the bar's close in place of its
     high / low. Not covered by a test: the live net-liquidation path (the stand-in's account value does not move).
     The Pine copies do not have it (TradingView is not the account). With it on, "Highest end-of-day balance" means
     the highest balance including open profit: the firm's drawdown level + $2,000 on its dashboard.

225. **The opening-drive reversal "snipe": rejected** (2026-12-08; the user's screenshot of today's NQ, 3 NQ short
   from 26,706 shown +$11,660: "you need to be able to snipe trades like these"). Today from the 09:30 open (26,573)
   a 250-point drive to 26,821.5 by 09:50 through the London high (26,742), one 5-minute bar back to 26,624, 26,482
   by 11:00. The shipped band made no trade (the drive topped before its first check at 10:00). Sections 16, 17, 193,
   211, 220 and 222 had rejected the sweep / break-of-structure / close-back-inside / order-block / climax entries;
   new here is the entry as a resting stop order a tick past the bar that made the high, which fills as the reversal
   starts (`research/zoo/drive_reversal.py`, `verification/zoo/stage221_drive_reversal*.{csv,txt}`). Rules fixed
   before running: the session high at least 0.25 / 0.4 x the 14-session average range above the open and past the
   London, Asia or prior day's high; entry "stop" (a sell stop a tick under the high bar's low, moved with each new
   high), "engulf" (a close under the high bar's low, in at the next open) or "choch" (a close under the low of the 3
   bars before the high); the stop a tick past the high, 4-100 points; target the 09:30 open, the London low (at
   least 1R away, untaken) or 2R; nothing from 10:30 / 11:30; one trade a day; both sides. A pass needs PF > 1 on dev
   NQ, unseen NQ, unseen ES and the live MNQ months.
   - **On today the stop entry takes the trade** (short 26,766.75 at 09:55, out at the open 26,573: +194 points with
     the 0.25 drive; the 0.4 drive is not met, 0.38). The close-confirmed entries skip today: their stop is 198 points.
   - **Over the years the snipe loses: median PF 0.86 / 0.85 / 1.00 / 0.54** (dev / unseen NQ / ES / live; engulf
     1.05 / 0.96 / 1.09 / 1.23, choch 0.88 / 0.54 / 0.77 / 0). In a drive that keeps going, every pullback under a
     high bar's low fills the order and the next push stops it. 1 of 36 passes all four (about what chance gives):
     0.25 drive, engulf, London-low target, until 10:30, PF 1.01 / 1.14 / 1.09 / 1.27 (354 / 256 / 121 / 16 trades);
     2011-14 (fixed as a check) PF 1.07.
   - **The account test (as section 220, fixed before running) fails**: beside band + gold the dev median $12,739 to
     $13,997 but the worst start $1,019 to $596; unseen median $18,098 to $19,375 with the 10th percentile $13,122 to
     $5,568 and the worst $7,616 to $1,236; 2011-14 median $1,359 to $1,312. No starts lost either way. Not used:
     the screenshot's trade is one day picked after the fact; the rule that takes it loses money over the years.

226. **The overnight drift (holding MNQ 18:00-09:25 or around the European open): rejected** (2026-12-09, the user:
   "keep thinking of new ideas ... more, better, everything"; `research/zoo/overnight_drift.py`,
   `verification/zoo/stage222_overnight_drift*.{csv,txt}`). Never tested here: every strategy so far trades
   08:20-16:00. The New York Fed's "The Overnight Drift" (Boyarchenko, Larsen and Whelan, 2023) finds S&P 500 futures'
   returns concentrated overnight, most around the European open (02:00-03:00), and larger after a down day. Take
   Profit Trader's trading day reportedly runs 18:00-16:55 with no position held into the next one (third-party
   summaries), so 18:00-09:25 is inside one day. Rules fixed before running: long MNQ, windows 18:00-09:25 /
   02:00-03:00 / 01:30-03:30 / 18:00-02:00 / 03:00-09:25, every night or only after a down regular session, no stop /
   50 / 100 points, a tick of slippage each way; 1-minute bars (24 hours) for dev NQ 2015-19, unseen NQ 2020 - Jun
   2025, unseen ES (MES), the 2011-14 Nasdaq-100 CFD and the user's live export (Jun 29 - Nov 17 2026, Yahoo's NQ=F
   5-minute bars to Dec 8). A pass needs PF > 1 on all five.
   - **0 of 30 pass.** Nasdaq has a drift (PF > 1 in 23 / 25 of 30 on dev / unseen NQ; the full night 1.21 / 1.16 with
     no stop) but ES has none in 2020-24 (0 of 30, gross +0.2 points a night) and the European-open hour fails on
     2011-14 (0.52-0.87). Without a stop the worst night is -$2,462 a contract (dev) / -$3,206.
   - The NQ-only near miss (the full night, a 100-point stop: PF 1.14 / 1.12 / 0.88 ES / 1.11 / 1.15 live), put through
     the account test AFTER the grid as information (nights before an 08:30 news day skipped, the news rule): beside
     band + gold the median falls from $12,739 to $6,572 (dev) and $18,098 to $9,971 (unseen), the 10th percentile from
     $13,122 to $1,060 on unseen; 2011-14 $1,359 to $1,407. At 3 contracts a stopped night costs $600, the whole day
     stop, before the band's first check, and the small losses hold the account under the size steps. Not used.

227. **Fading the first touch of a high-volume node (the "bully NQ with order flow" clip): rejected** (2026-12-09; a
   TikTok screen recording the user sent, @orderflow.sniper: NQ on a 15-second chart, a short of 1 NQ at a level
   marked "HVN LEVEL" with resting sell orders on the heatmap and an "ABSORPTION" bubble, +$1,290; a second short at
   the same level +$1,135; a long at the next level down +$545). Section 194 had rejected the prior day's point of
   control and value-area edges, section 222 the 1-minute absorption bubble alone; new here: every high-volume node
   (each local peak of the volume profile) and the touch with heavy volume at the node. The heatmap (resting orders)
   needs order-book data, not held here. `research/zoo/hvn_fade.py`, `verification/zoo/stage223_hvn_fade.{csv,txt}`.
   Rules fixed before running: the prior 1 / 5 sessions' 1-minute profile in bins of 0.02% of price, smoothed over 5
   bins, a node the highest bin within 10 either side and above the 70th percentile; a touch from 09:45 to 15:00 after
   15 bars at least a tick away; entry a resting limit at the node ("limit", the clip's trade), a touch bar closing
   back in the far half of its range ("reject"), or with 2x the minute's volume ("absorb"), in at the next open; the
   stop 15 / 30 points past the node (at NQ 26,000), risk at most 60; target 2R or the next node; up to 3 a day; a
   pass needs PF > 1 on dev NQ, unseen NQ and ES (1-minute with volume) and 100+ dev trades.
   - **0 of 24 pass. The clip's trade, the resting limit at the node: PF 0.88-1.06 dev, 0.83-1.04 unseen NQ, 0.40-0.87
     ES** (1,100-1,400 dev trades, 16-35% winners). Heavy volume at a 1-day node holds on NQ (PF 1.15-1.23 dev,
     1.02-1.36 unseen, about 45 trades a year, +$1,100 to +$3,000 a contract in 5 years) but not on ES (0.58-0.72),
     the same split as section 226's drift: no general edge, and too small to change the account. Median PF by entry
     (dev / unseen / ES): limit 0.96 / 0.94 / 0.63, reject 1.08 / 0.95 / 0.89, absorb 1.08 / 1.05 / 0.61. Not used.

228. **Calendar days as their own long trades (pre-FOMC, turn of the month, pre-holiday): rejected** (2026-12-09, the
   user: "just keep thinking of new ideas"; `research/zoo/calendar_legs.py`,
   `verification/zoo/stage224_calendar_legs*.{csv,txt}`). Section 75 tested calendar days only as filters on the band;
   as standalone long MNQ trades they are new: the pre-FOMC drift (Lucca and Moench 2015) on FOMC days, which the band
   sits out (section 180), out at 13:55 (the news rule from 13:59), in at 09:35 or 18:00 the evening before; the turn of
   the month (the last trading day and the first three, 09:35-15:55); the day before a market holiday. Stop none / 100
   points; a pass needs PF > 1 on dev NQ, unseen NQ, ES and 2011-14.
   - 1 of 8 passes: FOMC days from 18:00 the evening before to 13:55, no stop: PF 1.05 / 3.83 / 1.89 / 1.93 (40 / 43 /
     16 / 30 trades; dev up in 2 of 5 years), the worst day -$1,179 a contract. Every 100-point stop fails on dev
     (0.21-0.32 on FOMC days: the morning shakes it out). The turn of the month: 0.97-0.98 dev, 0.87 on 2011-14; the
     pre-holiday day: 0.79-0.86 dev.
   - **The account test (fixed before running; FOMC days with an 08:30 release skipped, the news rule) fails: 5 of 55
     unseen starts lost** (shipped 0; at 3 contracts with no stop one bad statement morning is $3,500), the 2011-14
     median $1,359 to $1,344; dev median $12,739 to $14,648. Not used.

229. **Toby Crabel's narrow-range days (NR4 / NR7 / inside day) with an opening-range breakout: a real pattern, but its
   value is extra size beside the band; not used** (2026-12-09; `research/zoo/narrow_range.py`,
   `verification/zoo/stage225_narrow_range*.{csv,txt}`). Never tested here. Rules fixed before running: day i-1 the
   narrowest of 7 / 4 sessions or inside day i-2, or every day (the control); stop orders a tick past the first 15 / 30
   minutes' range until 12:00, the stop the other side (at most 100 points), out 15:55 or 2R, one a day. A pass needs
   PF > 1 on dev NQ, unseen NQ, ES, the live months and 2011-14 and a PF above the every-day twin on dev and unseen.
   - **4 of 12 pass, all with the 30-minute range** (chance would give about none with five sets). NR4, 30 minutes, out
     15:55: PF 1.21 / 1.46 / 1.86 / 1.19 / 1.35 (306 / 331 / 124 / 22 / 261 trades, +$6,722 / +$17,758 a contract);
     the every-day control 0.96 / 1.10 / 1.18 / 0.76 / 1.12. Crabel's expansion after contraction holds on NQ and ES.
   - **The account test (fixed before running: beside band + gold, sized like them, no trade on FOMC or no-trade news
     days) fails for all four**: NR4 30 out-15:55 lifts the median $12,739 to $22,883 (dev) and $18,098 to $27,320
     (unseen) with no start lost, but 2011-14 falls $1,359 to $915 (the pick by the usual rule, inside day 30 / 2R, falls
     on dev: $11,805). A follow-up fixed before running, the leg only from +$3,500 (section 213's gate): dev $17,735,
     unseen $23,820 (10th percentile $13,122 to $11,094), 2011-14 unchanged (never that far ahead): a tie there.
   - **But 29% of its trades overlap a band trade in time, always the same side** (86 of 294 dev, 89 of 320 unseen): 6
     MNQ at once, past the user's 3. Without those trades (follow-up 2, fixed before running) the gain is gone: dev
     $13,509, unseen $17,146 (below shipped), 10th percentile $9,629. The narrow-range day's value is more contracts on
     the band's own trend days, which the shipped 4 / 5 / 6 option (section 205, off by the user's choice) already is.
     Not used.

230. **Re-picking the band's settings every month from recent results (the "Swift Algo X" clip): rejected**
   (2026-12-09; a TikTok the user sent, @chart.traders "I don't think there's a better indicator": the invite-only
   TradingView indicator "Swift Algo X" on NAS100 1-minute in bar replay, Buy / Sell labels with target and stop boxes
   at about 2.5-3R; `research/zoo/adaptive_band.py`, `verification/zoo/stage226_adaptive_band.txt`). Its page is gone
   (404); its listing's own words (a search result): a volatility-band model with a "Brute-Force Optimization Engine"
   that "runs 24 parallel historical simulations in the background" to pick its settings. An indicator that picks its
   settings on the chart's own history looks best on that history; replaying past bars shows exactly that. The shipped
   band is a volatility-band breakout already, so the claim to test is the re-picking (sections 68 and 91 picked once
   and checked later; a rolling re-pick is new). Rules fixed before running: 24 settings (band width 0.8 / 1.0 / 1.2 x
   hard stop $150 / $200 x target 2 / 2.5 / 3R / none; the shipped one among them), each month the best by net or PF
   over the prior 3 / 6 / 12 months trades the month; a pass needs more net than the shipped fixed setting over the
   same months on dev NQ, unseen NQ, ES and 2011-14.
   - **0 of 6 rules pass.** Re-picking every 3 months loses $3,000-4,900 against fixed on dev, unseen and 2011-14 at 1
     contract (PF 1.55 / 1.58 / 1.20 against 1.66 / 1.67 / 1.31): last quarter's best setting is mostly last quarter's
     luck (18-20 different settings picked, the shipped one 2-4% of months). The best rule, 6 months by net: -$54 dev,
     +$129 unseen, +$132 ES, +$3,141 2011-14 (a tie on three sets). The shipped setting ranks 5th / 8th / 9th / 5th of
     24 fixed ones by net, within 4-17% of the best in hindsight. Not used: the band keeps fixed settings.

231. **The stochastic crossover scalp ("LongShort PRO v2" clip): rejected** (2026-12-09; a TikTok screen recording the
   user sent, "The best indicator that I know": TradingView's "LongShort PRO v2" on spot gold 1-minute around 03:00 New
   York on Nov 6 2026, its settings on screen: %K crossing %D below 20 (LONG) / above 80 (SHORT) on the 1-minute and
   30-second timeframes, both directions, stop 0.1%, target 0.2%; its table +$2,487.79, +4.98% on $50,000; never tested
   here: a stochastic oscillator). `research/zoo/stoch_scalp.py`, `verification/zoo/stage227_stoch_scalp.{csv,txt}`.
   Rules fixed before running (the 30-second timeframe is not held: the 1-minute signal alone): stochastic 14 / 5 bars
   (%K 3-bar, %D 3-bar), in at the next open plus a tick, one position at a time, stop / target 0.1 / 0.2% (as shown)
   or 0.2 / 0.4%, out after 240 bars or the session's end, all hours (but the daily break) or the day session; 1-minute
   bars, prices at today's level; MGC / MNQ / MES at $0.62 a side.
   - **All 48 market-variant pairs lose: PF 0.72-0.98** on gold 2009-17 and 2018 - Mar 2025, NQ 2015-19 and 2020 - Jun
     2025, ES 2020-24 and the live MNQ export; 1,000-10,000 trades a year; at 1 MGC on gold 2018-25 -$12,700 to
     -$131,000. Before any cost (no fees, no slippage; the clip's settings) the signal is break-even: gold PF 1.08 /
     1.00, NQ 0.97 / 0.97, ES 0.99, live 0.94; 34-37% of trades reach 2R where 33% breaks even. The stochastic cross
     has no edge, and thousands of trades a year at a 0.1% stop pay the spread away. The clip's +4.98% is one chart
     window. Not used.

232. **The "86 model" (overnight high after a 09:30 open near it): rejected** (2026-12-09; a TikTok the user sent,
   @quanliquidity1 "How to Trade the NY AM Session", a paid "P2P 86 Model" indicator on MNQ; its table: 09:30 above the
   midnight open, the overnight high formed after the low, 09:30 within 25% of the overnight range below the high, "H:
   94.3%"; a "Golden Ticket" long after a dip, the target the overnight high). `research/zoo/eightysix.py`,
   `verification/zoo/stage228_eightysix.{csv,txt}`. The audio could not be transcribed here, so the rules are the ones
   on screen. Rules fixed before running: that setup (short the mirror); first the claim (how often the overnight
   extreme trades from 09:30 to 12:00 / 16:00), then a trade: in at 09:35 or a limit 10% / 20% of the overnight range
   below the 09:30 open (09:35-11:00), the stop 10% / 20% of the range (at most 150 points), the target the overnight
   extreme, out at 12:00; grid 6; pass PF > 1 on all five sets.
   - **The 94.3% is 81-83% by 12:00 and 85-86% by 16:00** on every set (dev, unseen NQ, ES, 2011-14, live; the setup
     on 46-50% of days). **0 of 6 trades pass:** PF 0.30-1.20, every one under 1 on 2011-14 (0.40-0.58) and most
     under 1 on unseen NQ (0.76-1.03). An 82% chance of touching a level 0-25% of the range away is paid for by the
     18% that run the other way: the stop that survives the dip is about as big as the move left. Not used.

233. **Midnight "daily high / low zones": rejected** (2026-12-09; screenshots of a TikTok the user sent, @chebito87:
   "an indicator that predicts the daily high and low", zones drawn at 12:00 AM, longs at the low zone with the target
   the high zone; "90% winrate over 4 years" on a chart of "daily extreme inside zone (%)", High / Low near 90% and Both
   near 80%; another chart about 90% of days within +-0.25 ADR20 of the forecast centre). `research/zoo/daily_zones.py`,
   `verification/zoo/stage229_daily_zones.{csv,txt}`. The "90%" is the share of days the day's high landed inside a
   zone, not a trade win rate, and the forecast itself is not shown, so this tests the plainest one: the midnight open
   plus / minus the median distance to the day's high / low in ADR20s over the previous 250 days (nothing from the day
   itself). Rules fixed before running: the day 00:00-16:00; zones the centres +- w ADR20; a limit at the low zone's top
   ("edge") or centre, the stop a tick under the zone, the target the high zone's bottom (short the mirror), the first
   zone reached, out at 15:55; grid 8 (w 0.10 / 0.25 x edge / centre x from 00:00 / 09:30); pass PF > 1 on all five.
   - **The plain forecast covers 50-57% of highs, 44-51% of lows and 26-33% of both at +-0.25 ADR20**, not 90 / 90 / 80.
     Either the paid indicator forecasts far better than anything seen in this project, or its chart measures something
     easier (a zone drawn or moved after the fact, or a wider zone); a +-0.25 ADR20 zone is already half an average
     day's range wide.
   - **0 of 8 trades pass.** Every variant loses on 2011-14 (PF 0.39-0.63); from 00:00 most also lose on unseen NQ
     and ES. Closest: the 09:30 centre entry at w 0.10, PF 1.33 dev / 1.33 unseen NQ / 1.47 ES / 2.17 live (12 trades)
     but 0.46 on 2011-14, a 21-33% win rate. It fails the rule fixed before running and is not re-tuned. A w 0.25 edge
     trade risks $1,450-1,930 at 3 MNQ on average, nearly the whole $2,000 trail. Not used.

234. **Fresh supply / demand zones on gold: rejected (a first pass was a simulation bug)** (2026-12-09; a TikTok
   screen recording the user sent, @salmanxaulab "Xau_lab": MT5 XAUUSD 12-minute, a "BUY ZONE" at the base a rally
   left from and a "SELL ZONE" at the base a drop left from, a limit fill at each and about $50-60 each way). The zones
   are drawn by hand, so this tests the standard rule. Section 220's order block (5-minute NQ toward the Asia levels)
   was different. `research/zoo/supply_demand.py`, `research/zoo/supply_demand_checks.py`,
   `verification/zoo/stage230_supply_demand{.csv,.txt,_v2.csv,_v2.txt,_bug_*.txt}`.
   Rules fixed before running: 12-minute bars, ATR the previous 50 bars' mean range; a leg out is a bar with a body
   of at least 1.5 ATR, the base the bar before it (no gap between them), the zone the base's low to high (at most
   1.5 ATR); live once a close within 6 bars is k ATR (3 / 5) past the zone without coming back; then 5 days, first
   touch only. On 1-minute bars: a limit at the near edge (a tick through), the stop a tick past the far edge (at most
   30 gold points), the target 2R / 3R / the leg's extreme; one position at a time; no entries 16:30-18:00, out at
   16:50. Gold at today's $4,500 level, 1 MGC, $0.62 a side. Grid 6. Pass: PF > 1 on gold 2009-17 and 2018 - Mar 2025.
   - **The first run "passed" 6 of 6 (k 3 2R: PF 2.10 / 1.85), and that was a bug.** The trade loop took zones in
     the order they went live, so a zone the price had already run through during an earlier trade was "filled" at
     the next bar's open, past the whole zone, and that bar's stop check booked the exit at the stop price. A stop
     above a long's entry is a sure profit. A quarter of the trades (339 of 1,461 on 2018-25) were these.
   - The checks run on that version did not catch it, and their numbers are void (`_bug_*.txt`). The placebo (the
     same loop at random bars) gave PF 0.97 because random "zones" are rarely run through like real ones. The
     account test (median +$11,212 dev but 2 starts lost) and the follow-up behind the +$3,500 gate (passed: no starts
     lost, median +30%) are also void. One wording error in them: the zone trades there were sized like the gold leg
     (1 / 2 / 3 MGC by the profit steps, so 3 behind the gate), not "1 MGC".
   - Found while writing the bot: a live bot keeps resting orders, so the test was rewritten bar by bar
     (`run_live`): the zone the price reaches first takes the trade, a zone touched while a trade is open is used up,
     and an open through the whole zone fills there and is stopped at once (a tick and fees lost).
   - **Corrected: 0 of 6 pass, both ways.** In zone order with the fix: gold PF 0.77-1.06 (k 3 2R 0.93 / 0.92). Bar by
     bar: gold PF 0.73-0.90 (k 3 2R 0.90 / 0.85, -$6,402 at 1 MGC over 2018 - Mar 2025); NQ / ES 0.66-1.07. Yahoo's
     GC=F 5-minute bars Sep 29 - Dec 8 2026: PF 1.15 on 44 trades (2.18 with the bug). Not used.
   - The same check on the shipped legs: `harness.walk` books a stop on the fill bar the same way, but none of the band
     and gap trades entered at or past their stop (0 of 1,145 on 2015-19, 0 of 1,397 on 2020-25).

235. **The strong low after a break of structure, bought on the inducement sweep: rejected** (2026-12-09; a TikTok
   the user sent, @thetradinglab: "don't sell the break of a low"; the low that made the break of the last high is
   the "strong low", the smaller lows above it are liquidity; price sweeps the inducement low, taps a zone at the
   strong low and runs past the high). `research/zoo/swing_inducement.py`,
   `verification/zoo/stage231_swing_inducement.{csv,txt}`. Sections 16, 17, 193, 220 and 234 tried other entries.
   Rules fixed before running, bar by bar on 5-minute bars as a bot with resting orders:
   - Swings: n-bar pivots (n 3 / 5). A break of structure: a close past the last swing. The strong low: the extreme
     from that swing to the break; its zone runs from that bar's low to the higher of its open / close.
   - The inducement: the latest swing confirmed after the break, above the strong low. Once it is swept, a limit
     rests at the zone's top from the next bar. The stop is a tick past the strong low (at most 150 NQ / 30 ES / 30
     gold points); the target 2R / 3R / the high since the break. A close past the strong low cancels the setup.
   - Fills and exits: an open past the limit fills at the open; an open past the stop is out at once. One position
     at a time; out at 16:50; $0.62 a side.
   - Grid 6. Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.
   - **0 of 6 pass:** PF 0.71-0.94 on every NQ / ES / gold set (live MNQ 0.75-1.07, 151-252 trades). With a 2R
     target 29.5-31.4% of trades win (live 31-32.5%), below the 33.3% that breaks even before any cost. Thousands of trades (2,400-7,400
     a set), so this is not a thin sample. Not used.
   - The same message's other clip, @viptrading2026's "Market Prediction Indicator" (an "AI trading signal" SELL
     label with a 2.8R box), shows no rule and cannot be tested.

236. **Break of structure + fair value gap ("BOS + FVG = precision entry"): rejected** (2026-12-09; a TikTok the
   user sent, @ceejay.trades: after a change of character / break of structure, a long from the gap the breaking leg
   left, the stop under the gap or order block, the target the "liquidity" high). Section 220 tested the gap / order
   block only toward an untaken Asia level in the morning; this is the plain version. `research/zoo/fvg_bos.py`,
   `verification/zoo/stage232_fvg_bos.{csv,txt}`. Rules fixed before running, bar by bar on 5-minute bars as section
   235 (3-bar swings):
   - A break of structure: a close past the last swing. The breaking leg's last 3-bar gap; a limit at its top or middle
     from the next bar. The stop a tick past the gap ("gap") or the leg's start, the strong low ("low"). The target 2R
     or the high since the broken swing (at least 1R). A close past the stop level cancels the setup.
   - Grid 8. Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.
   - **0 of 8 pass.** Stops at the gap: PF 0.19-0.85 on NQ / ES, 6-23% of trades win. The stop is a few points, so
     the noise and the costs take it. Stops at the strong low: PF 0.80-0.95 on NQ / ES (32-35% win at 2R, about
     break-even before costs); live MNQ 0.94-1.08. Gold 0.33-0.91. 1,300-15,500 trades a set. Not used.

237. **The VIX and the band: nothing to filter** (2026-12-09, the user: "keep testing new ideas"). Sections 149-154
   sorted the band's days by realized range; the VIX is the options market's forecast. `research/zoo/vix_regime.py`,
   `verification/zoo/stage235_vix_regime.txt`. The shipped band + gap trades by the prior close's VIX, its 1-year
   percentile, VIX / VIX3M, the VIX's daily change and VIX9D / VIX, in fifths; dev to look, unseen to check.
   - Every fifth of every measure is profitable on both: PF 1.15-3.50 on dev, 1.38-3.02 on unseen. More dollars come
     on higher-VIX days (bigger moves), and the PF does not follow. The orderings do not repeat: the VIX's daily change
     puts dev's worst fifth (falling VIX, PF 1.36) as unseen's best (3.02). No filter or size rule; the band does not
     depend on a volatility regime.

238. **Intraday periodicity (the same half-hour's direction on past days): rejected** (2026-12-09; Heston, Korajczyk
   and Sadka 2010 find it in stocks). `research/zoo/slot_periodicity.py`, `verification/zoo/stage233_slot_periodicity.{csv,txt}`.
   Rules fixed before running: 13 half-hours 09:30-16:00; a slot trades its own mean's way over the last L days (L
   20 / 60 / 250) when |t| >= 1 / 2, or yesterday's same slot's way (L 1); in at the slot's open, out at its close, a
   tick each way, $0.62 a side. Pass: PF > 1 on dev, unseen NQ, ES, 2011-14 and live.
   - **0 of 7 pass:** PF 0.55-1.11 (dev 0.75-0.93, unseen NQ 0.79-0.95, ES 0.55-0.86); yesterday's slot alone PF
     0.86-0.95 over 1,300-17,700 trades. Index futures' half-hours do not repeat.

239. **Gold by the clock (long in Asian / London hours, short in New York hours): rejected on the account**
   (2026-12-09; gold's return has been found to come outside New York hours, e.g. around the London fix). Section 226
   tested NQ's overnight drift; gold's is new. Take Profit Trader's day runs 18:00-16:55, so an evening-to-morning hold
   is inside one day. `research/zoo/gold_clock.py`, `verification/zoo/stage234_gold_clock{.csv,.txt,_account.txt}`.
   Rules fixed before running: long 18:05-03:00, 03:00-08:20, 18:05-08:20; short 08:20-13:30, 10:00-13:30; long
   13:30-16:50; no stop or 0.5%; spot gold at today's $4,500, 1 MGC, a tick each way, $0.62 a side. Pass: PF > 1 on
   2009-17 and 2018 - Mar 2025.
   - 3 of 12 pass, barely: long 18:05-03:00 with no stop (PF 1.16 / 1.07, 5 / 9 and 7 / 8 years up, about $1,900 /
     $500 a year at 1 MGC), the whole night long (1.02 / 1.02), short 08:20-13:30 with the 0.5% stop (1.09 / 1.02).
     On Yahoo's GC=F of the last 60 days: 0.66 / 0.80 / 1.36.
   - **The account test** (fixed before running; the pick, the highest 2009-17 PF: 18:05-03:00 long, no stop; sized
     like the gold leg, beside band + gold carry): **fails badly.** Lost starts 0 to 12 of 49 (dev), 0 to 18 of 55
     (unseen), 0 to 12 of 39 (2011-14); the median falls on all three ($12,739 to $10,868, $18,098 to $12,251, $1,359
     to $855). Over unseen's account days the hold lost $1,679 at 1 MGC. A 9-hour gold hold with no stop, at up to 3
     MGC, is too much for a $2,000 trail. Not used.

240. **Adding a contract to a winning band / gap trade (pyramiding, within 3 contracts): rejected** (2026-12-09).
   Section 207 noted a video's pyramiding but never tried it on the band; sections 30 / 56 add on a strong break at the
   entry. `research/zoo/pyramid_look.py`, `research/zoo/pyramid.py`,
   `verification/zoo/stage236_pyramid{_look,}.txt`.
   - **The add alone** (1 contract in at the level + a tick, out with the trade; the level traded on a bar before the
     exit's): at +0.1% from the entry it comes on 41-59% of trades with PF 1.67 / 1.90 / 1.65 / 1.34 / 4.19 (dev /
     unseen NQ / ES / 2011-14 / live), as good as the base trade. At +0.2%: 1.41 / 1.66 / 1.73 / 1.29 / 3.59.
   - **The account test**, fixed before running, 6 variants, none while guarded:
     - "early": while a trade's size is under 3, one more at the level;
     - "at3": at 3, in with 2 and the third at the level;
     - "both"; each at +0.1% and +0.2%.
     Pass: no more starts lost, and the median up on dev, unseen and 2011-14.
   - **0 of 6 pass:** no starts lost anywhere, but dev's median falls in every variant ($12,739 to $10,222-12,533).
     "early +0.1%" raises unseen ($18,098 to $19,334) and 2011-14 ($1,359 to $2,054) but drops unseen's worst start
     from $7,616 to $678 and dev's from $1,019 to -$325. "at3" lowers the median on dev and unseen. The add pays per
     trade, but the extra risk comes exactly when a trade has given back its gain, and the $600 day stop and the size
     steps turn that into lower account results. Not used.

241. **The order-flow "delta flip" after a morning drive: rejected** (2026-12-09; a TikTok the user sent,
   "DeltaDynamics ... first ever order flow on TradingView": NQ on Nov 25 2026, a 09:30-09:50 selloff with the delta
   bars selling, the delta turning to buying at the 09:55 low, a long that runs up). True delta needs bid / ask
   trades; on bars the standard stand-in is the close location (volume x (2 (close - low) / (high - low) - 1)).
   Section 225 entered the drive reversal on price, 222 on volume spikes; the delta flip as the trigger is new.
   `research/zoo/delta_flip.py`, `verification/zoo/stage237_delta_flip.{csv,txt}`. Rules fixed before running
   (1-minute regular-hours bars with volume: NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24):
   - The drive: by 11:30 the day's low D x the 14-session average range under the 09:30 open (D 0.25 / 0.4; short
     the mirror).
   - The trigger: the stand-in summed over the last W bars (5 / 10) turns from selling to buying, the close above the
     low; in at the next open.
   - The stop a tick past the day's low (4-100 NQ points); the target the 09:30 open (at least 1R) or 2R; one trade a
     day; grid 8. Pass: PF > 1 on all three.
   - **0 of 8 pass:** NQ PF 0.79-0.99 on both periods (dev best 0.99, unseen 0.79-0.96), ES 0.76-1.14; 17-36% of
     trades win. When the selling eases on a drive day, the drive mostly goes on. The clip shows one day. The live
     MNQ export has no volume, so there is no live check. Not used.

242. **The "Rubber Band" z-score mean reversion: rejected** (2026-12-10; an X post the user sent, @Loofyb0i: a bot
   said to make $210,219 in 47 days, 71.4% winners, on 148 Hyperliquid stock perps, long only). Its rules as posted:
   z = (price - the 240-minute mean) / the stretch; the half-life of z from a fitted mean-reverting model, at most 60
   minutes; buys at z -2 / -2.5 / -3 / -3.5; sells all at z >= -0.25; a stop (an example cut at z -4.5) and a time
   stop. Sections 2 and 13 faded stretches by VWAP and the noise band; this z-score with the half-life filter is new.
   `research/zoo/rubber_band.py`, `verification/zoo/stage238_rubber_band.{csv,txt}`. Rules fixed before running
   (1-minute bars):
   - z from the last 240 closes' mean and standard deviation. The half-life from z's AR(1) slope over 240 bars.
   - 3 slices (the user's 3-contract cap) at z -2 / -2.5 / -3, in at the next open + a tick.
   - Out at z >= -0.25, z <= -4.5, 120 minutes, or 16:50 New York.
   - Grid 8: all hours / 09:30-15:30 entries x long / both sides x the half-life filter on / off.
   - Pass: PF > 1 on NQ 2015-19, NQ 2020 - Jun 2025, ES 2020-24 and the live MNQ months.
   - **0 of 8 pass:** PF 0.81-1.02 on NQ, 0.79-0.92 on ES, 0.78-1.00 live, 0.88-0.98 on gold; 57-63% of trades win,
     near the post's 71%, but the losers are bigger. Before any cost (all hours, long, the filter on) it is still
     break-even: NQ 0.98 / 0.97, ES 1.07, live 1.00, gold 1.00. There is no snap-back to harvest in index or gold
     futures at this scale, and about 1,000 trades a year at 2.1 slices each would pay about $5,000 a year in costs
     per contract set. The post's $210K is 47 days of one market (stock perps, long only, in a rising tape), and it
     cannot be checked. Not used.

243. **Big down days: the bot already shorts them** (2026-12-10; a TikTok clip, @nqbaylee: "life when you short the
   nasdaq", 10 NQ short from 26,575.75 on a -3% day, up about $100K. No rules, one trade). A check, not a new rule:
   how the shipped band + gap trade does by the size of the day's move (RTH close vs the prior close).
   `research/zoo/big_days.py`, `verification/zoo/stage239_big_days.txt`. Per MNQ, after costs. **Corrected
   2026-12-14**: the first run measured the day's move on the month-scaled history, wrong on the first day of each
   month (the live export is not scaled, so its rows stand); the dev / unseen rows are now from the rebuilt public
   data in real prices (the first run's: down 2.5%+ dev 55 days +$178, unseen 102 days +$144).
   - Days down 2.5% or more: dev 35 days, +$275 a day; unseen 75 days, +$186 a day; live 6 days, +$600 a day. The
     first trade is a short on 26 of 26, 50 of 51 and 6 of 6 traded days.
   - Days down 1.5-2.5%: +$154 / +$96 a day. Days up 1.5% or more: +$134 / +$107 a day (long first almost always).
   - Days inside +/-1.5% (about 80% of days): -$2 / -$4 a day.
   The bot's profit comes from the big days, both ways, and it takes the short side on crash days as the clip did, at
   a size the $2,000 drawdown survives (10 NQ is $200 a point, so the drawdown is 10 points). The quiet days cost
   almost nothing, so there is little to gain by skipping them even if they could be told apart in the morning
   (docs 237: the VIX could not). Nothing changed.

244. **The tight-stop flush reversal: rejected** (2026-12-11; a TikTok clip, @blake_coree: "Bro caught the WHOLE
   reversal", an NQ long at the low of a sharp 1-minute flush, the stop 2.75 points under it, the target 17-30
   points, 6-10 R; one trade shown in hindsight). Docs 225 tested reversals after the opening drive with 2R and level
   targets; new here: any time of the day, the stop right under the flush low and a far target.
   `research/zoo/flush_reversal.py`, `verification/zoo/stage240_flush_reversal.{csv,txt}`. Rules fixed before
   running (1-minute bars): a flush is a 15-bar low at least F x the median bar range (60 bars) under the 15-bar
   high; within 5 bars a bar closes above the previous bar's high with the low unbroken; in at the next open + a tick,
   09:35-15:30; the stop a tick under the low (risk at most 4 median ranges); out at R x risk, the stop, 60 minutes
   or 15:55; short the mirror. Grid 12: F 8 / 12 x R 3 / 6 / 10 x long / both. Pass: PF > 1 on NQ 2015-19,
   NQ 2020-25, ES 2020-24 and the live MNQ months.
   - **0 of 12 pass.** NQ 2015-19 PF 0.87-0.99, NQ 2020-25 0.88-1.05, ES 0.75-1.28, live 0.32-0.97; 15-29% of
     trades win. The far targets are rarely reached (R 6 and R 10 win about as often), so most winners are the
     60-minute exit, and the many small stop-outs eat them: the flush low is retested and broken more often than not.
   The clip shows the one flush that held. Not used.

245. **A "trading strategy tier list" against this file; trend-line breaks: rejected** (2026-12-11; a TikTok,
   @lifeofpoboy: S ICT, A order flow, B break and retest, C supply / demand and support / resistance, F trend lines,
   Elliott waves, harmonics, pattern trading, "worst of all time" the opening-range breakout). His ranking against
   what was tested here:
   - ICT (sweeps, order blocks, FVG, inducement, CHoCH): sections 16, 193, 220, 225, 235, 236: all rejected.
   - Order flow: not testable on bars (203); the bar stand-ins (222, 227, 241) rejected.
   - Break and retest / support and resistance: 10 (320 variants), 2, and the level ideas 232, 233: rejected.
   - Supply / demand: 234 rejected.
   - The opening-range breakout: as a plain ORB it loses (2, 202), but an opening-range breakout after a narrow-range
     day (229) and the capped overnight-bias ORB (213) are the only new edges found since the band, and the shipped
     band itself is a breakout from the open's noise area. On this evidence his "worst" is the best family he lists.
   Trend lines had not been tested (Elliott counts and chart patterns need judgment). `research/zoo/trend_lines.py`,
   `verification/zoo/stage241_trend_lines{.csv,.txt,_account.txt}`. Rules fixed before running (5-minute regular-hours
   bars, lines from today's bars): a down line through the last two known swing highs (k bars each side), the later
   lower, no close above it since; a close above it, in at the next open + a tick (09:45-15:00); the stop a tick under
   the low since the later swing (risk at most 1% of price); out at 2R / 3R / 15:55; short the mirror. Grid 12: k 3 /
   5 x 2R / 3R / no target x long / both. Pass: PF > 1 on NQ 2015-19, NQ 2020-25, ES and the live months.
   - **1 of 12 passes, barely** (k 3, no target, both sides: PF 1.01 / 1.05 / 1.05 / 1.23); long-only NQ is 1.07-1.21
     but fails ES (0.83-0.92): mostly NQ's upward drift.
   - **The account test (fixed before running: beside band + gap + gold, on the band's own bars, sized like the band,
     added only if no set loses more starts and the median rises on dev, unseen and 2011-14) fails badly**: no starts
     lost anywhere, but the median falls from $12,739 to $1,351 on dev, $18,098 to $10,518 on unseen and $1,359 to
     $1,342 on 2011-14. About 330 near-break-even trades a year (PF 1.03-1.06 at 1 MNQ) eat the day stop and hold the
     account below the size steps. Not used.

246. **A gradient-boosted tree calling the next 5 / 15 minutes: rejected** (2026-12-11; an X post the user sent,
   @crbpite8, in Chinese, with referral links: a Polymarket bot on the 5-15-minute crypto up / down markets said to
   have made $285,484, 148 trades an hour at about $23.59 each; a gradient-boosted tree scores up vs down from the
   price against the window's start, the volatility, the time left and the order book, buys the side whose model
   probability beats the quoted price, and ranks trades by how fast the money comes back). Polymarket's edge would be
   a mispriced quote, which futures do not have, so the test is whether such a model calls direction well enough to
   pay for a futures trade. Section 196 used a model only as a filter on the band's trades; this one trades alone.
   `research/zoo/gbm_direction.py`, `verification/zoo/stage242_gbm_direction.{csv,txt}`. Rules fixed before running:
   1-minute bars, decisions every 5 minutes 09:45-15:40; features in volatility units (returns over 1-60 minutes,
   the move from the open, the place in the 30-minute range, the volatility regime, the time of day, the time left
   in the 15-minute window and the move since its start, the weekday); scikit-learn's HistGradientBoosting (200
   trees), trained on NQ 2015-17 only; long at p >= 0.52 / 0.55 / 0.58, short at 1 - p, out 5 or 15 minutes later.
   - **The model knows nothing out of sample**: AUC 0.72-0.74 on its training years, 0.498-0.517 on NQ 2018-19,
     NQ 2020-25, ES and the live months (0.5 is a coin). It learned its training data's noise.
   - **0 of 6 pass**: PF 0.89-0.98 on NQ 2018-19, 0.93-1.01 on NQ 2020-25, 0.55-0.71 on ES, 0.84-1.00 live; 47-51%
     of trades win after costs.
   The post's numbers come from beating retail prices on a prediction market, not from foreseeing the price, and
   cannot be checked. Not used.

247. **"Top-ticking" the evening session at the day's high / low: rejected** (2026-12-13; a TikTok clip,
   @zyrotradezz: "I just want to toptick", 10 NQ sold with a resting limit at the evening high around 20:30 New York,
   held to about +$20,000; one trade shown in hindsight). Sections 193, 220, 226, 232 and 233 tested Asia / overnight
   levels and drift; new here: resting limits at the day session's own high and low in the evening that follows.
   `research/zoo/evening_fade.py`, `verification/zoo/stage243_evening_fade.{csv,txt}`. Rules fixed before running
   (1-minute bars): from 18:00, if the evening opens inside the 09:30-16:00 range, a sell limit at its high and a buy
   limit at its low (the first fill trades, a tick through needed, one a night); the stop 0.15 / 0.3 x the 14-session
   average range past the level (touched on the fill bar = stopped); out at 2R or the range's midpoint, else at 23:59
   (no fills from 23:00) or 03:00 (no fills from 02:00). Grid 8. Pass: PF > 1 on NQ 2015-19, NQ 2020-25, ES 2020-24
   and the live months.
   - **0 of 8 pass.** NQ 2015-19 loses in every variant (PF 0.74-0.84, 292-350 trades); NQ 2020-25 0.75-1.18; ES
     1.85-2.22 (101-117 trades, Nov 2020 on) and live 0.74-2.61 (25-35 trades) look good, but on short samples, and
     the longest NQ set says no. The same level faded in one market and era and not another is what chance looks like
     with 8 variants. Not used.

248. **Alex G's engulfing retest of a broken key level: rejected** (2026-12-13; a TikTok, @tristrading: "3 of the
   biggest traders on Instagram": TJR, the New York open sweep + FVG (sections 16-17, 236: rejected); Mamba FX, the
   first breakout of the opening range with a tight stop (2, 10, 202: rejected as plain rules; 229's narrow-range
   version is the one that held); Alex G, "a key level breaks ... an engulfing candle ... a 1:2"; the clip's point is
   one setup every day rather than five trades a day, which is how the band already trades).
   `research/zoo/level_engulf.py`, `verification/zoo/stage244_level_engulf.{csv,txt}`. Rules fixed before running
   (5-minute regular-hours bars): levels the prior session's high / low, the overnight high / low or both; a close
   through a level, then within 12 bars a bar that touches it from the far side (at most 0.1 x the 14-session average
   range past it), closes back on the break side and engulfs the bar before; in at the next open + a tick; the stop a
   tick past the two bars (risk at most 0.25 x the average range); 2R or 15:55; at most 2 a day. Grid 6: levels x
   entries until 12:00 / 15:00. Pass: PF > 1 on NQ 2015-19, NQ 2020-25, ES 2020-24 and the live months.
   - **0 of 6 pass.** NQ 2015-19 loses in every variant (PF 0.72-0.93); NQ 2020-25 0.83-1.15; ES 0.23-1.72; live
     4-10 trades. On NQ 30-36% of trades win against the 33% a 2R target needs to break even, and the setup is rare (14-70
     trades a year), so it could not carry an account either. Not used.

249. **The band + gap trade by calendar day type: nothing to skip or size** (2026-12-14, the user: "just keep
   thinking about new ideas"). Option-expiry Fridays, quarterly expiries, the turn of the month, the month's last day,
   the days before and after a market holiday, Mondays and Fridays: documented market effects, not split here before
   (only gold by weekday, 46). `research/zoo/calendar_days.py`, `verification/zoo/stage245_calendar_days.txt`. Fixed
   before running: a day type is a skip candidate only if its trades lose (PF < 1) on both NQ 2015-19 and NQ 2020 -
   Jun 2025, a size-up candidate only if its PF is at least 1.5x the other days' on both; FOMC days left out. The days
   were rebuilt from the public NQ history in a new container (unseen reproduces section 243 exactly, dev within a few
   percent: 170.8 vs 177.8 dollars a day on the big down days).
   - **No day type qualifies.** Dev's losers turn into winners on unseen: quarterly expiry PF 0.47 -> 1.36, the
     month's last day 0.32 -> 1.37, option-expiry Fridays 0.88 -> 2.27; the strongest unseen type (Fridays, 2.16) is
     average on dev (1.73 vs 1.60). Each type is 20-270 trades a period, small enough for these swings to be noise.
   The band earns the same on every kind of day. Nothing changed. (A repeat: section 75 ran these buckets on
   2026-11-24 with the same answer; this one adds nothing new except the rebuilt data.)

250. **The band + gap trade in bull and bear markets: works in both; and an audit of the month-scaled history**
   (2026-12-14, the user: "keep testing"). Sections 149 and 155 split calm / wild markets and longs / shorts; the
   market's direction was never used. `research/zoo/regime_200d.py`, `verification/zoo/stage246_regime_200d.txt`.
   Regime: the prior close above or below the average of the 200 (and 50) closes before it, in real prices. Fixed
   before running: a side x regime cell is a skip candidate only if it loses (PF < 1) on both NQ 2015-19 and NQ
   2020 - Jun 2025 (200-day), a size-up candidate only at 1.5x the rest's PF on both.
   - **No cell qualifies; all four make money on both**: longs in a bull market PF 1.56 / 1.77, longs in a bear
     3.01 / 1.54, shorts in a bull 1.54 / 1.66, shorts in a bear 1.87 / 1.59 (the 50-day split: 1.47-2.23). The band
     needs no trend filter. Nothing changed.
   - **The audit.** The NQ history (`nq_rolls.scaled`) multiplies each New York calendar month to one level, so a
     price compared across midnight at a month change is off by about that month's move. Checked:
     - Section 243 measured the day's move on scaled closes, wrong on each month's first day: corrected there (the
       conclusion stands and is stronger).
     - The rubber band (242; a 240-minute window across midnight): without the 210-222 trades whose window crossed
       a change, NQ PF moves by 0.002 at most.
     - The engulfing retest (248; prior-day and overnight levels): without the first day of each month, PF moves by
       0.01 at most.
     - The evening fade (247), its 03:00 window: without the 26 nights that cross a month, NQ 2015-19 0.82-0.87 (was
       0.74-0.84), NQ 2020-25 0.91-1.12; still failing on 2015-19 in every variant, so the verdict stands.
     - The other tests of 238-249 work within one day's regular session, where the scale does not change. The gold
       history in `stoch_scalp.load` is scaled by month too (at 00:00 UTC, inside Asian hours); the gold tests of
       231-239 were not re-run (that data is not in this container), so their Asian-hours results carry this caveat.

251. **An afternoon breakout of the lunch range on the bot's idle days: passes the trade test, fails the account**
   (2026-12-17, the user: "keep going"). Sections 13, 197 and 208 tried fillers for the days the band sits out; new
   here: the 12:00 (or 11:30) to 13:25 range, broken from 13:30 to 15:00, on days with no band or gap trade before
   13:30. `research/zoo/midday_break.py`, `verification/zoo/stage247_midday_break{,_account}.txt`. Rules fixed before
   running (5-minute bars): stop orders a tick past the range, the first fill trades, one a day, a bar through both
   sides counted as filled and stopped; the stop the range's other side (at most one range away); 1R / 2R / no
   target; out 15:55. Grid 6. Pass: PF > 1 on NQ 2015-19 and NQ 2020 - Jun 2025, then ES 2020-24 and the live months.
   ES came back from Hugging Face (Khanhpham1992/es-futures-1m, the same `es_continuous_1m.parquet` the earlier ES
   sets used); the live months are the repository's own (tests/data, Jun 29 - Oct 16 2026).
   - **4 of 6 pass all four sets**, and the every-day control makes money too (PF 1.12-1.26 everywhere): the
     afternoon breakout of a quiet lunch is real on NQ and ES. On the idle days it is thin outside 2015-19: the pick
     (12:00, 1R) PF 1.30 / 1.03 / 1.09 / 1.01 (569 / 636 / 219 / 42 trades); by year NQ 2023 0.69, 2024 0.83, ES
     only 2022 strong (1.84); a tick worse each side: live 0.98.
   - **The account test fails badly** (fixed before running: beside band + gap on 12-month starts, sized like the
     band; the news rule, gold and 2011-14 are not in this container, so both arms run without them): dev starts
     lost 6 -> 11 of 49, median $6,739 -> $4,021; unseen none lost either way, median $14,203 -> $6,128. Hundreds of
     near-break-even trades spend the day stop and slow the size steps, as with the trend lines (245). Not used.
   - In passing: without the news rule and gold the shipped bot loses 6 of 49 dev starts (0 with them: the shipped rows of 239 / 245):
     the news rule's protection is real.

## The result (the shipped defaults, 2026-11-26, sections 1-90 and 180; research numbers, $0.62 a side)

| set | sessions | band trades (win, PF, net 1 MNQ) | gap trades (PF, net 1 MNQ) | days traded | 50K starts lost | median 12 months |
|---|---|---|---|---|---|---|
| dev NQ 2015-19 | 1,247 | 865 (42%, 1.56, $17,906) | 264 (2.09, $8,830) | 45% | 0 of 49 | $14,090 |
| unseen NQ 2020 - Jun 2025 | 1,367 | 1,067 (48%, 1.66, $32,118) | 298 (1.74, $8,774) | 45% | 0 of 55 | $19,067 |
| unseen ES 2020-24 (a cross-check) | 458 | 299 (24%, 1.29, $1,560) | 88 (0.71, -$448) | 45% | | |
| live MNQ Jun 29 - Nov 23 2026 | 104 | 49 (57%, 5.49, $5,591) | 17 (1.51, $393) | 28% | | |

With no trades on FOMC days (section 180; `zoo/verify_result.py --fomc`, `verification/zoo/stage178_result_fomc.txt`).
Before 180: dev 873 band trades (1.54, $17,395) / 272 gap (2.01, $8,522), median $14,028; unseen 1,091 (1.63,
$31,425) / 306 (1.70, $8,675), median $18,980; ES 305 (1.27, $1,489) / 89 (-$462); live 53 (5.02, $5,555) / 18
(1.44, $353).

The accounts: the news rule, the $600 day stop, 1 / 2 / 3 contracts from +$0 / +$2,000 / +$3,500 and one more on a
break 1.5 sigma past the band; the second stop step and the wild-open gap skip (61); the gap at least 0.6x (87). Pooled
104 fresh 50K starts, 12 months each: **none lost**, median **+$17,899**, 25th percentile +$12,810, 10th +$4,097, worst
+$1,437, best +$27,147; 80% reach +$10,000, 65% +$15,000, 33% +$20,000, 7% +$25,000; 42% of traded days green. A "win"
includes the break-even exits at +2 points. By period: 2015-19 median $14,090, 25th percentile $5,873; 2020-25
median $19,067, 25th percentile $16,459. (Before section 180: median $17,032, 25th percentile $12,433, 10th $3,526,
worst $1,404, best $28,053; 2015-19 $14,028 / $5,324, 2020-25 $18,980 / $15,811.)

By year, 1 contract, all trades (shipped now, with section 180): 2015 $3,624, 2016 $6,762, 2017 $1,923, 2018 $7,934,
2019 $6,493, 2020 $6,808, 2021 $9,120, 2022 $10,323, 2023 $7,039, 2024 $6,888, 2025 H1 $714, 2026 $5,985 (only 2022
lower than without it: -$262). Section 87's table, before 180: 2015 $3,574, 2016 $6,361, 2017 $1,788, 2018 $7,762,
2019 $6,432, 2020 $6,498, 2021 $8,983, 2022 $10,585, 2023 $6,811, 2024 $6,540, 2025 H1 $682, 2026 $5,908. Before
sections 61 and 87 (the figures below were for those rules): 2015 $3,543, 2016 $6,251, 2017 $2,038, 2018 $7,140, 2019
$6,360, 2020 $5,398, 2021 $8,777, 2022 $11,240, 2023 $6,074, 2024 $5,933, 2025 H1 $395; live 2026 by month Jul -$257, Aug +$511, Sep +$885, Oct
+$1,997, Nov (to the 23rd) +$2,465. (No data here for Jul 2025 - Jun 2026.)

The user's TradingView window (Aug 27 - Nov 23 2026, a fresh 50K, `zoo/tv_window.py`): the reference +$9,796, 53
trades, PF 4.25, max drawdown $670 before section 61; now (61, 87 and 180; its FOMC days had no other trade): +$10,063,
50 trades, PF 4.66, max drawdown $670. TradingView itself on the versions before: +$6,322 (section 27), +$6,345 (28),
+$9,186 (30); the reference's direction matched every time, its trade count runs higher.

**How sure is "none lost"?** (`verification/zoo/walkforward_dev_only.txt`) The protections were picked on dev and
unseen NQ together, so the 0 of 104 is partly in-sample. A walk-forward that picks on 2015-19 only loses on average
5.7% of the 2020-25 starts: the 2015-19 data cannot see the 2020 regime coming. The losses come from the $250 hard
stop, a late break-even and entries to 14:30, and every one-step change in sections 32-33 that loosens risk (a $225
stop, break-even 0.5, a band 0.9 or 1.1 sigma, the band from the open alone) loses 2.9-17% of starts. Expect a small
chance of losing a fresh account in a year like 2020, mostly in its first months; never loosen the risk settings.

**What was checked, and where (by period: 2015-19 and 2020-25 on their own; 2026-11-25).** Every shipped setting,
one step each way at least, the latest check first:

| setting (shipped) | by-period checks (earlier, pooled) |
|---|---|
| band width 1.0 sigma; noise lookback 14 sessions (sigma from at least 10 of them) | 101; 72 (162: neutral) |
| trend filter: close past the 20-session average | 100 (EMA 43, slope 81) |
| range rule 0.65; move cap 1.1 | 139 (65) |
| hard stop $200; break-even 0.4R to entry + 2 points | 139, 102 (63, 64) |
| second stop step 1.5R to entry + 0.5R | 90, 69 |
| target 2.5R | 105 (62) |
| last entry 14:00; at most 9 trades a day | 99; 98 |
| the stop moved to the band / session VWAP at the checks | 119, 74 (47) |
| checks every 30 minutes 10:00-15:00; out at 15:55 | 116, 117 (12, 40) |
| gap trade: gap 0.6x, body 3%, no wild open over 1.75x | 87, 89, 90 |
| gap trade: stop cap 30 points; out at 09:55 | 88; 137 (41) |
| size steps 1 / 2 / 3 from +$0 / +$2,000 / +$3,500 | 131, 103 |
| extra contract from 1.5 sigma; news 2-3x skip, 6x +1 | 130, 104 (67) |
| day stop $600 | 132 (54) |
| no trades on FOMC statement days | 180 (the days next to it 183; gold 181) |
| cushion guard $1,500, day stop share 0.25, strong only under $1,000 at 1.5 sigma | 129, 127, 128 (38, 50) |
| gold: move 1.5x, confirm 15 minutes, out 14:15 | 108 (39, 41) |
| gold: stop 60%, move from the 13:25 close | 109 (39) |
| gold: size on the steps; none while guarded; with MNQ | 134; 135; 133 |

**What it is not:** a trade-every-day strategy. It trades on about half of the sessions (a third live); the days it
skips are inside the noise band, against the 20-day trend or mild-news days, and every rule tried that trades them
loses accounts (sections 9, 19, 31, 33). ES is weaker than NQ (the gap trade and the strong-break contract lose there);
the bot trades MNQ.

## TradingView

`pine/mnq_clean_band.pine` is the same strategy for a TradingView MNQ 5-minute chart (add it, Strategy Tester for the
results). `tests/test_pine_clean.py` holds it to the same Python reference trade for trade on the Pine interpreter, with
one difference by design: Pine sets the take-profit from the fill price after the fill bar, so it works from the next
bar (NinjaTrader's bracket works from the fill bar). **Turn on extended hours** on the TradingView chart (the chart's settings > Symbol >
Session: Extended / ETH): the news rule reads the 08:20-08:30 bars, and without them it is off, so TradingView then
trades the mild-news days that NinjaTrader (on its ETH chart) skips, and the two disagree. The chart's top-right table
says "news n/a - turn on extended hours" when that is the case (section 172), and also shows "NOT READY" / "NO
TRADING TODAY: no 09:30 bar" and any check that is off, as NinjaTrader's dashboard does. The teal / maroon lines are
the bands: each check's level (10:00, 10:30, ... 15:00), held until the next check, with no line before 10:00.

**TradingView against NinjaTrader: what differs by design (section 173).** Check these before calling a mismatch a bug:
1. **Extended hours.** The TradingView chart needs extended hours (ETH) for the news rule, as NinjaTrader's chart does;
   without them TradingView trades the mild-news days NinjaTrader skips (its table says "news n/a"). In Aug 27 - Nov 23
   2026 that is Oct 22 and Nov 5, both winners (section 174): a regular-hours chart shows more than the live bot made.
2. **The take-profit's first bar.** Pine sets the target from the fill price after the fill bar, so it can only fill
   from the next bar; NinjaTrader's bracket works from the fill bar. A trade that hit +2.5R on its entry bar is a
   target in NinjaTrader and runs on in TradingView.
3. **Size.** TradingView sizes from its own Strategy Tester profit on a fresh $50,000 (inputs "Profit already made at
   the start $" and "Highest end-of-day balance"); NinjaTrader sizes from the live account. The same trade can be 1
   contract in one and 2-3 in the other, so compare points, not dollars, unless the inputs are set to the account.
4. **Costs.** Pine's defaults are $0.62 a contract a side and 1 tick of slippage on every fill (the research's
   figures). If the Strategy Tester's Properties tab shows other values, they were changed there.
5. **Data at the roll.** TradingView's continuous MNQ1! and NinjaTrader's dated contract (MNQ 12-26, then 03-27) differ
   by the roll gap around each roll (step 10); the bands (14 sessions back) can differ for up to 3 weeks after it.
6. **Fills NinjaTrader can see and TradingView cannot.** A refused or part-filled order (sections 168 / 170), a feed
   drop or a missing bar (160-164), a restart mid-trade (171): TradingView simulates clean fills on clean data.
Anything else (a trade on one side only on the same data, a different stop price) is worth sending me.

## Running it

NinjaTrader 8, on each funded account (both the same way):

1. **Turn off every other strategy on the account** (Control Center > Strategies tab: untick Enabled on MnqNoiseV38
   or anything else on that account). Two strategies on one account fight over the position.
2. **Install the file.** Copy `ninjatrader/Strategies/MnqCleanBand.cs` to
   `Documents\NinjaTrader 8\bin\Custom\Strategies\` (replace the old one). Open New > NinjaScript Editor, then press
   **F5** to compile; the bottom of the editor must show no errors. Close the editor.
3. **Open the chart.** New > Chart; instrument **MNQ** front month (MNQ 12-26 until the December roll); type
   **Minute**, value **5**; Trading hours **CME US Index Futures ETH** (the news rule reads the 08:30 bar); Load data
   based on **Days**, Days to load **40** or more. OK.
4. **Add the strategy.** Right-click the chart > Strategies > **MnqCleanBand** > Add. Set **Account** to the funded
   account. Leave every other setting at its default. Tick **Enabled**, then OK. Add it from the chart, not from Control Center >
   Strategies > New (there the Data Series must be set by hand: MNQ, Minute, 5, Days to load 40, and the chart's
   status box is not shown). On any other instrument or bar size it trades nothing and says WRONG INSTRUMENT / WRONG
   CHART (section 178).
5. **Check it.** The chart's top-right corner must say **Setup: OK**, the size (1 MNQ on a fresh account) and the
   news status. New > NinjaScript Output shows the settings line and every order. NOT READY: raise Days to load. NO
   TRADING: right-click the chart > Reload All Historical Data.
6. Leave NinjaTrader running through the session (09:30-16:00 New York); the strategy is flat by 15:55 every day.
7. **The cushion guard (section 38):** in group "7. Cushion guard" set "Highest end-of-day balance so far" to the
   highest end-of-day balance the prop firm's dashboard shows (0 if the account never closed a day above its start
   balance) and the trailing drawdown ($2,000 for the 50K); the same two numbers in MgcOvernightCarry (its group is "4.
   Cushion guard"). The chart then
   says CUSHION GUARD whenever the account is within $1,500 of its floor.
8. **Before Monday Nov 30** install this version: the older one would block that day (the holiday guard, section 27).
9. **Gold (optional, section 37):** copy `ninjatrader/Strategies/MgcOvernightCarry.cs` to the same folder, F5. Open an
   **MGC** 5-minute chart (front month, e.g. MGC 02-27; trading hours **CME/COMEX metals ETH**, the overnight session
   is needed), Days to load **30**. Right-click > Strategies > **MgcOvernightCarry** > the same funded account,
   defaults, Enabled. Check the Data Series is **MGC**, not MNQ (on MNQ it trades nothing and says WRONG
   INSTRUMENT, section 178), and set "Highest end-of-day balance so far" as step 7. The top-right corner says "waiting for history" until the first 08:30 check after loading, then
   OK once 14 complete sessions are loaded (NOT READY with fewer). It trades at most once a day
   (08:35 to 14:15) and sizes from the same account balance as MNQ. Expect most gold trades to lose: about 9 in 10 are
   stopped out within minutes of 08:35 for about $20 a contract (at most $141 in 2009 - Mar 2025), and the 1 in 10 that
   runs to 14:15 makes about $400 a contract (section 110). A run of 10-20 small gold losses is normal, not a fault. No
   gold trade on FOMC days (the 14:00 Fed statement falls inside its hold; TPT's news rule, section 218).

9a. **Bigger sizes once well ahead (recommended, sections 205 and 216; off until you switch it on):** MnqCleanBand >
   Properties > "3. Size": "Most contracts" **6**, "4 contracts from this profit $" **6000**, "5 contracts from" **8500**,
   "6 contracts from" **11000**. Nothing changes until the account is +$6,000; the size steps back down by itself when
   the profit falls under a step, and the day stop grows with it ($800 / $1,000 / $1,200). Gold stays at 3. Check the
   account's own contract limit first (Take Profit Trader's help center, Rule 2, checked 2026-12-07: 50K, 6 standard
   or 60 micro contracts; the most all three strategies here can hold at once is 7 MNQ + 3 MGC).

9b. **The overnight-bias ORB (optional, sections 213-216; the user's call):** copy
   `ninjatrader/Strategies/MnqOvernightOrb.cs` to the same folder, F5. Open a **second** MNQ 5-minute chart (the same
   contract as MnqCleanBand's) with trading hours **CME US Index Futures ETH** (it needs the overnight bars; on a
   regular-hours chart it says NO OVERNIGHT BARS and trades nothing), Days to load **30**. Right-click > Strategies >
   **MnqOvernightOrb** > the same funded account, defaults, "Highest end-of-day balance so far" as step 7, Enabled. It
   trades 1 MNQ at most once a day (the day's first break only), only once the account is +$3,500, skips FOMC days and
   holiday early-close days, and is out by 15:30. The chart
   says WAITING below +$3,500, NOT READY with under 16 sessions loaded, otherwise the day's side (longs or shorts only)
   or why there is no trade. It runs beside MnqCleanBand: on the few days they hold opposite sides the account holds
   the difference, and each strategy's own stop and target still work. It earned in 2020-2026 and about nothing on
   average in 2011-2019 (section 216); it never brought an account closer to its floor. At the roll, move its chart to
   the new contract with MnqCleanBand's.

9c. **During the prop firm's Test (Take Profit Trader's Classic Test; sections 219 and 223):** MnqCleanBand >
   Step2At **0** and Step3At **0** (3 contracts from day one, never more), Day profit cap **1000**, everything else as
   above (the cushion guard on, "Highest end-of-day balance" kept current). The Output window's settings line shows
   "day profit cap $1000"; the chart says "profit cap $1000: done for today" once it binds. **Once the Test is passed,
   on the new PRO account: Step2At 2000, Step3At 3500, Day profit cap 0** (the shipped settings), and if the PRO
   account's drawdown trails intraday (Take Profit Trader's Classic PRO, by its rules page): **"The drawdown trails
   intraday" on in every bot** (MnqCleanBand, MgcOvernightCarry, MnqOvernightOrb if used), "Highest ... balance"
   set to the dashboard's drawdown level + $2,000 (section 224: 7 starts lost without it, none with it).

10. **The contract roll (MNQ: Thursday Dec 10 2026, 8 days before the Dec 18 expiry; then every March, June, September
   and December the same way).** The strategy needs 21 or more complete sessions (every 5-minute bar 09:30-16:00) on
   the chart it trades, so on the new contract:
   - **Before the roll day:** Tools > Options > Market data > Merge policy **Merge back adjusted** (the research data is
     back-adjusted the same way), so the MNQ 03-27 chart carries the 12-26 history. With "Do not merge" the 03-27 chart
     holds only 03-27's own pre-roll bars, which can be thin; if a session misses any 5-minute bar it does not count,
     and the dashboard may say NOT READY or NO TRADING (this could not be checked here: no 03-27 pre-roll bars).
     Not **Merge not back adjusted**: it leaves the calendar spread (about 1%) as a price jump on the roll day, which
     the strategy reads as a real gap (a gap trade can fire, at most its 30-point stop) and which tilts the 20-session
     trend for weeks; safe (research/stress/torture.py's +8% / -7% gaps pass), but not the trades the research measured.
   - **After the close on Dec 9 (the strategy is flat by 15:55):** turn the strategy off, change the chart's instrument
     to **MNQ 03-27**, right-click > Reload All Historical Data, add the strategy again with the same settings (start
     balance, Highest end-of-day balance, Place orders), Enabled.
   - **Check:** the top-right corner must say OK, not NOT READY / NO TRADING, before 09:30 on Dec 10.
   - **Gold (MGC 02-27):** the same steps on its own rollover date, which NinjaTrader lists under Tools > Instruments >
     MGC > Rollovers (gold's active months are Feb / Apr / Jun / Aug / Oct / Dec).

11. **Before each week (Sunday evening; first: before Monday Nov 30 2026) and after any restart of NinjaTrader.**
   - NinjaTrader connected; Control Center > Strategies: MnqCleanBand (and MgcOvernightCarry, if used) **Enabled** on
     each funded account, nothing else enabled on those accounts.
   - **Highest end-of-day balance so far**: the prop firm dashboard's figure after Friday's close, entered in both
     strategies (MNQ group "7. Cushion guard", gold group "4. Cushion guard"); disable, change it, enable.
   - MNQ chart top-right: **Setup: OK** and the size you expect (CUSHION GUARD if within $1,500 of the floor).
     NOT READY: raise Days to load to 40+; NO TRADING: Reload All Historical Data.
   - **FOMC days (section 180):** the strategy sits out the Fed's statement days (next: Wed Dec 9 2026; 2027: Jan 27,
     Mar 17, Apr 28, Jun 9, Jul 28, Sep 15, Oct 27, Nov 17, tentative). Each December, add the next year's dates from
     federalreserve.gov (Monetary Policy > Meeting calendars, the last day of each meeting) to "FOMC statement days"
     (MNQ group "6. News"; the same in the Pine inputs). The MNQ chart says ADD NEXT YEAR'S FOMC DATES from 30
     days before the list's last date (section 185).
   - The settings you rely on: Gap at least 0.6; Second stop step 1.5 / 0.5; Gap: no trade over 1.75; Place orders on.
   - Gold chart: "waiting for history" until Monday's 08:30 check is normal; it must then say OK (or NOT READY: raise
     Days to load to 30+).
   - Monday 09:35 / 10:00: the Output window shows the settings line and, if a trade fires, its order and stop.
   - After a day the data feed dropped or the market halted during the session (sections 160-162): after the close,
     right-click the MNQ chart > Reload All Historical Data, so the missing 5-minute bars are refilled. Since 162 one
     missing bar no longer turns a check off ("Sigma needs at least" 10 of 14), and the Output window says "check(s)
     ... off today" if several are missing.

12. **What a normal bad run looks like (sections 121-123).** In the history (fresh 50K accounts, 12 months each,
   2015-19 / 2020-25, MNQ alone and with gold, with and without the cushion guard, which changes these little):
   - a fall of about $2,000-2,900 from the highest balance at some point in a typical year, up to $3,250-4,830 in the
     worst start (the floor stops trailing at $50,000 once the account is $2,000 up, so these do not end it);
   - 6-8 losing trading days in a row in a typical year, up to 8-10 (with gold, whose small losses are frequent: 7-9,
     up to 12);
   - about 20-27 trading days without a new high in a typical year, up to 32-62 (with gold up to 69);
   - a worst day of about -$800 to -$900 (the $600 day stop is checked between trades, so a day can end past it), up to
     about -$1,100; the worst 5 trading days about -$1,900 to -$2,250, up to -$3,180;
   - in a typical year the balance came within about $1,200 of the floor at some point (as close as $500 without the
     guard, $648-672 with it).
   - the size steps take time (with the guard, about 21 trading days a month): +$2,000 (2 contracts, and the floor stops
     trailing at $50,000) after a median 48-93 trading days (2020-25 / 2015-19; 75% of starts within 86-145, the
     slowest 160-231); +$3,500 (3 contracts) after a median 82-150, and in 2015-19 20% of fresh years never got there
     in 12 months (16% with gold; with gold 4% of 2015-19 years also never reached +$2,000).
   - an account starting $800-1,000 above its floor (the user's two in November 2026; section 125), the guard on: the
     guard stays on for a median 21-50 trading days (2020-25 / 2015-19; the slowest 109-192, and 2% of 2020-25 starts
     from $800 above never got the cushion back to $1,500 in 12 months); +$2,000 after a median 85-164 trading days
     (18-22% of 2015-19 starts never got there in 12 months); in the history 1 of 55 starts from $800 above was lost
     (2020-25), none from $1,000 above, and the closest calls came within $36-113 of the floor and recovered.
   - the weakest years at 1 contract (section 147): a very quiet market (2017: the band PF 1.20) or a sharp choppy
     correction (March 2025: the band's worst month on record, -$1,104 a contract); a usual worst month -$300 to -$620
     a contract. Every year 2015-2026 still ended up at 1 contract.
   - a normal week (section 165): about 4 trades on 2 of the 5 days; only about half the weeks end up, and the year's
     profit comes from fewer, bigger weeks; a week without a trade happens (7-8% of weeks, 32% in the 2026 live months).
   None of those lost an account in the history. A run like this is not a fault; a run well past these is a reason to
   stop and check the setup (step 11) and the trades against TradingView.

13. **After a disconnect, a restart, or a disable / enable while a trade is open (section 171).** The strategies replay
   history and wait until flat (they do not take over a position already in the account). Compare Control Center >
   Positions (the account) with the Strategies tab (the strategy). If the account holds a position the strategy does not
   show, check its stop is working in Orders and close the position by hand before the session ends (MNQ by 15:55,
   gold by 14:15); the strategy will not send its time exit for it. If the chart says **STOPPED: the account was flattened outside
   the strategy** (section 217), something closed the position outside the strategy (a Flatten, the prop firm): check
   Positions and Orders, then disable and enable the strategy; it sends nothing until then.

14. **After a session: check live against the backtest (section 175).** Control Center > New > Account Performance (the
   account, today, Generate) > Trades tab > right-click > Export, as a .csv. Then, from the repository folder:
   `python research/live_check.py trades.csv`. Each trade is listed with "CHECK:" under anything the strategy should
   not do (a manual trade, a loss past the stop, an exit after 15:55, a trade past the day stop, a safety-net exit).
   For the trade-by-trade match, also export the bars (Tools > Historical Data > Export: MNQ 12-26, 1 Minute, Last,
   the last 3 months) and add `--bars MNQ_12-26.Last.txt`. If NinjaTrader's time zone is not New York, add
   `--tz` and the zone (e.g. `--tz Europe/London`). Or send me the trades export (it holds the account number: send it
   in the chat, not to the repository).

Defaults: trend 20 sessions; hard stop $200 a contract; take profit 2.5 hard stops; break-even at 0.4 to entry + 2
points, and at 1.5 to entry + 0.5 hard stops (section 61); last entry 14:00 (840); at most 9 trades a day; day stop
$600; range rule 0.65; move cap 1.1; the gap trade every day (gap 0.6x, section 87; 09:30 bar 3% of the range and not over 1.75x
its usual size, stop at most 30 points); news days on (2-3x no trades, 6x a contract
more); no trades on FOMC statement days (section 180); 1 contract, 2 from +$2,000, 3 from +$3,500 over the $50,000 start balance, one more on a break 1.5 sigma past
the band, never more than 3 ("Most contracts"; "Fixed contracts" overrides all of it). Live it sizes from the
account's net liquidation; an account below $50,000 trades 1 contract until it is back above.

Live safety (tests/test_ninjatrader_clean.py): a stop the broker cancels or rejects while the position is open closes it
at market ("No stop"); no entries while the chart's last 14 sessions leave out more than 5 weekdays (a hole in the
history, as NinjaTrader's Oct 19 - Nov 6 2026 gap; holidays and half days leave at most 4; the Output window says to
reload the data); NinjaTrader's exit on session close as a backstop (half days, e.g. Nov 27 2026, close at 13:15
before the 15:55 exit). The no-stop exit waits out the race where a target's OCO cancel of the stop arrives before the
position shows flat (closes at the bar's close, or live 2 s later, only if still open and no stop is back), so a
target never closes twice. The chart shows Setup: OK / NOT READY (too few sessions loaded) / NO TRADING (a hole), the
size, the gap trade, the news status and today's P/L.
