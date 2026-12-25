"""Ideas from the OptionDecay volumes, tested on NQ. Design < 2026-01-01, holdout 2026.
T1 pinning / charm: from 14:00 to 16:00 does NQ move toward the biggest same-day QQQ strike (open interest, within 1%)?
   Control: the same strike moved by the 10 fixed 15-60 pt offsets.
T2 initial balance vs expected move: does IB range / expected move at 10:30 say how big the rest of the day is,
   beyond what IB / the 10-day median IB already says?
T3 trade type by gamma regime: AMT levels, rejection vs break-and-go, split by NQ opening above / below the gamma flip and
   by net-GEX third (cut points from 2024-25). Edge = real minus moved levels.
T4 net drift: (a) full F1 with 2026; (b) divergence at new session highs / lows: NQ makes a new RTH high (low) after 10:30
   while the last 30 min of signed option delta flow is negative (positive) -> next 30 / 60 min, vs when flow agrees."""
import numpy as np, pickle, json, sys, pandas as pd
from pathlib import Path
sys.argv = ["x"]
import nq_more as NM, assess as A
from amt_nyl import amt_levels
V = NM.V; NYL = pickle.load(open("days.pkl", "rb")); HOLD = "2026-01-01"
OG = Path("/home/claude/nyl-strikes/research/optgreeks"); FS = Path("/home/claude/nyl-strikes/research/flowseries/QQQ")
OFFS = [0.0] + list(A.SHIFTS[:10]); b = np.random.default_rng(9); out = {}
def per(name, rows, f):
    """rows: list of (day, ...); f(rows)->dict. prints all / design / holdout"""
    o = {p: f([r for r in rows if sel(r[0])]) for p, sel in (("all", lambda d: True), ("2024-25", lambda d: d < HOLD), ("2026", lambda d: d >= HOLD))}
    out[name] = o; print(name); [print("   ", p, v) for p, v in o.items()]
# ---------- T1 ----------
rows = []
for d, z in NYL.items():
    f = OG / f"{d}.json"
    if not f.exists() or d not in V.D: continue
    og = json.loads(f.read_text())
    if not og.get("first_exp_is_today"): continue
    C = np.asarray(V.D[d]["close"], float); p14, p16 = C[270], C[-1]; r = z["r"]
    ks = [(k * r, oc + op, abs(g)) for k, g, v, c, oc, op in og["0dte"] if abs(k * r / p14 - 1) <= 0.01]
    if not ks: continue
    for nm, key in (("biggest OI strike", 1), ("biggest gamma strike", 2)):
        K = max(ks, key=lambda x: x[key])[0]
        for k, off in enumerate(OFFS):
            t = K + off; d0, d1 = abs(p14 - t), abs(p16 - t)
            if d0 < 10: continue                       # already sitting on it
            rows.append((d, nm, k, int(d1 < d0), (d0 - d1) / max(d0, 1), int(d1 <= 10), d0))
def f1(R):
    res = {}
    for nm in ("biggest OI strike", "biggest gamma strike"):
        a = [r for r in R if r[1] == nm and r[2] == 0]; c = [r for r in R if r[1] == nm and r[2] > 0]
        if not a: continue
        res[nm] = dict(days=len(a), moved_toward=round(100 * np.mean([r[3] for r in a]), 1), control=round(100 * np.mean([r[3] for r in c]), 1),
                       closed_within_10=round(100 * np.mean([r[5] for r in a]), 1), control_within_10=round(100 * np.mean([r[5] for r in c]), 1),
                       avg_start_dist=round(float(np.mean([r[6] for r in a])), 1))
    return res
per("T1 pinning 14:00-16:00", rows, f1)
# ---------- T2 ----------
rows = []; ds = [d for d in NM.DAYS if d in NYL and NYL[d]["em_pts"]]
for i, d in enumerate(ds):
    if i < 10: continue
    x = V.D[d]; H, L = np.asarray(x["hi1"], float), np.asarray(x["lo1"], float); em = NYL[d]["em_pts"]
    ib = H[:60].max() - L[:60].min(); rng = H.max() - L.min()
    med = np.median([np.asarray(V.D[q]["hi1"], float)[:60].max() - np.asarray(V.D[q]["lo1"], float)[:60].min() for q in ds[i - 10:i]])
    rows.append((d, ib / em, ib / med, rng / em, (rng - ib) / ib, rng))
def f2(R):
    X = np.array([r[1:] for r in R], float)
    if len(X) < 20: return None
    q = np.quantile(X[:, 0], [1 / 3, 2 / 3]); g = [X[:, 0] <= q[0], (X[:, 0] > q[0]) & (X[:, 0] <= q[1]), X[:, 0] > q[1]]
    return dict(days=len(X), median_IB_over_EM=round(float(np.median(X[:, 0])), 2),
                corr_IBoverEM_with_day_range_pts=round(float(np.corrcoef(X[:, 0], X[:, 4])[0, 1]), 2),
                corr_IBoverMedianIB_with_day_range_pts=round(float(np.corrcoef(X[:, 1], X[:, 4])[0, 1]), 2),
                corr_IBoverEM_with_extension_beyond_IB=round(float(np.corrcoef(X[:, 0], X[:, 3])[0, 1]), 2),
                day_range_over_EM_by_third={n: round(float(np.median(X[m, 2])), 2) for n, m in zip(("small IB", "mid IB", "big IB"), g)},
                extension_beyond_IB_as_pct_of_IB={n: round(100 * float(np.median(X[m, 3]))) for n, m in zip(("small IB", "mid IB", "big IB"), g)},
                share_days_range_over_1EM={n: round(100 * float((X[m, 2] > 1).mean())) for n, m in zip(("small IB", "mid IB", "big IB"), g)})
