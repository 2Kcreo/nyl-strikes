"""Rejection rate at levels: of every touch (price enters a zone from outside), how often does price move X pts back
out the way it came before it moves X pts through the far side (within 60 min)? Real zones vs the same zones moved
15-60 pts, by level family and by things known at the moment of the touch."""
import numpy as np, pickle, sys, json
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
NYL = pickle.load(open("days.pkl", "rb"))
import obmsnr_test as OT          # rebuilds the OB / liquidity / MSNR objects (same as the last test)
SH = A.SHIFTS[:10]
def fam_zones(d):
    sets, dyn, ref = OT.day_sets(d); z = NYL[d]
    liq = []
    for k in (1, 3, 5, 15):
        for c, h in sets[f"Liquidity {k}m live at 9:30"]:
            if all(abs(c - c2) > 1.0 for c2, _ in liq): liq.append((c, 2.5))
    return {"NYL Main": [(c, h) for c, h, _ in z["ndx"]] + [(c, h) for c, h, _ in z["q5"]],
            "Order blocks (best at 9:30)": sets["OB nearest 2 each side, 1/3/5/15m ('best at 9:30')"],
            "Liquidity (1/3/5/15m)": liq,
            "MSNR 1H+4H": sets["MSNR study default (1H + 4H)"], "MSNR 5m": sets["MSNR 5-minute (A/V on 5m closes)"],
            "VP 3D + 7D nodes": A.vp_zones(z, on=False), "Overnight high/low": [(c, 2.5) for c in z["on"]],
            "Prior RTH high/low": [(c, 2.5) for c in z["prth"]]}
FAMS = None
rows = []           # (day, family, real(0)/shift k, touch_no, minute, speed, confl, width, out10, out20)
for d in sorted(NYL):
    x0 = V.D[d]; Cc, Hh, Ll = x0["close"], x0["hi1"], x0["lo1"]
    F = fam_zones(d); FAMS = list(F)
    real_all = [(f, c, h) for f, Z in F.items() for c, h in Z]
    for f, Z in F.items():
        others = [(c2, h2, f2) for f2, c2, h2 in real_all if f2 != f]
        for k, off in enumerate(np.concatenate([[0.0], SH])):
            for c0, h in Z:
                c = c0 + off; top, bot = c + h, c - h
                inz = (Ll[5:146] <= top) & (Hh[5:146] >= bot)
                outside_prev = (Cc[4:145] > top) | (Cc[4:145] < bot)
                ent = np.flatnonzero(inz & outside_prev) + 5
                if not len(ent): continue
                cf = len({f2 for c2, h2, f2 in others if abs(c2 - c) <= h + h2})
                tn = 0; last = -99
                for i in ent:
                    if i - last < 3: continue          # same visit
                    tn += 1; last = i
                    side = 1 if Cc[i - 1] > top else -1
                    sp = (Cc[i - 11] - Cc[i - 1]) * side if i >= 11 else 0.0      # pts moved toward the zone in the last 10 min
                    res = []
                    for X in (10.0, 20.0):
                        up = top + X; dn = bot - X; o = 0
                        for j in range(i, min(i + 60, 390)):
                            hu, hd = Hh[j] >= up, Ll[j] <= dn
                            if side == 1:
                                if hd: o = -1; break
                                if hu: o = 1; break
                            else:
                                if hu: o = -1; break
                                if hd: o = 1; break
                        res.append(o)
                    rows.append((d, f, k, tn, int(i), float(sp), cf, float(2 * h), res[0], res[1]))
R = np.array([(r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9]) for r in rows], float)
meta = [(r[0], r[1]) for r in rows]
pickle.dump((R, meta, FAMS), open("reject_rows.pkl", "wb")); print("touches", len(rows))
