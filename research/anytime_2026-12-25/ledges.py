"""Shelves / ledges: several wick highs (or lows) at about the same price, made at different times, that price has not
broken since. Set before running. Built from the previous 3 full sessions (18:00-17:00), used for the whole next
session (static, so nothing from today is used). Around the clock by session, same rules / costs / moved-line control.
 wick high = 1-min pivot high (5 bars each side) or 5-min pivot high (3 bars each side)
 ledge     = pivot highs within 2 pts below the top one, never exceeded after the first of them,
             counted as separate 'times' when 30+ minutes apart.
 Variants: touches from 1 time (plain unbroken swing, the baseline), 2 times, 3+ times; on 1-min and 5-min wicks."""
import numpy as np, pickle, sys
sys.argv = ["x"]
import nq_more as NM, assess as A
from anytime import sim, react, SESS, END
V = NM.V; OFFS = [0.0] + list(A.SHIFTS[:10]); W = 2.0
def pivots(Hh, Ll, Lb):
    n = len(Hh); ph, pl = [], []
    for i in range(Lb, n - Lb):
        if Hh[i] > Hh[i - Lb:i].max() and Hh[i] >= Hh[i + 1:i + Lb + 1].max(): ph.append(i)
        if Ll[i] < Ll[i - Lb:i].min() and Ll[i] <= Ll[i + 1:i + Lb + 1].min(): pl.append(i)
    return ph, pl
def ledges(X, piv, mins_per_bar, high):
    """X = highs (high=True) or lows; returns list of (price, n_times)."""
    n = len(X); s = 1 if high else -1
    fut = np.full(n + 1, -1e18); 
    for i in range(n - 1, -1, -1): fut[i] = max(fut[i + 1], s * X[i])      # best extreme from i on (in 'high' space)
    cand = sorted(piv, key=lambda i: -s * X[i]); used = set(); out = []
    for i in cand:
        if i in used: continue
        top = s * X[i]
        mem = sorted(j for j in piv if j not in used and top - W <= s * X[j] <= top)
        if fut[mem[0]] > top + 1e-9: continue                             # exceeded after the first touch -> broken
        times = 1
        for a, b in zip(mem, mem[1:]):
            if (b - a) * mins_per_bar >= 30: times += 1
        used.update(mem); out.append((X[i], times))
    return out
rows = []
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]; x = V.D[d]; P = [V.D[NM.DAYS[j]] for j in range(n - 3, n)]
    Hh = np.concatenate([np.asarray(q["ghi"], float) for q in P]); Ll = np.concatenate([np.asarray(q["glo"], float) for q in P])
    C, H, L = (np.asarray(x[k], float)[:END + 31] for k in ("gclose", "ghi", "glo")); ref = C[0]
    fam = {}
    for lab, mp, Lb in (("1-min wicks", 1, 5), ("5-min wicks", 5, 3)):
        if mp == 1: h_, l_ = Hh, Ll
        else:
            m = len(Hh) // 5 * 5; h_ = Hh[:m].reshape(-1, 5).max(1); l_ = Ll[:m].reshape(-1, 5).min(1)
        ph, pl = pivots(h_, l_, Lb)
        for price, t in ledges(h_, ph, mp, True) + ledges(l_, pl, mp, False):
            if abs(price - ref) > 400: continue
            fam.setdefault(f"{lab} | {'1 time (plain swing)' if t == 1 else '2 times' if t == 2 else '3+ times'}", []).append(price)
    for fn, lv in fam.items():
        for p in lv:
            for k, off in enumerate(OFFS):
                cen = np.full(len(C), p + off)
                for sn, sa, sz in SESS:
                    for rule in ("reject", "reclaim", "breakgo"):
                        r = sim(C, H, L, cen, sa, sz, rule)
                        if r is not None: rows.append((d, fn, sn, rule, k, r))
                    r = react(C, H, L, cen, sa, sz)
                    if r is not None: rows.append((d, fn, sn, "react", k, r))
    if n % 100 == 0: print(n, len(rows), {k: len(v) for k, v in fam.items()}, flush=True)
pickle.dump(rows, open("ledges_rows.pkl", "wb")); print("rows", len(rows))
