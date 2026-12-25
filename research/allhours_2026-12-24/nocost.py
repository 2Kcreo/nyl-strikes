import numpy as np, pickle, sys, json
sys.argv = ["x"]
import nq_more as NM
FAMS = ["Overnight high/low", "Prior day POC", "London high/low", "VWAP +/-2 sd", "Prior RTH high/low", "Prior week high/low", "VWAP"]
res = {}
for lab, (si, ss, cm) in {"no costs": (0, 0, 0), "1 tick + $5": (0.25, 0.25, 0.25), "2 ticks + $5 (used before)": (0.5, 0.5, 0.25)}.items():
    NM.SI, NM.SS, NM.CM = si, ss, cm
    rows = []; risks = []
    for n in range(11, len(NM.DAYS)):
        C, H, L, LV = NM.levels(n); d = NM.DAYS[n]
        for fam in FAMS:
            for cen, start in LV.get(fam, []):
                for k, off in enumerate(NM.OFFS):
                    for rule in ("reject", "reclaim", "breakgo"):
                        r = NM.sim(C, H, L, cen + off, 2.5, start, rule)
                        if r: rows.append((d, fam, rule, k, r[0], r[1]))
    for fam in FAMS:
        for rule in ("reject", "reclaim", "breakgo"):
            R = np.array([x[4] for x in rows if x[1] == fam and x[2] == rule and x[3] == 0]); Rr = np.array([x[4] for x in rows if x[1] == fam and x[2] == rule and x[3] > 0])
            P = np.array([x[5] for x in rows if x[1] == fam and x[2] == rule and x[3] == 0])
            res.setdefault(f"{fam} | {rule}", {})[lab] = dict(n=len(R), meanR=round(R.mean(), 3), win=round(100 * (R > 0).mean(), 1), usd=round(P.mean() * 20, 1), randomR=round(Rr.mean(), 3))
json.dump(res, open("nocost_results.json", "w"), indent=1)
for k, v in res.items():
    print(f"{k:40} " + " | ".join(f"{lab}: {o['meanR']:+.3f}R (${o['usd']}) rnd {o['randomR']:+.3f}" for lab, o in v.items()))
