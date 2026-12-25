"""The levels that passed in NY hours, tested around the clock by session. Globex day = 18:00 -> 16:00 ET (1-min bars).
Sessions: Asia 18:00-02:00, London 02:00-08:00, NY pre 08:00-09:30, NY AM 09:30-12:00, NY PM 12:00-16:00.
Levels (all known before they are used): prior day RTH high/low, prior week high/low, prior day POC, prior day VAH/VAL,
yesterday's overnight high/low (before 9:30) / today's overnight high/low (from 9:30), VWAP anchored at 18:00 and its
+/-1 and +/-2 sd bands (value from the previous bar, from 19:00). Zone +/-2.5. One trade per rule per level per session.
Rules + costs as before (reject / reclaim / break-and-go, stop past the visit extreme, 2R, 30 min).
Control: same levels moved by the 10 fixed offsets. Also 'react' = first touch in the session moves 15 pts back out
before closing 10 pts through (60 min). Design < 2026, holdout 2026."""
import numpy as np, pickle, sys, json
sys.argv = ["x"]
import nq_more as NM, assess as A
V = NM.V; SH = list(A.SHIFTS[:10]); OFFS = [0.0] + SH; SI, SS, CM = A.SLIP_IN, A.SLIP_STOP, A.COMM
SESS = [("Asia 18-02", 0, 480), ("London 02-08", 480, 840), ("NY pre 08-0930", 840, 930), ("NY AM 0930-12", 930, 1080), ("NY PM 12-16", 1080, 1320)]
END = 1320
def trade(C, H, L, ent, side, stop):
    entry = C[ent] + side * SI; risk = (entry - stop) * side
    if not (2 <= risk <= 25): return None
    tgt = entry + side * 2 * risk; k = ent
    for k in range(ent + 1, min(ent + 31, len(C))):
        if (L[k] <= stop) if side == 1 else (H[k] >= stop): return (-risk - SS - CM) / risk
        if (H[k] > tgt) if side == 1 else (L[k] < tgt): return (2 * risk - CM) / risk
    return ((C[k] - entry) * side - CM) / risk
def sim(C, H, L, cen, a, z, rule, half=2.5):
    i = max(a, 1)
    while i < z:
        top, bot = cen[i] + half, cen[i] - half
        if not (L[i] <= top and H[i] >= bot): i += 1; continue
        side = 1 if C[i - 1] > cen[i - 1] + half else -1 if C[i - 1] < cen[i - 1] - half else 0
        if side == 0: i += 1; continue
        ext = L[i] if side == 1 else H[i]; broke = False
        for q in range(i, min(i + 10, len(C))):
            t_, b_ = cen[q] + half, cen[q] - half
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            through = (C[q] < b_) if side == 1 else (C[q] > t_)
            back = (C[q] > t_ + 0.25) if side == 1 else (C[q] < b_ - 0.25)
            if rule == "reject":
                if through: break
                if back: return trade(C, H, L, q, side, ext - side)
            elif rule == "reclaim":
                if through: broke = True
                if broke and back: return trade(C, H, L, q, side, ext - side)
            else:
                if through: return trade(C, H, L, q, -side, (t_ + 1) if side == 1 else (b_ - 1))
                if back: break
        i += 1
    return None
def react(C, H, L, cen, a, z, half=2.5):
    for i in range(max(a, 1), z):
        if L[i] <= cen[i] + half and H[i] >= cen[i] - half:
            side = 1 if C[i - 1] > cen[i - 1] + half else -1 if C[i - 1] < cen[i - 1] - half else 0
            if side == 0: continue
            p = cen[i]
            for j in range(i, min(i + 60, len(C))):
                if (side == 1 and C[j] < p - half - 10) or (side == -1 and C[j] > p + half + 10): return 0
                if (side == 1 and H[j] >= p + half + 15) or (side == -1 and L[j] <= p - half - 15): return 1
            return 0
    return None
if __name__ == "__main__":
    rows = []   # (day, family, session, rule|'react', k, value)
    for n in range(11, len(NM.DAYS)):
        d = NM.DAYS[n]; x = V.D[d]; y = V.D[NM.DAYS[n - 1]]
        C, H, L = (np.asarray(x[k], float)[:END + 31] for k in ("gclose", "ghi", "glo"))
        w = np.asarray(x["gcount"], float)[:len(C)]; w = np.where(w > 0, w, 1)
        tp = (H + L + C) / 3; cw = np.cumsum(w); vw = np.cumsum(w * tp) / cw; sd = np.sqrt(np.maximum(np.cumsum(w * tp * tp) / cw - vw ** 2, 0))
        vw = np.concatenate([[vw[0]], vw[:-1]]); sd = np.concatenate([[sd[0]], sd[:-1]])
        _, _, _, LV = NM.levels(n); const = lambda p: np.full(len(C), float(p)); g = lambda nm: [float(c[0]) for c, s in LV.get(nm, [])]
        fam = {"Prior day RTH high/low": [(const(p), 0, END) for p in g("Prior RTH high/low")],
               "Prior week high/low": [(const(p), 0, END) for p in g("Prior week high/low")],
               "Prior day POC": [(const(p), 0, END) for p in g("Prior day POC")],
               "Prior day VAH/VAL": [(const(p), 0, END) for p in g("Prior day VAH/VAL")],
               "Overnight high/low": [(const(p), 0, 930) for p in (y.get("on") or [])] + [(const(p), 930, END) for p in (x.get("on") or [])],
               "VWAP (from 18:00)": [(vw, 60, END)],
               "VWAP +/-1 sd": [(vw + sd, 60, END), (vw - sd, 60, END)],
               "VWAP +/-2 sd": [(vw + 2 * sd, 60, END), (vw - 2 * sd, 60, END)]}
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
    pickle.dump(rows, open("anytime_rows.pkl", "wb")); print("rows", len(rows))
    