"""Assessment of NYL Stacked level variants on NQ (point-in-time levels from build_days.py).
Part 1: level quality (turn precision vs the same zones moved 15-60 pts).
Part 2: causal trades: enter only after a confirmed rejection / reclaim close, next-bar fill proxy, costs.
Part 3: chronological splits, quarterly walk-forward, volatility regimes.
Part 4: Prop Rinse opening-drive baseline with / without NYL filters (prespecified)."""
import json, pickle, sys, numpy as np, datetime as dt
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
from vp_test import zigzag, zones as group5
DAYS = pickle.load(open("days.pkl", "rb")); KEYS = sorted(DAYS)
rng = np.random.default_rng(7)
SHIFTS = np.array([s * (1 if rng.random() < .5 else -1) for s in rng.uniform(15, 60, 20)])   # matched random: same zones moved
# ---------------- costs (NQ, 1 contract, $20/pt) ----------------
SLIP_IN, SLIP_STOP, COMM = 0.5, 0.5, 0.25          # pts: 2 ticks entry (market after close), 2 ticks on stops, ~$5 round trip
PV = 20.0

def vp_zones(d, on=True, n3=True, n7=True):
    lv = (d["on"] if on else []) + (d["n3"] if n3 else []) + (d["n7"] if n7 else [])
    return [(c, h) for c, h in group5(lv)]

def SETS(d):
    ndx = [(c, h) for c, h, _ in d["ndx"]]; q5 = [(c, h) for c, h, _ in d["q5"]]
    main = ndx + q5
    o = {"NDX-only (NDX-led zones)": ndx,
         "NDX + QQQ layer 5 (Main options levels)": main,
         "Main options levels, stacks only": [(c, h) for c, h, st in d["ndx"] if st],
         "Main options levels + EM filter": [(c, h) for c, h in main if d["em_pts"] is None or abs(c - d["open"]) <= d["em_pts"] + 0]
                                            or [],
         "Main full daytime (options + ON H/L + 3D + 7D)": main + vp_zones(d),
         "VP only (ON H/L + 3D + 7D)": vp_zones(d),
         "Control: round 100s": [(float(k), 2.5) for k in np.arange(np.floor(min(d["close"]) / 100 - 3) * 100, max(d["close"]) + 300, 100)],
         "Control: prior RTH high/low": [(c, 2.5) for c in d["prth"]]}
    return o

VARS = list(SETS(DAYS[KEYS[0]]).keys())

# ---------------- Part 1: level quality ----------------
def level_score(px, Zs, turns, start=5):
    px = np.asarray(px[start:]); T = np.array([p for i, p in turns if i >= start])
    if not Zs: return None
    Zc = np.array(Zs); cs, es = [], []
    for off in np.concatenate([[0.0], SHIFTS]):
        c = Zc[:, 0] + off; h = Zc[:, 1]
        inz = np.abs(px[:, None] - c[None, :]) <= h[None, :]
        es.append(int((inz[1:] & ~inz[:-1]).sum() + inz[0].sum()))
        cs.append(int((np.abs(T[:, None] - c[None, :]) <= h[None, :]).any(1).sum()) if len(T) else 0)
    return np.array(cs, float), np.array(es, float)

# ---------------- Part 2: causal trades ----------------
def trades(d, Zs, rule, tgtR, t_entry=(5, 145), t_exit=180, tmax=30):
    """rule 'reject': price trades into zone from outside; a later 1-min close back outside on the approach side
    (>= 1 tick past the edge) within 10 bars, before any close beyond the far edge -> enter at that close + slippage.
    rule 'reclaim': a close beyond the far edge, then within 10 bars a close back past the near edge -> enter.
    Stop = visit extreme -/+ 1 pt (known at entry). Target = tgtR x risk. Time stop tmax min; flat by 12:00+.
    Bars: index 0 = 9:30. Entries 9:35-11:55. Risk 2-25 pts else skipped. Returns list of (R_net, pts_net)."""
    C, H, L = np.asarray(d["close"]), np.asarray(d["hi"]), np.asarray(d["lo"]); out = []
    for c, h in Zs:
        top, bot = c + h, c - h
        i = t_entry[0]
        while i < t_entry[1]:
            side = 1 if C[i - 1] > top else -1 if C[i - 1] < bot else 0
            if side == 0 or not (L[i] <= top and H[i] >= bot): i += 1; continue
            ext = L[i] if side == 1 else H[i]; broke = False; ent = None
            for j in range(i, min(i + 10, t_entry[1])):
                ext = min(ext, L[j]) if side == 1 else max(ext, H[j])
                beyond = C[j] < bot if side == 1 else C[j] > top
                back = C[j] > top + 0.25 if side == 1 else C[j] < bot - 0.25
                if rule == "reject":
                    if beyond: break
                    if back and j > i - 1: ent = j; break
                else:
                    if beyond: broke = True
                    if broke and back: ent = j; break
            if ent is None: i += 1; continue
            entry = C[ent] + side * SLIP_IN; stop = ext - side * 1.0; risk = (entry - stop) * side
            if not (2 <= risk <= 25): i = ent + 1; continue
            tgt = entry + side * tgtR * risk; pnl = None
            for k in range(ent + 1, min(ent + 1 + tmax, t_exit)):
                if (L[k] <= stop) if side == 1 else (H[k] >= stop): pnl = -risk - SLIP_STOP; break
                if (H[k] > tgt) if side == 1 else (L[k] < tgt): pnl = tgtR * risk; break
            if pnl is None:
                k = min(ent + tmax, t_exit - 1); pnl = (C[k] - entry) * side
            pnl -= COMM
            out.append(((pnl) / risk, pnl))
            break            # one trade per zone per day (first confirmed signal)
    return out

RULES = [("reject", 1.0), ("reject", 2.0), ("reclaim", 2.0)]

def run():
    rows = []
    for day in KEYS:
        d = DAYS[day]; px = d["close"]
        tt = {15: zigzag(np.asarray(px), 15), 30: zigzag(np.asarray(px), 30)}
        S = SETS(d)
        for v, Zs in S.items():
            rec = dict(day=day, var=v, nz=len(Zs))
            for t in (15, 30):
                sc = level_score(px, Zs, tt[t])
                rec[f"lv{t}"] = None if sc is None else (sc[0].tolist(), sc[1].tolist())
            for rule, R in RULES:
                real = trades(d, Zs, rule, R)
                shf = [trades(d, [(c + off, h) for c, h in Zs], rule, R) for off in SHIFTS[:10]]
                rec[f"{rule}{R}"] = (real, shf)
            rows.append(rec)
    return rows

if __name__ == "__main__":
    rows = run()
    pickle.dump(rows, open("rows.pkl", "wb")); print("rows", len(rows))
