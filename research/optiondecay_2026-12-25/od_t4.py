import numpy as np, pandas as pd, sys, json
from pathlib import Path
sys.argv = ["x"]
import nq_more as NM
V = NM.V; FS = Path("/home/claude/nyl-strikes/research/flowseries/QQQ"); HOLD = "2026-01-01"
W = []; E = []
for d in NM.DAYS:
    f = FS / f"{d}.csv.gz"
    if not f.exists() or d not in V.D: continue
    fl = pd.read_csv(f)["dlt"].to_numpy(float)[:390]; C = np.asarray(V.D[d]["close"], float); H = np.asarray(V.D[d]["hi1"], float); L = np.asarray(V.D[d]["lo1"], float)
    if len(fl) < 390: continue
    cs = np.concatenate([[0], np.cumsum(fl)])
    for t in range(30, 360, 30): W.append((d, cs[t] - cs[t - 30], C[t] - C[t - 30]))
    last = -99
    for t in range(60, 330):
        hn = H[t] > H[:t].max(); ln = L[t] < L[:t].min()
        if not (hn or ln) or t - last < 30: continue
        last = t; s = 1 if hn else -1
        E.append((d, s, cs[t] - cs[t - 30], C[t] - C[t - 30], s * (C[min(t + 30, 389)] - C[t]), s * (C[min(t + 60, 389)] - C[t])))
Wd = np.array([(a, b) for d, a, b in W if d < HOLD]); Wa = np.array([(a, b) for d, a, b in W])
print("share of 30-min windows with negative flow:", round(100 * (Wa[:, 0] < 0).mean(), 1), "% | corr(flow, same-window NQ move):", round(float(np.corrcoef(Wa[:, 0], Wa[:, 1])[0, 1]), 3))
beta, alpha = np.polyfit(Wd[:, 1], Wd[:, 0], 1)          # usual flow for a given 30-min price move (2024-25 only)
out = {}
for per, sel in (("all", lambda d: True), ("2024-25", lambda d: d < HOLD), ("2026", lambda d: d >= HOLD)):
    R = [e for e in E if sel(e[0])]; o = {}
    for nm, test in (("flow weaker than usual for the move (divergence)", lambda e: (e[2] - (alpha + beta * e[3])) * e[1] < 0), ("flow stronger than usual (agreement)", lambda e: (e[2] - (alpha + beta * e[3])) * e[1] >= 0)):
        a = np.array([(e[4], e[5]) for e in R if test(e)])
        o[nm] = dict(n=len(a), next30=round(float(a[:, 0].mean()), 1), next60=round(float(a[:, 1].mean()), 1), reversed_60=round(100 * float((a[:, 1] < 0).mean()), 1))
    out[per] = o; print(per, o)
json.dump(out, open("od_t4_results.json", "w"), indent=1, default=float)
