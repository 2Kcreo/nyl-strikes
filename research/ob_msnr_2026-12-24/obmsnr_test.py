"""Test Creo's Order Blocks + Liquidity (1/3/5/15m) and MSNR levels (study default 1H+4H, and 5-minute) on NQ,
New York 9:35-11:55, the same causal way as the NYL assessment, plus confluence with NYL Main zones."""
import numpy as np, pickle, sys, json, datetime as dt
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
from vp_test import zigzag
S = np.load("series.npz"); T, H, L, C = S["T"], S["H"], S["L"], S["C"]
E = pickle.load(open("engines.pkl", "rb")); NYL = pickle.load(open("days.pkl", "rb"))
EP = dt.datetime(2020, 1, 1)
# ---- sparse tables for "first bar after i with H >= x" / "L <= x"
def sparse(a, f):
    t = [a]; k = 1
    while 2 * k <= len(a): t.append(f(t[-1][:-k], t[-1][k:])); k *= 2
    return t
SH_, SL_ = sparse(H, np.maximum), sparse(L, np.minimum)
def first_hit(i, x, up):
    """first j > i with H[j] >= x (up) or L[j] <= x; len(T) if never"""
    n = len(T); j = i + 1
    if j >= n: return n
    tab = SH_ if up else SL_
    while j < n:
        lv = len(tab) - 1
        while lv >= 0:
            w = 1 << lv
            if j + w <= n:
                v = tab[lv][j]
                if (v < x) if up else (v > x): j += w; break
            lv -= 1
        else:
            return j
        if lv < 0: return j
    return n
def first_hit_strict(i, x, up): return first_hit(i, x + (1e-9 if up else -1e-9), up)
idx_of = lambda t: int(np.searchsorted(T, t))           # first bar with time >= t
# ---- objects with their birth and first-touch bar index
OBJ = {}
for k in (1, 3, 5, 15):
    blocks, liqs = E[f"ob{k}"]
    bl = []
    for bear, top, bot, born, left in blocks:
        i0 = idx_of(born) - 1
        tap = first_hit(i0, bot if bear else top, bear)
        bl.append((bear, top, bot, born, i0, tap))
    lq = []
    for hi_, p, born in liqs:
        i0 = idx_of(born) - 1
        lq.append((hi_, p, born, i0, first_hit_strict(i0, p, hi_)))
    OBJ[f"ob{k}"] = bl; OBJ[f"liq{k}"] = lq
for k in (5, 15, 60, 240):
    lv = []
    for p, a, kind, org, act in E[f"msnr{k}"]:
        i0 = idx_of(act) - 1
        if i0 < 0: continue
        up = p >= C[i0]
        lv.append((p, a, kind, org, act, i0, first_hit(i0, p, up)))
    OBJ[f"msnr{k}"] = lv
