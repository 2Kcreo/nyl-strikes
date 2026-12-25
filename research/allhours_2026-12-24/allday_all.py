"""Every level family, traded at any hour (18:00-17:00 ET), two rules each (rejection, reclaim), same costs and random shifts.
Each level is traded only while the indicator would still draw it:
  - order blocks: from birth to the first tap (first visit only); MSNR: from confirmation to the first touch (first visit only)
  - liquidity: from confirmation until swept (any visit; the sweep visit is the reclaim chance) or pushed out by 30 newer
  - NYL Main: 9:30 lock -> next day 9:30; VP 3D/7D nodes: whole Globex day; overnight high/low: 9:30 -> 17:00;
    prior RTH high/low: 16:00 -> next 16:00; round 100s: whole Globex day. One trade per rule per level per window."""
import numpy as np, pickle, sys, datetime as dt
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
S = np.load("series.npz"); T, H, L, C, DI = S["T"], S["H"], S["L"], S["C"], S["DI"]; DAYSALL = list(S["DAYS"])
E = pickle.load(open("engines.pkl", "rb")); NYL = pickle.load(open("days.pkl", "rb"))
SH = A.SHIFTS[:10]; OFFS = np.concatenate([[0.0], SH]); SI, SS, CM = A.SLIP_IN, A.SLIP_STOP, A.COMM
N = len(T); EP = dt.datetime(2020, 1, 1); CAP = 3 * 1380
gap = np.concatenate([np.diff(T) > 60, [True]])
idx = lambda t: int(np.searchsorted(T, t))
def run_trade(ent, side, ext):
    entry = C[ent] + side * SI; stop = ext - side * 1.0; risk = (entry - stop) * side
    if not (2 <= risk <= 25): return None
    tgt = entry + side * 2 * risk; k = ent
    for k in range(ent + 1, min(ent + 31, N)):
        if (L[k] <= stop) if side == 1 else (H[k] >= stop): return (-risk - SS - CM) / risk, -risk - SS - CM
        if (H[k] > tgt) if side == 1 else (L[k] < tgt): return (2 * risk - CM) / risk, 2 * risk - CM
        if gap[k]: break
    p = (C[k] - entry) * side - CM; return p / risk, p
def sim(p, half, a, z, rule, first_only):
    """first trade of 'rule' for level p (zone +/-half) between bars a and z. Returns (bar, R, pts) or None."""
    top, bot = p + half, p - half; j = max(a, 1); z = min(z, N)
    while j < z:
        seg = np.flatnonzero((L[j:z] <= top) & (H[j:z] >= bot))
        if not len(seg): return None
        i = j + seg[0]
        side = 1 if C[i - 1] > top else -1 if C[i - 1] < bot else 0
        if side == 0:
            if first_only: return None
            j = i + 1; continue
        ext = L[i] if side == 1 else H[i]; broke = False; hit = None
        for q in range(i, min(i + 10, z)):
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            through = (C[q] < bot) if side == 1 else (C[q] > top)
            back = (C[q] > top + 0.25) if side == 1 else (C[q] < bot - 0.25)
            if rule == "reject":
                if through: break
                if back: hit = q; break
            else:
                if through: broke = True
                if broke and back: hit = q; break
            if gap[q]: break
        if hit is not None:
            r = run_trade(hit, side, ext); return None if r is None else (hit, r[0], r[1])
        if first_only: return None
        j = i + 1
    return None
out = []   # (family, rule, k, bar, R, pts)
def do(fam, p, half, a, z, first_only, rules=("reject", "reclaim")):
    for k, off in enumerate(OFFS):
        for rule in rules:
            r = sim(p + off, half, a, z, rule, first_only)
            if r: out.append((fam, rule, k, r[0], r[1], r[2]))
# order blocks: first visit only, within 3 days of birth
for kk in (1, 3, 5, 15):
    for bear, top, bot, born, left in E[f"ob{kk}"][0]:
        b = idx(born); do(f"Order blocks {kk}m", (top + bot) / 2, max(1.0, (top - bot) / 2), b, b + CAP, True)
    print("OB", kk, len(out), flush=True)
# liquidity: until pushed out by 30 newer on the same side (sweep visit is the last visit for the real level; the
# shifted copies use the same window); any visit
for kk in (1, 3, 5, 15):
    lq = E[f"ob{kk}"][1]
    for isHigh in (True, False):
        lv = [(p, born) for h_, p, born in lq if h_ == isHigh]; bi = [idx(bn) for _, bn in lv]
        for n_, ((p, born), b) in enumerate(zip(lv, bi)):
            until = bi[n_ + 30] if n_ + 30 < len(lv) else N
            # the real level disappears at its sweep: cap the window there (+10 bars so the reclaim can finish)
            sw = b + 1 + np.flatnonzero((H[b + 1:until] > p) if isHigh else (L[b + 1:until] < p))[:1]
            z = int(sw[0]) + 11 if len(sw) else until
            do(f"Liquidity {kk}m", p, 2.5, b, z, False)
    print("LIQ", kk, len(out), flush=True)
# MSNR: first touch only; 1H + 4H (study default), and 5m
for kk, age in ((60, 5), (240, 15), (5, 2)):
    fam = "MSNR 1H + 4H" if kk in (60, 240) else "MSNR 5m"
    for p, a_, kind, org, act in E[f"msnr{kk}"]:
        b = idx(act); do(fam, p, 2.5, b, min(b + age * 1380, N), True)
    print("MSNR", kk, len(out), flush=True)
# daily static families
def day_start(di):
    w = np.flatnonzero(DI == di); return (int(w[0]), int(w[-1]) + 1) if len(w) else (None, None)
t_of = lambda d, h, m: int((dt.datetime.fromisoformat(d).replace(hour=h, minute=m) - EP).total_seconds() // 60)
for n_, d in enumerate(DAYSALL):
    a0, z0 = day_start(n_)
    if a0 is None: continue
    if d in NYL:
        z = NYL[d]; i930 = idx(t_of(d, 9, 30)); nxt = DAYSALL[n_ + 1] if n_ + 1 < len(DAYSALL) else None
        i930n = idx(t_of(nxt, 9, 30)) if nxt else N
        for c, h, _ in z["ndx"] + z["q5"]: do("NYL Main (options)", c, h, i930, i930n, False)
        for c, h in A.vp_zones(z, on=False): do("VP 3D + 7D nodes", c, h, a0, z0, False)
        for c in z["on"]: do("Overnight high/low", c, 2.5, i930, z0, False)
    if V.D.get(d, {}).get("rhi") is not None and n_ + 1 < len(DAYSALL):
        i16 = idx(t_of(d, 16, 0)); i16n = idx(t_of(DAYSALL[n_ + 1], 16, 0))
        for c in (V.D[d]["rhi"], V.D[d]["rlo"]): do("Prior RTH high/low", c, 2.5, i16, i16n, False)
    o = C[a0]
    for c in np.arange(np.ceil((o - 300) / 100) * 100, o + 300, 100): do("Round 100s", float(c), 2.5, a0, z0, False)
print("daily done", len(out), flush=True)
pickle.dump(out, open("allday_all_trades.pkl", "wb"))
