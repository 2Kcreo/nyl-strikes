"""Control for confluence in general: does an AMT level do better when ANOTHER AMT level type (a different family)
sits within 5 pts? Same trades as amt_nyl. If AMT+AMT confluence helps but AMT+NYL does not, NYL is the weak piece."""
import numpy as np, pickle, json, time
from amt_nyl import amt_levels, NM, NYL
t0 = time.time(); rows = []
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]
    if d not in NYL: continue
    C, H, L, AM = amt_levels(n)
    allv = [(f, p) for f, lv in AM.items() for p in lv]
    for fam, lv in AM.items():
        for p in lv:
            k = len({f for f, q in allv if f != fam and abs(q - p) <= 5})
            for rule in ("reject", "reclaim", "breakgo"):
                r = NM.sim(C, H, L, np.full(390, p), 2.5, 5, rule)
                if r: rows.append((d, fam, rule, k, r[0]))
print("trades", len(rows), "secs", round(time.time() - t0))
HOLD = "2026-01-01"; b = np.random.default_rng(7); out = {}
def m(R): x = np.array([r[4] for r in R]); return (round(x.mean(), 3), len(x), round(100 * (x > 0).mean(), 1)) if len(x) else (None, 0, None)
for rule in ("reject", "reclaim", "breakgo"):
    R = [r for r in rows if r[2] == rule]
    for lab, f in (("alone (0 other types)", lambda k: k == 0), ("1 other type", lambda k: k == 1), ("2+ other types", lambda k: k >= 2)):
        S = [r for r in R if f(r[3])]
        out[f"{rule} | {lab}"] = dict(all=m(S), design=m([r for r in S if r[0] < HOLD]), holdout=m([r for r in S if r[0] >= HOLD]))
        print(f"{rule:8} {lab:22} all {m(S)}  design {m([r for r in S if r[0] < HOLD])}  holdout {m([r for r in S if r[0] >= HOLD])}")
    # bootstrap: confluence (k>=1) minus alone
    days = sorted({r[0] for r in R}); byd = {}
    for r in R: byd.setdefault(r[0], []).append(r)
    bs = []
    for _ in range(400):
        S = [x for d in b.choice(len(days), len(days)) for x in byd[days[d]]]
        a = [x[4] for x in S if x[3] >= 1]; z = [x[4] for x in S if x[3] == 0]
        bs.append(np.mean(a) - np.mean(z))
    a = [x[4] for x in R if x[3] >= 1]; z = [x[4] for x in R if x[3] == 0]
    out[f"{rule} | confluence minus alone"] = dict(diff=round(np.mean(a) - np.mean(z), 3), ci=[round(float(np.percentile(bs, 5)), 3), round(float(np.percentile(bs, 95)), 3)])
    print(f"{rule:8} confluence minus alone {out[f'{rule} | confluence minus alone']}")
json.dump(out, open("amt_conf_results.json", "w"), indent=1, default=float)
