# Fresh exam for the level types that passed on 2024-11..2026-07 (written before any result was seen)
Data: Nasdaq-100 CFD (Dukascopy USATECHIDXUSD), 1-minute bid bars, as far back as it goes. Levels are built from the same series, so the CFD/NQ price gap doesn't matter.
UNSEEN = before 2024-11-01 and after 2026-07-31. SEEN = 2024-11..2026-07 (only to check that the CFD reproduces the NQ result).
Every distance (2-pt rows, 2.5-pt zones, 15/10-pt reaction, 15-60 pt slides) is scaled by s = average RTH range of the last 10 days / 330, so old quiet years are treated the same.
Globex day 18:00 -> 16:00 ET. Sessions Asia 18-02, London 02-08, pre 08-09:30, AM 09:30-12, PM 12-16. First touch per level per session.
"Reaction" = after touching the zone, price moves 15s back out the way it came before a close 10s through it (60 min).
Control = the same levels slid by 20 fixed offsets of 15s..60s. 90% ranges come from resampling whole weeks.
Main questions (7): reaction at 10-day POC / 10-day LVNs / 10-day HVN edges; VWAP +/-2 sd catching the day's RTH high or low and 30-pt turns;
overnight high/low catching 15-pt turns; prior day RTH high/low reclaim (R, no costs); prior week high/low rejection (R, no costs).
PASS = edge > 0 in UNSEEN with the 90% range above zero. Then only passes go in the indicator. Anything else reported is extra, not a pass.

## Amendment, still before any real result was seen
On pure random-walk prices (4 made-up years) the "catches turns" and "day high/low" measures showed a false edge for the 9:30 VWAP +/-2 sd bands
(+27% on 30-pt turns, 4 of 4 years), because a moving band sits where a random walk tends to turn while a slid copy does not. So those two measures are void for
VWAP, here and in the earlier 2024-26 result (+24.5%). VWAP +/-2 sd is judged only on the reaction measure, which was fair on random prices.
The other families came out near zero on random prices.

## Change of data, still before any real result was seen
The CFD site throttles (about 10 hours for 10 years), so the exam moves to data that is just as unseen and quick to get:
1. OTHER MARKETS, 1-minute bars, last ~30 days (Yahoo): index/metal/bitcoin futures (Globex day) and ~45 big stocks / ETFs (regular hours, profile from regular hours).
   Same reaction test, same scaling. A market is skipped when a 2-pt-equivalent row is under 1.5 ticks. NQ itself (Nov 27 on, after the selection period) is shown apart.
   Questions: reaction at 10-day POC, 10-day LVNs, 10-day HVN edges; prior day high/low reclaim; prior week high/low rejection; overnight high/low 15-pt turns (futures only).
2. 25+ YEARS OF DAILY BARS (QQQ, SPY, IWM, DIA and big stocks): does the day's high or low land within 2% of the average daily range of the prior day / prior week / prior month high or low,
   more often than the same levels slid by 4.5%-18% of that range?
PASS = edge above zero with the 90% range above zero (resampling market-weeks / weeks). Everything is run on random-walk prices first; a measure that shows an edge there is void.

## Result of exam 1 (54 stocks/ETFs, Dec 17-29) and rules for the repeat, written before running it
Passed: 10-day LVN reaction (+6.1 pts, n 146) and prior day high/low reclaim (+0.33R, n 144). Failed: 10-day POC, 10-day HVN edges, prior week rejection. Overnight: not testable (futures came back empty).
Weak spot: 8 dates, and stocks move together, so the stated ranges are too narrow.
REPEAT: only those two questions. ~100 stocks/ETFs, 2-minute bars, as far back as Yahoo goes (~60 days). Resampling whole DATES (all stocks of a date together).
Dates before Dec 17 are fresh; Dec 17-29 is shown apart. PASS = edge > 0 on the fresh dates with the 90% range above zero.
Bars are 2 minutes, so time windows are halved in bars (reclaim within 5 bars, 15-bar hold, 30-bar reaction). Ambiguous bars count against the level (stop first), for real and moved alike.

## Result of the repeat (126 stocks/ETFs, Dec 2-29, 18 dates, whole dates resampled)
10-day LVN bounce: 72.4% vs 70.8% moved, +1.6 pts [-0.3, +3.4]; fresh dates only +1.4 [-0.8, +3.4]. Beat all 20 slid copies. NOT a pass: the range touches zero.
Prior day high/low reclaim: +0.044R vs -0.006R, +0.05R [-0.04, +0.14]; fresh dates +0.04 [-0.09, +0.18]. NOT a pass.
Daily bars since 1998: highs/lows did cluster at the prior day high/low in stocks before 2019 (+0.4 to +0.8 pts), nothing since 2019 and nothing in QQQ/SPY/DIA/IWM.
NylTestedLevels draws only these two and re-runs the same exam on the user's own 1-minute history.
