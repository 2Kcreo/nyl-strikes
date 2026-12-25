"""More volume-profile levels, around the clock by session (same rules, costs, moved-line control as anytime.py).
All built only from data finished before 18:00 of the Globex day (overnight profile: only used from 9:30).
 - Prior day RTH: POC, VAH/VAL, HVN edges, LVNs          - Prior day full session (18:00-17:00): POC, VAH/VAL
 - 3-day / 5-day / 10-day composite (full sessions): POC, VAH/VAL; 3-day and 10-day HVN edges and LVNs
 - Prior week composite: POC, VAH/VAL
 - Naked POCs: RTH POCs of the last 10 days that no later session has traded through yet
 - Overnight profile (18:00-9:30, built from 1-min bars weighted by trade count): POC, VAH/VAL, used 9:30-16:00"""
import numpy as np, pickle, sys, datetime as dt
sys.argv = ["x"]
import nq_more as NM, assess as A
from anytime import sim, react, SESS, END
V = NM.V; OFFS = [0.0] + list(A.SHIFTS[:10])
def poc_va(vb):
    ks = sorted(vb); vals = np.array([vb[k] for k in ks], float); tot = vals.sum(); i0 = int(np.argmax(vals)); lo = hi = i0; acc = vals[i0]
    while acc < 0.7 * tot:
        up = vals[hi + 1] if hi + 1 < len(vals) else -1; dn = vals[lo - 1] if lo > 0 else -1
        if up >= dn: hi += 1; acc += up
        else: lo -= 1; acc += dn
    return ks[i0] * 2.0 + 1.0, ks[hi] * 2.0 + 2.0, ks[lo] * 2.0
def nodes(vb):
    a = V.analyze(vb, False, True); return [p for t, p in a if t == "hvn"], [p for t, p in a if t == "lvn"]
rows = []
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]; x = V.D[d]; P = [V.D[NM.DAYS[j]] for j in range(n - 10, n)]; y = P[-1]
    C, H, L = (np.asarray(x[k], float)[:END + 31] for k in ("gclose", "ghi", "glo")); const = lambda p: np.full(len(C), float(p))
    fam = {}
    def put(nm, ps, a=0, z=END): fam.setdefault(nm, []).extend((const(p), a, z) for p in ps)
    p, vh, vl = poc_va(y["rvol"]); put("Prior day RTH POC", [p]); put("Prior day RTH VAH/VAL", [vh, vl])
    hv, lv = nodes(y["rvol"]); put("Prior day RTH HVN edges", hv); put("Prior day RTH LVNs", lv)
    p, vh, vl = poc_va(y["vol"]); put("Prior day full-session POC", [p]); put("Prior day full-session VAH/VAL", [vh, vl])
    for k in (3, 5, 10):
        m = V.merge([q["vol"] for q in P[-k:]]); p, vh, vl = poc_va(m); put(f"{k}-day composite POC", [p]); put(f"{k}-day composite VAH/VAL", [vh, vl])
        if k in (3, 10): hv, lv = nodes(m); put(f"{k}-day composite HVN edges", hv); put(f"{k}-day composite LVNs", lv)
    cur = dt.date.fromisoformat(d).isocalendar()[:2]; pwk = (dt.date.fromisoformat(d) - dt.timedelta(days=7)).isocalendar()[:2]
    pw = [q for q in P if dt.date.fromisoformat(q["day"]).isocalendar()[:2] == pwk]
    if pw: p, vh, vl = poc_va(V.merge([q["vol"] for q in pw])); put("Prior week composite POC", [p]); put("Prior week composite VAH/VAL", [vh, vl])
    nk = []
    for j in range(len(P) - 1):                                   # P[j] older; later sessions P[j+1:]
        pj = poc_va(P[j]["rvol"])[0]
        if not any(q["lo"] <= pj <= q["hi"] for q in P[j + 1:]): nk.append(pj)
    put("Naked POCs (last 10 days)", nk)
    tp = ((H + L + C) / 3)[:930]; w = np.asarray(x["gcount"], float)[:930]; ob = {}
    for t_, w_ in zip(tp, w): k_ = int(t_ // 2); ob[k_] = ob.get(k_, 0) + max(w_, 1)
    p, vh, vl = poc_va(ob); put("Overnight POC (from 9:30)", [p], 930); put("Overnight VAH/VAL (from 9:30)", [vh, vl], 930)
    for fn, items in fam.items():
        for cen0, a0, z0 in items:
            for k, off in enumerate(OFFS):
                cen = cen0 + off
                for sn, sa, sz in SESS:
                    a, z = max(sa, a0), min(sz, z0)
                    if a >= z: continue
                    for rule in ("reject", "reclaim", "breakgo"):
                        r = sim(C, H, L, cen, a, z, rule)
                        if r is not None: rows.append((d, fn, sn, rule, k, r))
                    r = react(C, H, L, cen, a, z)
                    if r is not None: rows.append((d, fn, sn, "react", k, r))
    if n % 100 == 0: print(n, len(rows), flush=True)
pickle.dump(rows, open("anytime_vp_rows.pkl", "wb")); print("rows", len(rows))
