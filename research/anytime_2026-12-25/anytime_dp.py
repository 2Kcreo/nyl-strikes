"""Delta profile (16-tick = 4-pt rows and 32-tick = 8-pt rows) and volume profile at 8-tick (2-pt) vs 16-tick (4-pt) rows,
around the clock by session. Same rules, costs and moved-line control as anytime.py. Profiles use only finished days.
Delta levels (his Pine 'delta areas' logic): 'delta high' rows = the row with the most net buying and the row with the
most net selling; 'delta low' rows = heavy-volume rows where buying and selling were nearly balanced (|delta| <= 10% of
volume). From the prior day and from the last 3 days. Zone half-width: 2.5 pts (4 pts for 32-tick rows).
VP: prior day RTH and 10-day composite: POC, VAH/VAL, HVN edges, LVNs at both row sizes."""
import numpy as np, pickle, sys
sys.argv = ["x"]
import nq_more as NM, assess as A
from anytime import sim, react, SESS, END
V = NM.V; OFFS = [0.0] + list(A.SHIFTS[:10])
half2 = lambda m: {k2: sum(v for k, v in m.items() if k // 2 == k2) for k2 in {k // 2 for k in m}}
def poc_va(vb, B):
    ks = sorted(vb); vals = np.array([vb[k] for k in ks], float); tot = vals.sum(); i0 = int(np.argmax(vals)); lo = hi = i0; acc = vals[i0]
    while acc < 0.7 * tot:
        up = vals[hi + 1] if hi + 1 < len(vals) else -1; dn = vals[lo - 1] if lo > 0 else -1
        if up >= dn: hi += 1; acc += up
        else: lo -= 1; acc += dn
    return ks[i0] * B + B / 2, ks[hi] * B + B, ks[lo] * B
def nodes(vb, B):
    old = V.BIN; V.BIN = B; a = V.analyze(vb, False, True); V.BIN = old
    return [p for t, p in a if t == "hvn"], [p for t, p in a if t == "lvn"]
rows = []
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]; x = V.D[d]; P = [V.D[NM.DAYS[j]] for j in range(n - 10, n)]; y = P[-1]
    C, H, L = (np.asarray(x[k], float)[:END + 31] for k in ("gclose", "ghi", "glo")); const = lambda p: np.full(len(C), float(p))
    fam = {}
    def put(nm, ps, half=2.5): fam.setdefault(nm, []).extend((const(p), half) for p in ps)
    for lab, B, tr in (("8-tick", 2.0, lambda m: m), ("16-tick", 4.0, half2)):
        for src, m in (("Prior day RTH", tr(y["rvol"])), ("10-day composite", tr(V.merge([q["vol"] for q in P])))):
            p, vh, vl = poc_va(m, B); hv, lv = nodes(m, B)
            put(f"VP {lab} | {src} POC", [p]); put(f"VP {lab} | {src} VAH/VAL", [vh, vl]); put(f"VP {lab} | {src} HVN edges", hv); put(f"VP {lab} | {src} LVNs", lv)
    for src, mv, md in (("prior day", y["dvol"], y["dlt"]), ("3-day", V.merge([q["dvol"] for q in P[-3:]]), V.merge([q["dlt"] for q in P[-3:]]))):
        da = V.delta_areas(mv, md)
        put(f"Delta 16-tick | {src} delta-high rows", [p for t, p in da if t == "dhi"]); put(f"Delta 16-tick | {src} balanced heavy rows", [p for t, p in da if t == "dlo"])
        da = V.delta_areas(half2(mv), half2(md))
        put(f"Delta 32-tick | {src} delta-high rows", [2 * p for t, p in da if t == "dhi"], 4.0); put(f"Delta 32-tick | {src} balanced heavy rows", [2 * p for t, p in da if t == "dlo"], 4.0)
    for fn, items in fam.items():
        for cen0, hf in items:
            for k, off in enumerate(OFFS):
                cen = cen0 + off
                for sn, sa, sz in SESS:
                    for rule in ("reject", "reclaim", "breakgo"):
                        r = sim(C, H, L, cen, sa, sz, rule, hf)
                        if r is not None: rows.append((d, fn, sn, rule, k, r))
                    r = react(C, H, L, cen, sa, sz, hf)
                    if r is not None: rows.append((d, fn, sn, "react", k, r))
    if n % 100 == 0: print(n, len(rows), flush=True)
pickle.dump(rows, open("anytime_dp_rows.pkl", "wb")); print("rows", len(rows))
