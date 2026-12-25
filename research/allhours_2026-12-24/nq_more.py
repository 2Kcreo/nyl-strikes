"""More NQ-only levels, New York hours 9:35-15:55, three trade rules each (rejection, reclaim, break-and-go),
same costs and matched random lines. Design 2024-25, holdout 2026.
VWAP uses trade counts per minute as weights (the tape cache has no per-minute volume), typical price (H+L+C)/3."""
import numpy as np, pickle, sys, json
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
SH = A.SHIFTS[:10]; OFFS = np.concatenate([[0.0], SH]); SI, SS, CM = A.SLIP_IN, A.SLIP_STOP, A.COMM
DAYS = [d for d in V.DAYS if "close" in V.D[d] and len(V.D[d]["close"]) >= 390 and V.D[d].get("n_rth", 0) >= 20000]
def trade(C, H, L, ent, side, stop):
    entry = C[ent] + side * SI; risk = (entry - stop) * side
    if not (2 <= risk <= 25): return None
    tgt = entry + side * 2 * risk; k = ent
    for k in range(ent + 1, min(ent + 31, 390)):
        if (L[k] <= stop) if side == 1 else (H[k] >= stop): return (-risk - SS - CM) / risk, -risk - SS - CM
        if (H[k] > tgt) if side == 1 else (L[k] < tgt): return (2 * risk - CM) / risk, 2 * risk - CM
    p = (C[k] - entry) * side - CM; return p / risk, p
def sim(C, H, L, cen, half, a, rule):
    """cen: array of level price per bar (static levels = constant). First trade of the rule from bar a."""
    i = max(a, 1)
    while i < 386:
        top, bot = cen[i] + half, cen[i] - half
        if not (L[i] <= top and H[i] >= bot): i += 1; continue
        pt, pb = cen[i - 1] + half, cen[i - 1] - half
        side = 1 if C[i - 1] > pt else -1 if C[i - 1] < pb else 0
        if side == 0: i += 1; continue
        ext = L[i] if side == 1 else H[i]; broke = False
        for q in range(i, min(i + 10, 386)):
            t_, b_ = cen[q] + half, cen[q] - half
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            through = (C[q] < b_) if side == 1 else (C[q] > t_)
            back = (C[q] > t_ + 0.25) if side == 1 else (C[q] < b_ - 0.25)
            if rule == "reject":
                if through: break
                if back: r = trade(C, H, L, q, side, ext - side * 1.0); return r
            elif rule == "reclaim":
                if through: broke = True
                if broke and back: r = trade(C, H, L, q, side, ext - side * 1.0); return r
            else:   # break-and-go: first close through -> go with it, stop 1 pt beyond the other side of the zone
                if through: r = trade(C, H, L, q, -side, (t_ + 1.0) if side == 1 else (b_ - 1.0)); return r
                if back: break
        i += 1
    return None
def levels(n):
    d = DAYS[n]; x = V.D[d]; y = V.D[DAYS[n - 1]]
    C, H, L = x["close"], x["hi1"], x["lo1"]
    w = np.asarray(x["gcount"][930:1320], float); w = np.where(w > 0, w, 1)
    tp = (H + L + C) / 3; cw = np.cumsum(w); vw = np.cumsum(w * tp) / cw
    var = np.maximum(np.cumsum(w * tp * tp) / cw - vw ** 2, 0); sd = np.sqrt(var)
    vw_l = np.concatenate([[vw[0]], vw[:-1]]); sd_l = np.concatenate([[sd[0]], sd[:-1]])   # value known at the previous bar
    out = {"VWAP": [(vw_l, 5)], "VWAP +/-1 sd": [(vw_l + sd_l, 5), (vw_l - sd_l, 5)], "VWAP +/-2 sd": [(vw_l + 2 * sd_l, 5), (vw_l - 2 * sd_l, 5)]}
    const = lambda p: np.full(390, float(p))
    out["Initial balance high/low (from 10:30)"] = [(const(H[:60].max()), 60), (const(L[:60].min()), 60)]
    out["Opening range 15 min high/low (from 9:45)"] = [(const(H[:15].max()), 15), (const(L[:15].min()), 15)]
    out["Asia high/low"] = [(const(p), 5) for p in (x["asia"] or [])]; out["London high/low"] = [(const(p), 5) for p in (x["lon"] or [])]
    out["Overnight high/low"] = [(const(p), 5) for p in (x["on"] or [])]
    out["Prior RTH high/low"] = [(const(p), 5) for p in (y["rhi"], y["rlo"])] if y.get("rhi") is not None else []
    out["Prior RTH close (gap level)"] = [(const(y["close"][-1]), 5)]
    out["Today's RTH open"] = [(const(x["open"]), 5)]
    poc = V.analyze(y["rvol"], True, False)
    out["Prior day POC"] = [(const(p), 5) for _, p in poc]
    # prior day value area (70% of RTH volume around the POC, 2-pt bins)
    vb = y["rvol"]; ks = sorted(vb); vals = np.array([vb[k] for k in ks]); tot = vals.sum(); i0 = int(np.argmax(vals)); lo_ = hi_ = i0; acc = vals[i0]
    while acc < 0.7 * tot:
        up = vals[hi_ + 1] if hi_ + 1 < len(vals) else -1; dn = vals[lo_ - 1] if lo_ > 0 else -1
        if up >= dn: hi_ += 1; acc += up
        else: lo_ -= 1; acc += dn
    out["Prior day VAH/VAL"] = [(const(ks[hi_] * 2.0 if isinstance(ks[hi_], (int, np.integer)) else ks[hi_]), 5), (const(ks[lo_] * 2.0 if isinstance(ks[lo_], (int, np.integer)) else ks[lo_]), 5)]
    wk = [V.D[DAYS[j]] for j in range(max(0, n - 10), n) if V.D[DAYS[j]].get("rhi") is not None]
    import datetime as dt
    cur = dt.date.fromisoformat(d).isocalendar()[:2]
    pw = [z for z in wk if dt.date.fromisoformat(z["day"]).isocalendar()[:2] != cur and dt.date.fromisoformat(z["day"]).isocalendar()[1] == (dt.date.fromisoformat(d) - dt.timedelta(days=7)).isocalendar()[1]]
    out["Prior week high/low"] = [(const(max(z["hi"] for z in pw)), 5), (const(min(z["lo"] for z in pw)), 5)] if pw else []
    return C, H, L, out
# check the bin units of the volume profile keys once
k0 = sorted(V.D[DAYS[5]]["rvol"])[:3]; print("rvol keys sample", k0, "close", V.D[DAYS[5]]["close"][0])
rows = []
for n in range(11, len(DAYS)):
    C, H, L, LV = levels(n); d = DAYS[n]
    for fam, items in LV.items():
        for cen, start in items:
            for k, off in enumerate(OFFS):
                for rule in ("reject", "reclaim", "breakgo"):
                    r = sim(C, H, L, cen + off, 2.5, start, rule)
                    if r: rows.append((d, fam, rule, k, r[0], r[1]))
pickle.dump(rows, open("nq_more_rows.pkl", "wb")); print("trades", len(rows))
