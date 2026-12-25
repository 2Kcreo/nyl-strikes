# Pre-registered rules (written Dec 24 2026, before running)
Data: Creo's NQ tape, RTH 1-minute bars, 346 days with options levels (Nov 18 2024 - Jul 31 2026).
Design period: before 2026-01-01 (227 days). Holdout: 2026-01-01 onward (119 days), looked at once.
Levels known by 9:31: (a) NYL Main zones (NDX-led + QQQ layer 5); (b) top-3 strikes by positive net dealer gamma,
all expiries <= 35 days ("+GEX"); (c) top-3 by negative net gamma ("-GEX"); (d)/(e) the same for today's expiry (0DTE).
QQQ strikes -> NQ with NQ(9:31)/QQQ(9:31). Single strikes drawn as +/-2.5 pt zones; NYL zones as built.
Random comparison: the same levels moved by 10 fixed offsets of 15-60 pts.
Costs for trades: 2 ticks entry, 2 ticks on stops, $5 round trip.

Test 1 - magnet. Every 30 min from 10:00 to 15:00, take the nearest level 10-60 pts away. Outcomes within 60 min:
  reach rate (price touches the level) and average move toward it (pts). Pin: at 15:00, nearest level within 40 pts;
  share of days the 16:00 close ends closer to it than the 15:00 price, and average distance reduction.
  Expected if magnets work: +GEX strikes reach more often than random; -GEX strikes not.
Test 2 - break-and-go. First 1-min close through a level's far edge (previous close on the other side), 9:35-15:00.
  Continuation rate: price goes 15 pts past the break close before closing back past the level centre, within 30 min.
  Trade: enter at the close in the break direction, stop 1 pt beyond the far side of the zone, 2R target, 30-min limit.
  Expected if short-gamma strikes accelerate: -GEX strikes continue more than random; +GEX strikes less.
Success bar for the holdout: edge over random with its 90% range above zero and the same sign as the design period.
