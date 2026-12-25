"""Test 3 (pre-registered with the others): does overall dealer gamma at 9:31 predict a range day vs a trend day?
Net GEX = sum of signed dealer gamma for all expiries <= 35 days, strikes within 3% of spot (from that morning's OI).
Outcomes: RTH range / median range of the prior 10 days, and trendiness = |close - open| / range.
Expected: positive net GEX -> smaller, choppier days; negative -> bigger, trending days. Design < 2026, holdout 2026."""
import json, numpy as np, pickle
import assess as A
from pathlib import Path
OG = Path("/home/claude/nyl-strikes/research/optgreeks"); HOLD = "2026-01-01"
rows = []; ks = A.KEYS
for i, k in enumerate(ks):
    f = OG / f"{k}.json"
    if not f.exists() or i < 10: continue
    og = json.loads(f.read_text()); d = A.DAYS[k]
    g = sum(x[1] for x in og["adte"] if abs(x[0] / og["S"] - 1) <= 0.03)
    g0 = sum(x[1] for x in og["0dte"] if abs(x[0] / og["S"] - 1) <= 0.03)
    rng = max(d["hi"]) - min(d["lo"]); med = np.median([max(A.DAYS[ks[j]]["hi"]) - min(A.DAYS[ks[j]]["lo"]) for j in range(i - 10, i)])
    trend = abs(d["close"][-1] - d["open"]) / rng
    rows.append((k, g, g0, rng / med, trend))
R = np.array([(r[1], r[2], r[3], r[4]) for r in rows]); dd = np.array([r[0] for r in rows]); des = dd < HOLD
out = {}
for nm, col in (("net GEX all expiries", 0), ("net GEX 0DTE", 1)):
    out[nm] = {}
    for per, m in (("design", des), ("holdout", ~des)):
        x = R[m, col]; q = np.quantile(R[des, col], [1 / 3, 2 / 3])          # tercile cut points from the design period only
        grp = {"lowest third (most negative)": x <= q[0], "middle": (x > q[0]) & (x <= q[1]), "highest third (most positive)": x > q[1]}
        rc = float(np.corrcoef(x, R[m, 2])[0, 1]); tc = float(np.corrcoef(x, R[m, 3])[0, 1])
        o = dict(days=int(m.sum()), corr_with_range=round(rc, 3), corr_with_trend=round(tc, 3),
                 range_vs_normal={g: round(float(R[m, 2][s].mean()), 3) for g, s in grp.items()},
                 trendiness={g: round(float(R[m, 3][s].mean()), 3) for g, s in grp.items()})
        out[nm][per] = o; print(nm, per, o)
json.dump(out, open("daytype_results.json", "w"), indent=1)