print("objects ready", flush=True)
DAYS = [d for d in V.DAYS if "close" in V.D[d] and len(V.D[d]["close"]) >= 390 and V.D[d].get("n_rth", 0) >= 20000]
def t930(d): return int(((dt.datetime.fromisoformat(d).replace(hour=9, minute=30)) - EP).total_seconds() // 60)
MSNR_CFG = {"MSNR study default (1H + 4H)": [(240, 2, 15), (60, 3, 5)], "MSNR 5-minute (A/V on 5m closes)": [(5, 3, 2)]}
def day_sets(d):
    t0 = t930(d); i930 = idx_of(t0) - 1; ref = C[i930]; out = {}; dyn = {}
    allob = []
    for k in (1, 3, 5, 15):
        live = [b for b in OBJ[f"ob{k}"] if b[3] <= t0 and b[5] > i930]
        bears = sorted([b for b in live if b[0]], key=lambda b: b[3])[-60:]; bulls = sorted([b for b in live if not b[0]], key=lambda b: b[3])[-60:]
        Z = [((b[1] + b[2]) / 2, max(1.0, (b[1] - b[2]) / 2)) for b in bears + bulls if abs((b[1] + b[2]) / 2 - ref) <= 400]
        out[f"OB {k}m live at 9:30"] = Z
        up = sorted([z for z in Z if z[0] >= ref])[:2]; dn = sorted([z for z in Z if z[0] < ref], reverse=True)[:2]
        allob += up + dn
        lq = [(q[1], 2.5) for q in OBJ[f"liq{k}"] if q[2] <= t0 and q[4] > i930 and abs(q[1] - ref) <= 400]
        out[f"Liquidity {k}m live at 9:30"] = lq
        # order blocks born during the session (9:30-11:55), tested from their birth
        dyn[f"OB {k}m born 9:30-11:55"] = [((b[1] + b[2]) / 2, max(1.0, (b[1] - b[2]) / 2), int(b[3] - t0)) for b in OBJ[f"ob{k}"] if t0 < b[3] <= t0 + 145]
    out["OB nearest 2 each side, 1/3/5/15m ('best at 9:30')"] = allob
    for name, cfg in MSNR_CFG.items():
        picked = []
        for k, side, age in cfg:
            cand = [x for x in OBJ[f"msnr{k}"] if x[4] <= t0 and max(x[3], x[4] - 1440) >= t0 - age * 1440 and x[6] > i930]
            for kindset, n in (((2,), 1), ((0, 1), side)):
                for above in (True, False):
                    c = sorted([x for x in cand if x[2] in kindset and (x[0] >= ref) == above], key=lambda x: x[0], reverse=not above)
                    got = 0
                    for x in c:
                        if got >= n: break
                        if any(abs(p - x[0]) <= 2.0 and (pk, pt) != (x[2], k) for p, pk, pt in picked): continue
                        picked.append((x[0], x[2], k)); got += 1
        out[name] = [(p, 2.5) for p, _, _ in picked]
    if d in NYL:
        z = NYL[d]; nyl = [(c, h) for c, h, _ in z["ndx"]] + [(c, h) for c, h, _ in z["q5"]]
        near = lambda c, h: any(abs(c - c2) <= h + h2 for c2, h2 in nyl)
        for nm in ("OB nearest 2 each side, 1/3/5/15m ('best at 9:30')", "MSNR study default (1H + 4H)", "MSNR 5-minute (A/V on 5m closes)"):
            out[nm + " | overlapping a NYL zone"] = [zz for zz in out[nm] if near(*zz)]
            out[nm + " | not near NYL"] = [zz for zz in out[nm] if not near(*zz)]
    return out, dyn, ref

def trades_dyn(x, Zs, rule, R):
    res = []
    for c, h, st in Zs:
        res += A.trades(x, [(c, h)], rule, R, t_entry=(max(5, st + 1), 145))
    return res

def sweeps(x, levels, R=2.0, t_entry=(5, 145), t_exit=180, tmax=30):
    """Liquidity sweep + reclaim: wick beyond the level, then a close back on the other side within 5 bars -> fade it."""
    Cc, Hh, Ll = np.asarray(x["close"]), np.asarray(x["hi"]), np.asarray(x["lo"]); out = []
    for p, _ in levels:
        above = p > Cc[t_entry[0] - 1]
        for i in range(t_entry[0], t_entry[1]):
            if (Hh[i] > p) if above else (Ll[i] < p):
                ext = Hh[i] if above else Ll[i]; ent = None
                for j in range(i, min(i + 5, t_entry[1])):
                    ext = max(ext, Hh[j]) if above else min(ext, Ll[j])
                    if (Cc[j] < p - 0.25) if above else (Cc[j] > p + 0.25): ent = j; break
                if ent is None: break
                side = -1 if above else 1
                entry = Cc[ent] + side * A.SLIP_IN; stop = ext - side * 1.0; risk = (entry - stop) * side
                if not (2 <= risk <= 25): break
                tgt = entry + side * R * risk; pnl = None
                for k in range(ent + 1, min(ent + 1 + tmax, t_exit)):
                    if (Ll[k] <= stop) if side == 1 else (Hh[k] >= stop): pnl = -risk - A.SLIP_STOP; break
                    if (Hh[k] > tgt) if side == 1 else (Ll[k] < tgt): pnl = R * risk; break
                if pnl is None: k = min(ent + tmax, t_exit - 1); pnl = (Cc[k] - entry) * side
                pnl -= A.COMM; out.append((pnl / risk, pnl)); break
    return out

rows = []
for d in DAYS:
    x0 = V.D[d]; x = dict(close=x0["close"].tolist(), hi=x0["hi1"].tolist(), lo=x0["lo1"].tolist())
    sets, dyn, ref = day_sets(d)
    tt = {15: zigzag(np.asarray(x["close"]), 15), 30: zigzag(np.asarray(x["close"]), 30)}
    for nm, Zs in sets.items():
        r = dict(day=d, var=nm, nz=len(Zs))
        for t in (15, 30):
            sc = A.level_score(x["close"], Zs, tt[t]) if Zs else None
            r[f"lv{t}"] = None if sc is None else (sc[0].tolist(), sc[1].tolist())
        for rule, R in (("reject", 2.0), ("reclaim", 2.0)):
            r[f"{rule}{R}"] = (A.trades(x, Zs, rule, R), [A.trades(x, [(c + o, h) for c, h in Zs], rule, R) for o in A.SHIFTS[:10]])
        if nm.startswith("Liquidity"):
            r["sweep2.0"] = (sweeps(x, Zs), [sweeps(x, [(c + o, h) for c, h in Zs]) for o in A.SHIFTS[:10]])
        rows.append(r)
    for nm, Zs in dyn.items():
        r = dict(day=d, var=nm, nz=len(Zs), lv15=None, lv30=None)
        for rule, R in (("reject", 2.0), ("reclaim", 2.0)):
            r[f"{rule}{R}"] = (trades_dyn(x, Zs, rule, R), [trades_dyn(x, [(c + o, h, st) for c, h, st in Zs], rule, R) for o in A.SHIFTS[:10]])
        rows.append(r)
pickle.dump(rows, open("obmsnr_rows.pkl", "wb")); print("rows", len(rows), "days", len(DAYS))
