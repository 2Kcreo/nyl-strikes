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
