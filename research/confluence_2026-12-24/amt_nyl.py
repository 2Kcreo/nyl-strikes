"""Does a NYL zone make AMT levels better when they line up? NY 9:35-15:55, real AMT levels (+/-2.5 zones),
three trade rules. Each AMT touch-trade is tagged 'NYL zone overlaps' or 'not', using the real NYL Main zones and,
as the control, the same NYL zones moved by 10 fixed offsets of 20-50 pts. Design 2024-25, holdout 2026.
AMT levels: prior day VAH / VAL / POC, 3-day and 7-day HVN edges and LVNs, prior day poor high / low (3+ one-minute
bars within 0.5 pt of the extreme = no excess), prior day single prints (edges of 30-min TPO single-print runs of 8+
pts away from the extremes), overnight high / low, prior RTH high / low."""
import numpy as np, pickle, sys, json, random
sys.argv = ["x"]
import nq_more as NM
import vp_test as V
NYL = pickle.load(open("days.pkl", "rb"))
rnd = random.Random(42); NOFF = [rnd.choice([-1, 1]) * rnd.uniform(20, 50) for _ in range(10)]
def amt_levels(n):
    C, H, L, LV = NM.levels(n); d = NM.DAYS[n]; y = V.D[NM.DAYS[n - 1]]
    out = {}
    g = lambda nm: [float(c[0]) for c, s in LV.get(nm, [])]
    out["Prior day POC"] = g("Prior day POC"); out["Prior day VAH/VAL"] = g("Prior day VAH/VAL")
    out["Overnight high/low"] = g("Overnight high/low"); out["Prior RTH high/low"] = g("Prior RTH high/low")
    pr3 = [V.D[NM.DAYS[j]]["vol"] for j in range(n - 3, n)]; pr7 = [V.D[NM.DAYS[j]]["vol"] for j in range(n - 7, n)]
    n3 = V.analyze(V.merge(pr3), False, True); n7 = V.analyze(V.merge(pr7), False, True)
    out["3D/7D HVN edges"] = [p for t, p in n3 + n7 if t == "hvn"]; out["3D/7D LVNs"] = [p for t, p in n3 + n7 if t == "lvn"]
    yh, yl = np.asarray(y["hi1"]), np.asarray(y["lo1"])
    poor = []
    if (yh >= yh.max() - 0.5).sum() >= 3: poor.append(float(yh.max()))
    if (yl <= yl.min() + 0.5).sum() >= 3: poor.append(float(yl.min()))
    out["Poor high/low"] = poor
    # single prints: 2-pt bins touched by exactly one 30-min period, runs of 4+ bins not touching the day's extremes
    lo0 = np.floor(yl.min() / 2) * 2; nb = int((yh.max() - lo0) / 2) + 2; cnt = np.zeros(nb, int)
    for p in range(13):
        s = slice(p * 30, min(p * 30 + 30, 390))
        if s.start >= 390: break
        a, b = int((yl[s].min() - lo0) // 2), int((yh[s].max() - lo0) // 2); seen = np.zeros(nb, bool); seen[a:b + 1] = True; cnt += seen
    sp = []; i = 1
    while i < nb - 2:
        if cnt[i] == 1:
            j = i
            while j + 1 < nb - 1 and cnt[j + 1] == 1: j += 1
            if j - i + 1 >= 4 and i > 1 and j < nb - 3: sp += [lo0 + i * 2, lo0 + (j + 1) * 2]
            i = j + 1
        else: i += 1
    out["Single prints"] = [float(v) for v in sp]
    return C, H, L, out
if __name__ == "__main__":
    rows = []
    for n in range(11, len(NM.DAYS)):
        d = NM.DAYS[n]
        if d not in NYL: continue
        C, H, L, AM = amt_levels(n); z = NYL[d]; nyl = [(c, h) for c, h, _ in z["ndx"] + z["q5"]]
        for fam, lv in AM.items():
            for p in lv:
                near_real = any(abs(p - c) <= h + 2.5 for c, h in nyl)
                near_shift = [any(abs(p - (c + o)) <= h + 2.5 for c, h in nyl) for o in NOFF]
                for rule in ("reject", "reclaim", "breakgo"):
                    r = NM.sim(C, H, L, np.full(390, p), 2.5, 5, rule)
                    if r: rows.append((d, fam, rule, near_real, near_shift, r[0], r[1]))
    pickle.dump(rows, open("amt_nyl_rows.pkl", "wb")); print("trades", len(rows))
    HOLD = "2026-01-01"; b = np.random.default_rng(6); out = {}
    def grp(R):
        if not R: return None
        x = np.array([r[5] for r in R]); return dict(n=len(x), meanR=round(x.mean(), 3), win=round(100 * (x > 0).mean(), 1))
    def cmp(R):
        w = [r for r in R if r[3]]; wo = [r for r in R if not r[3]]
        sw = [r for r in R for k in range(10) if r[4][k]]; swo = [r for r in R for k in range(10) if not r[4][k]]
        gw, gwo, gsw, gswo = grp(w), grp(wo), grp(sw), grp(swo)
        if not (gw and gwo and gsw and gswo): return None
        real_gap = gw["meanR"] - gwo["meanR"]; shift_gap = gsw["meanR"] - gswo["meanR"]
        return dict(with_nyl=gw, without_nyl=gwo, with_moved_nyl=dict(gsw, n=round(gsw["n"] / 10)), without_moved_nyl=dict(gswo, n=round(gswo["n"] / 10)),
                    gap_real=round(real_gap, 3), gap_moved=round(shift_gap, 3), nyl_adds=round(real_gap - shift_gap, 3))
    fams = sorted({r[1] for r in rows}) + ["ALL AMT levels"]
    print(f"{'AMT levels | rule':34} {'with NYL':>20} {'without':>20} | {'gap real':>8} {'gap moved':>9} {'NYL adds':>8} | design / holdout NYL adds")
    for fam in fams:
        for rule in ("reject", "reclaim", "breakgo"):
            R = [r for r in rows if (fam == "ALL AMT levels" or r[1] == fam) and r[2] == rule]
            o = cmp(R); od = cmp([r for r in R if r[0] < HOLD]); oh = cmp([r for r in R if r[0] >= HOLD])
            if not o: continue
            # bootstrap the 'NYL adds' number by day
            days = sorted({r[0] for r in R}); byd = {}
            for r in R: byd.setdefault(r[0], []).append(r)
            bs = []
            for _ in range(300):
                samp = [x for d in b.choice(len(days), len(days)) for x in byd[days[d]]]
                c = cmp(samp); bs.append(c["nyl_adds"] if c else np.nan)
            o["ci"] = [round(float(np.nanpercentile(bs, 5)), 3), round(float(np.nanpercentile(bs, 95)), 3)]
            o["design_adds"] = od["nyl_adds"] if od else None; o["holdout_adds"] = oh["nyl_adds"] if oh else None
            out[f"{fam} | {rule}"] = o
            w, wo = o["with_nyl"], o["without_nyl"]
            print(f"{fam[:22]+' | '+rule:34} {w['meanR']:+.3f}R n{w['n']:5} {w['win']:4}% {wo['meanR']:+.3f}R n{wo['n']:5} {wo['win']:4}% | {o['gap_real']:+8.3f} {o['gap_moved']:+9.3f} {o['nyl_adds']:+8.3f} {o['ci']} | {o['design_adds']} / {o['holdout_adds']}")
    json.dump(out, open("amt_nyl_results.json", "w"), indent=1, default=float)
    