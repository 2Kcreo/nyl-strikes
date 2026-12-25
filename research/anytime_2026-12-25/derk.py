"""Derk-style shelves, from the rules in Creo's ShelfZones study (Nov 2026): a shelf is where the volume profile tapers
off (the edge of a high-volume area), tightened to where swing highs / lows / wicks cluster. Profiles: prior full session
(18:00-17:00) and 7-day / 10-day composites. Rows are 2 pts (the tape cache; his study used 4 ticks).
 taper edge  = HVN edge from the profile (volume drops below 55% of the node's peak)
 price match = 15-min and 30-min period highs / lows from the same window that sit within 3 pts of the edge
 zone        = from the lowest to the highest matched wick (clipped to 2-8 pts wide); no match -> edge +/-2.5
 Variants: every taper edge / 2+ matched wicks / 3+ matched wicks / 3+ wicks from 2+ different sessions (composites).
Used for the whole next session; around the clock by session; same rules, costs and moved-line control."""
import numpy as np, pickle, sys
sys.argv = ["x"]
import nq_more as NM, assess as A
from anytime import sim, react, SESS, END
V = NM.V; OFFS = [0.0] + list(A.SHIFTS[:10])
def period_hl(q):
    hi, lo = np.asarray(q["ghi"], float), np.asarray(q["glo"], float); out = []
    for w in (15, 30):
        m = len(hi) // w * w; out += list(hi[:m].reshape(-1, w).max(1)) + list(lo[:m].reshape(-1, w).min(1))
    return np.array(out)
rows = []; cnt = {}
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]; x = V.D[d]; P = [V.D[NM.DAYS[j]] for j in range(n - 10, n)]
    C, H, L = (np.asarray(x[k], float)[:END + 31] for k in ("gclose", "ghi", "glo"))
    fam = {}
    for src, days in (("prior session", P[-1:]), ("7-day", P[-7:]), ("10-day", P[-10:])):
        prof = V.merge([q["vol"] for q in days]); edges = [p for t, p in V.analyze(prof, False, True) if t == "hvn"]
        wicks = [period_hl(q) for q in days]
        for e in edges:
            near = [w[np.abs(w - e) <= 3.0] for w in wicks]; allw = np.concatenate(near); k = len(allw); ns = sum(1 for w in near if len(w))
            if k >= 2:
                lo_, hi_ = allw.min(), allw.max(); wd = min(8.0, max(2.0, hi_ - lo_)); cen = (lo_ + hi_) / 2; half = wd / 2
            else: cen, half = e, 2.5
            fam.setdefault(f"{src} | every taper edge", []).append((e, 2.5))
            if k >= 2: fam.setdefault(f"{src} | shelf, 2+ wicks", []).append((cen, half))
            if k >= 3: fam.setdefault(f"{src} | shelf, 3+ wicks", []).append((cen, half))
            if k >= 3 and ns >= 2: fam.setdefault(f"{src} | shelf, 3+ wicks, 2+ sessions", []).append((cen, half))
    for fn, lv in fam.items():
        cnt[fn] = cnt.get(fn, 0) + len(lv)
        for p, hf in lv:
            for k, off in enumerate(OFFS):
                cen = np.full(len(C), p + off)
                for sn, sa, sz in SESS:
                    for rule in ("reject", "reclaim", "breakgo"):
                        r = sim(C, H, L, cen, sa, sz, rule, hf)
                        if r is not None: rows.append((d, fn, sn, rule, k, r))
                    r = react(C, H, L, cen, sa, sz, hf)
                    if r is not None: rows.append((d, fn, sn, "react", k, r))
pickle.dump(rows, open("derk_rows.pkl", "wb")); print("rows", len(rows)); print({k: round(v / (len(NM.DAYS) - 11), 2) for k, v in cnt.items()})
