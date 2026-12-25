# Pre-registered before running (2026-12-24): QQQ/NDX options + AMT levels for tops and bottoms
Levels: all AMT levels (prior day POC, VAH/VAL, 3D/7D HVN edges + LVNs, poor high/low, single prints, overnight H/L, prior RTH H/L).
Touches: NY 9:35-15:55, price touches the +/-2.5 zone from outside; re-arms after price closes 10+ pts away (max 3 per level per day).
Filters, all known at the touch (previous bar's close):
 F0 every touch (baseline)
 F1 stretched: price is 50%+ of the day's options expected move away from the 9:30 open, and the touch would fade that move
 F2 same with 75%+
 F3 the AMT level sits within 15 pts of an expected-move band (prior close +/- 0.5 EM or +/- 1 EM)
 F4 positive gamma: NQ above the QQQ gamma flip (x lock ratio) at the touch
 F5 negative gamma: below the flip
 F6 positive-GEX day (top third, cut points from 2024-25 only)
 F7 negative-GEX day (bottom third)
 F8 no NYL zone on the level (came from the confluence test, so NOT a fresh test - shown for reference)
 F9 F1 + F4 (stretched into a level while dealers are long gamma)
 F10 F1 + F8
 Also: expected-move bands themselves as levels (prior close +/- 0.5 EM and +/- 1 EM).
Outcomes: rejection trade R after costs (same rules as before), turn rate (price moves 15 / 30 pts back out before closing 10 pts through,
within 60 min), and "tick rate" (the touch made the day's RTH high or low, within 2.5 pts).
Control: the same levels moved by the 10 fixed offsets of 15-60 pts, same filter applied at the moved level's touches.
Pass = edge vs moved levels > 0 in 2024-25 with 90% day-bootstrap CI above 0, AND edge > 0 in 2026. Nothing else gets called a finding.
