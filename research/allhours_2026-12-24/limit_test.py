"""The 'resting limit at the level, tight stop, let it run' style from the screenshots.
Buy limit at a level below price / sell limit at a level above price, waiting from the level's start time (NY 9:35-15:55).
Fill only if price trades 1 tick through the limit. Stop a fixed distance beyond, target a big multiple, time limit.
No slippage on the limit fill, 2 ticks on stops, $5 round trip. One order per level per day. Same levels moved 15-60
pts are the random comparison. Design 2024-25, holdout 2026. Variants fixed in advance (all reported):
  A: 15-pt stop, 5R target (75 pts), 120 min    B: 15-pt stop, 10R (150 pts), until 15:59    C: 10-pt stop, 10R, until 15:59"""
import numpy as np, pickle, sys, json
sys.argv = ["x"]
import nq_more as NM
import assess as A
from flow_test import liq930
NYL = pickle.load(open("days.pkl", "rb"))
VAR = {"A 15pt stop, 5R, 2h": (15, 5, 120), "B 15pt stop, 10R, to 16:00": (15, 10, 999), "C 10pt stop, 10R, to 16:00": (10, 10, 999)}
SS, CM = 0.5, 0.25
def limit_trade(C, H, L, p, start, stop_pts, R, hold):
    s = max(start, 5)
    side = 1 if C[s - 1] > p else -1           # level below price -> buy limit; above -> sell limit
    for i in range(s, 386):
        if (L[i] <= p - 0.25) if side == 1 else (H[i] >= p + 0.25):
            stop = p - side * stop_pts; tgt = p + side * R * stop_pts
            # same bar: if it also hit the stop, count the stop (we can't see the order inside the bar)
            if (L[i] <= stop) if side == 1 else (H[i] >= stop): return (-stop_pts - SS - CM) / stop_pts, -stop_pts - SS - CM, i
            end = min(i + hold, 390) if hold < 999 else 390
            for k in range(i + 1, end):
                if (L[k] <= stop) if side == 1 else (H[k] >= stop): return (-stop_pts - SS - CM) / stop_pts, -stop_pts - SS - CM, i
                if (H[k] > tgt) if side == 1 else (L[k] < tgt): return (R * stop_pts - CM) / stop_pts, R * stop_pts - CM, i
            p_ = (C[end - 1] - p) * side - CM; return p_ / stop_pts, p_, i
    return None
rows = []
for n in range(11, len(NM.DAYS)):
    C, H, L, LV = NM.levels(n); d = NM.DAYS[n]
    lv = {f: [(float(c[max(s, 5)]), s) for c, s in items] for f, items in LV.items() if not f.startswith("VWAP")}
    if d in NYL:
        z = NYL[d]
        lv["NYL Main (options)"] = [(c, 5) for c, h, _ in z["ndx"] + z["q5"]]
        lv["VP 3D + 7D nodes"] = [(c, 5) for c, h in A.vp_zones(z, on=False)]
        lv["Liquidity (live at 9:30)"] = [(c, 5) for c, h in liq930(d)]
        o = C[0]; lv["Round 100s"] = [(float(c), 5) for c in np.arange(np.ceil((o - 300) / 100) * 100, o + 300, 100)]
    for fam, items in lv.items():
        for p0, s in items:
            for k, off in enumerate(NM.OFFS):
                for vn, (sp, R, hold) in VAR.items():
                    r = limit_trade(C, H, L, p0 + off, s, sp, R, hold)
                    if r: rows.append((d, fam, vn, k, r[0], r[1], r[2]))
pickle.dump(rows, open("limit_rows.pkl", "wb")); print("orders filled", len(rows))