per("T2 IB vs expected move", rows, f2)
# ---------- T3 ----------
gx = {}
for d, z in NYL.items():
    f = OG / f"{d}.json"
    if not f.exists(): continue
    og = json.loads(f.read_text()); S = og["S"]
    g = sum(x[1] for x in og["adte"] if abs(x[0] / S - 1) <= 0.03); fl = [x for x in (og.get("flip") or []) if x]
    gx[d] = (g, (min(fl, key=lambda x: abs(x - S)) * z["r"]) if fl else None)
gq = np.quantile([v[0] for d, v in gx.items() if d < HOLD], [1 / 3, 2 / 3])
rows = []
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]
    if d not in gx: continue
    C, H, L, AM = amt_levels(n); g, flip = gx[d]
    reg = None if flip is None else ("above flip" if C[0] > flip else "below flip")
    gt = "negative GEX third" if g <= gq[0] else "positive GEX third" if g > gq[1] else "middle"
    for fam, lv in AM.items():
        for p in lv:
            for k, off in enumerate(OFFS):
                for rule in ("reject", "breakgo"):
                    r = NM.sim(C, H, L, np.full(390, p + off), 2.5, 5, rule)
                    if r: rows.append((d, rule, k, reg, gt, r[0]))
def f3(R):
    res = {}
    for lab, idx, vals in (("flip", 3, ("above flip", "below flip")), ("gex", 4, ("positive GEX third", "negative GEX third"))):
        for v in vals:
            for rule in ("reject", "breakgo"):
                a = [r[5] for r in R if r[idx] == v and r[1] == rule and r[2] == 0]; c = [r[5] for r in R if r[idx] == v and r[1] == rule and r[2] > 0]
                if len(a) > 20: res[f"{v} | {rule}"] = dict(n=len(a), real=round(float(np.mean(a)), 3), moved=round(float(np.mean(c)), 3), edge=round(float(np.mean(a) - np.mean(c)), 3))
    return res
per("T3 trade type by gamma regime (AMT levels)", rows, f3)
# ---------- T4 ----------
rows1 = []; rows2 = []
for d in NM.DAYS:
    f = FS / f"{d}.csv.gz"
    if not f.exists() or d not in V.D: continue
    fl = pd.read_csv(f)["dlt"].to_numpy(float)[:390]; C = np.asarray(V.D[d]["close"], float); H = np.asarray(V.D[d]["hi1"], float); L = np.asarray(V.D[d]["lo1"], float)
    if len(fl) < 390: continue
    cs = np.concatenate([[0], np.cumsum(fl)])
    for t in range(15, 360, 15): rows1.append((d, cs[t] - cs[t - 15], C[min(t + 15, 389)] - C[t], C[min(t + 30, 389)] - C[t]))
    last = -99
    for t in range(60, 330):
        hi_new = H[t] > H[:t].max(); lo_new = L[t] < L[:t].min()
        if not (hi_new or lo_new) or t - last < 30: continue
        last = t; s = 1 if hi_new else -1; f30 = cs[t] - cs[t - 30]
        rows2.append((d, "diverge" if f30 * s < 0 else "agree", s * (C[min(t + 30, 389)] - C[t]), s * (C[min(t + 60, 389)] - C[t])))
def f4a(R):
    X = np.array([r[1:] for r in R], float)
    if len(X) < 50: return None
    thr = np.quantile(np.abs(X[:, 0]), 0.7); sb = X[X[:, 0] > thr]; ss = X[X[:, 0] < -thr]; st = X[np.abs(X[:, 0]) > thr]
    return dict(n=len(X), corr15=round(float(np.corrcoef(X[:, 0], X[:, 1])[0, 1]), 3), corr30=round(float(np.corrcoef(X[:, 0], X[:, 2])[0, 1]), 3),
                strong_buy_next30=round(float(sb[:, 2].mean()), 1), strong_sell_next30=round(float(ss[:, 2].mean()), 1),
                direction_right_30=round(100 * float((np.sign(st[:, 0]) == np.sign(st[:, 2])).mean()), 1), all_windows_next30=round(float(X[:, 2].mean()), 1))
def f4b(R):
    res = {}
    for g in ("agree", "diverge"):
        a = np.array([r[2:] for r in R if r[1] == g], float)
        if len(a) > 20: res[g] = dict(n=len(a), continue_next30_pts=round(float(a[:, 0].mean()), 1), continue_next60_pts=round(float(a[:, 1].mean()), 1), reversed_60=round(100 * float((a[:, 1] < 0).mean()), 1))
    return res
per("T4a QQQ flow -> next NQ move", rows1, f4a)
per("T4b new high / low: flow agrees vs diverges (positive = move continued)", rows2, f4b)
json.dump(out, open("od_results.json", "w"), indent=1, default=float)
