"""Which levels catch tops and bottoms? For every level type: (1) of the swing highs/lows (15 and 30 pt swings),
how many happen inside a +/-2.5 zone around the level, per time price visits the zone, vs the same levels moved
15-60 pts; (2) how often the day's RTH high or low lands within 2.5 pts of a level, vs random. NY 9:35-15:55."""
import numpy as np, pickle, sys, json
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
from vp_test import zigzag
import nq_more as NM
NYL = pickle.load(open("days.pkl", "rb"))
SH = A.SHIFTS[:10]; OFFS = np.concatenate([[0.0], SH])
acc = {}
def add(fam, d, k, caught15, caught30, entries, hl):
    a = acc.setdefault(fam, {}); a.setdefault(d, np.zeros((11, 4)))[k] += [caught15, caught30, entries, hl]
for n in range(11, len(NM.DAYS)):
    C, H, L, LV = NM.levels(n); d = NM.DAYS[n]
    if d in NYL:
        z = NYL[d]
        LV["NYL Main (options)"] = [(np.full(390, c), 5) for c, h, _ in z["ndx"] + z["q5"]]
        LV["VP 3D + 7D nodes"] = [(np.full(390, c), 5) for c, h in A.vp_zones(z, on=False)]
    tt = {15: [(i, p) for i, p in zigzag(C, 15) if i >= 5], 30: [(i, p) for i, p in zigzag(C, 30) if i >= 5]}
    hi_i, lo_i = int(np.argmax(H)), int(np.argmin(L))
    for fam, items in LV.items():
        if not items: continue
        for k, off in enumerate(OFFS):
            c15 = c30 = ent = hl = 0
            for cen, start in items:
                c = cen + off; s = max(start, 5)
                inz = np.abs(C - c) <= 2.5; inz[:s] = False
                ent += int((inz[1:] & ~inz[:-1]).sum())
                c15 += sum(1 for i, p in tt[15] if i >= s and abs(p - c[i]) <= 2.5)
                c30 += sum(1 for i, p in tt[30] if i >= s and abs(p - c[i]) <= 2.5)
                hl += int((hi_i >= s and abs(H[hi_i] - c[hi_i]) <= 2.5) or (lo_i >= s and abs(L[lo_i] - c[lo_i]) <= 2.5))
            add(fam, d, k, c15, c30, ent, min(hl, 1))
b = np.random.default_rng(1); out = {}
for fam, D in acc.items():
    M = np.array(list(D.values()))       # days x 11 x 4
    days = list(D.keys()); hold = np.array([x >= "2026-01-01" for x in days])
    def lift(X, col):
        s = X.sum(0); p = s[0, col] / max(s[0, 2], 1); ps = np.mean(s[1:, col] / np.maximum(s[1:, 2], 1)); return p / ps - 1 if ps else np.nan
    def hlr(X): return X[:, 0, 3].mean(), X[:, 1:, 3].mean()
    o = {"days": len(days)}
    for col, nm in ((0, "swings15"), (1, "swings30")):
        bs = [lift(M[b.integers(0, len(M), len(M))], col) for _ in range(300)]
        o[nm] = dict(lift=round(100 * lift(M, col), 1), ci=[round(100 * np.nanpercentile(bs, 5), 1), round(100 * np.nanpercentile(bs, 95), 1)],
                     design=round(100 * lift(M[~hold], col), 1), holdout=round(100 * lift(M[hold], col), 1))
    r, rr = hlr(M); o["day_high_low_hit"] = dict(real=round(100 * r, 1), random=round(100 * rr, 1), diff=round(100 * (r - rr), 1),
                                                 design=round(100 * np.subtract(*hlr(M[~hold])), 1), holdout=round(100 * np.subtract(*hlr(M[hold])), 1))
    out[fam] = o
json.dump(out, open("toptick_all.json", "w"), indent=1, default=float)
print(f"{'levels':44} {'swings 15pt vs random':>24} {'2024-25/2026':>14} {'swings 30pt':>12} {'2024-25/2026':>14} | day high/low hit: real vs random (2024-25 / 2026)")
for fam, o in sorted(out.items(), key=lambda kv: -kv[1]["swings15"]["lift"]):
    s1, s3, h = o["swings15"], o["swings30"], o["day_high_low_hit"]
    print(f"{fam:44} {s1['lift']:+6.1f}% {str(s1['ci']):>16} {s1['design']:+6.1f}/{s1['holdout']:+6.1f} {s3['lift']:+7.1f}% {s3['design']:+6.1f}/{s3['holdout']:+6.1f} | {h['real']}% vs {h['random']}% ({h['diff']:+}) ({h['design']:+} / {h['holdout']:+})")
