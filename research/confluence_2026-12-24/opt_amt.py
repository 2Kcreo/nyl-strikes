"""See PRESPEC_options_amt.md."""
import numpy as np, pickle, json, time
from pathlib import Path
from amt_nyl import amt_levels, NM, NYL
import assess as A
OG = Path("/home/claude/nyl-strikes/research/optgreeks"); HOLD = "2026-01-01"
SH = list(A.SHIFTS[:10]); OFFS = [0.0] + SH
def gex_info(d, r):
    f = OG / f"{d}.json"
    if not f.exists(): return None, None
    og = json.loads(f.read_text()); S = og["S"]
    g = sum(x[1] for x in og["adte"] if abs(x[0] / S - 1) <= 0.03)
    fl = [x for x in (og.get("flip") or []) if x]
    flip = min(fl, key=lambda x: abs(x - S)) * r if fl else None
    return g, flip
def touches(C, H, L, p, a=5, half=2.5, maxn=3):
    out = []; i = max(a, 1); armed = True
    while i < 386 and len(out) < maxn:
        if not armed:
            if abs(C[i] - p) >= 10: armed = True
            i += 1; continue
        if L[i] <= p + half and H[i] >= p - half:
            side = 1 if C[i - 1] > p + half else -1 if C[i - 1] < p - half else 0
            if side: out.append((i, side)); armed = False
        i += 1
    return out
def outcome(C, H, L, p, i, side, half=2.5):
    res = []
    for X in (15.0, 30.0):
        ok = 0
        for j in range(i, min(i + 60, 390)):
            if side == 1 and C[j] < p - half - 10 or side == -1 and C[j] > p + half + 10: break
            if side == 1 and H[j] >= p + half + X or side == -1 and L[j] <= p - half - X: ok = 1; break
        res.append(ok)
    seg = slice(i, min(i + 10, 390))
    tick = int(L[seg].min() <= L.min() + 2.5) if side == 1 else int(H[seg].max() >= H.max() - 2.5)
    r = NM.sim(C, H, L, np.full(390, p), half, i, "reject")
    return res[0], res[1], tick, (r[0] if r else np.nan)
t0 = time.time(); rows = []; gx = {}
for n in range(11, len(NM.DAYS)):
    d = NM.DAYS[n]
    if d not in NYL: continue
    z = NYL[d]; g, flip = gex_info(d, z["r"]); gx[d] = g
    C, H, L, AM = amt_levels(n); op = C[0] if False else NM.V.D[d]["close"][0]   # 9:30 bar close used as open proxy known at 9:31
    op = float(z["open"]); pc = float(NM.V.D[NM.DAYS[n - 1]]["close"][-1]); em = z["em_pts"]
    if not em: continue
    nyl = [(c, h) for c, h, _ in z["ndx"] + z["q5"]]
    bands = [pc + em * s for s in (-1, -0.5, 0.5, 1)]
    sets = {"AMT": [p for lv in AM.values() for p in lv], "EM bands": bands}
    for nm, lv in sets.items():
        for p0 in lv:
            for k, off in enumerate(OFFS):
                p = p0 + off
                near_band = any(abs(p - b) <= 15 for b in bands)
                no_nyl = not any(abs(p - c) <= h + 2.5 for c, h in nyl)
                for i, side in touches(C, H, L, p):
                    move = (C[i - 1] - op)                      # + = market is up from the open
                    fades = (side == -1 and move > 0) or (side == 1 and move < 0)   # touched from below while up = fading the rally
                    st = abs(move) / em if fades else 0.0
                    abovef = None if flip is None else C[i - 1] > flip
                    o = outcome(C, H, L, p, i, side)
                    rows.append((d, nm, k, st, near_band, abovef, g, no_nyl) + o)
print("rows", len(rows), "secs", round(time.time() - t0))
pickle.dump(rows, open("opt_amt_rows.pkl", "wb"))
des_g = [v for d, v in gx.items() if v is not None and d < HOLD]; q1, q2 = np.quantile(des_g, [1 / 3, 2 / 3])
F = {"F0 every touch": lambda r: True,
     "F1 stretched 50%+ EM": lambda r: r[3] >= 0.5, "F2 stretched 75%+ EM": lambda r: r[3] >= 0.75,
     "F3 near an EM band": lambda r: r[4],
     "F4 above gamma flip": lambda r: r[5] is not None and bool(r[5]), "F5 below gamma flip": lambda r: r[5] is not None and not bool(r[5]),
     "F6 positive-GEX day": lambda r: r[6] is not None and r[6] > q2, "F7 negative-GEX day": lambda r: r[6] is not None and r[6] <= q1,
     "F8 no NYL zone on it (not fresh)": lambda r: r[7],
     "F9 stretched + above flip": lambda r: r[3] >= 0.5 and r[5] is not None and bool(r[5]), "F10 stretched + no NYL": lambda r: r[3] >= 0.5 and r[7]}
METR = {"R": 11, "turn15": 8, "turn30": 9, "tick": 10}
def stats(R):
    """R rows of one level set + filter. Returns real mean, random mean per metric and per-day arrays for bootstrap."""
    byd = {}
    for r in R:
        e = byd.setdefault(r[0], np.zeros((2, 4, 2)))       # real/random x metric x (sum, n)
        j = 0 if r[2] == 0 else 1
        for m, (nm, c) in enumerate(METR.items()):
            v = r[c]
            if not np.isnan(v): e[j, m, 0] += v; e[j, m, 1] += 1
    return byd
def edge(arrs):
    s = np.sum(arrs, 0); real = s[0, :, 0] / np.maximum(s[0, :, 1], 1); rnd = s[1, :, 0] / np.maximum(s[1, :, 1], 1)
    return real, rnd, s[0, :, 1], s[1, :, 1] / 10
b = np.random.default_rng(11); out = {}
print(f"{'set | filter':44} {'touches':>7} {'R real/rand':>14} {'turn15':>12} {'turn30':>12} {'tick%':>11} | R edge CI | design / holdout edge: R, turn15, tick")
for setn in ("AMT", "EM bands"):
    for fn, f in F.items():
        if setn == "EM bands" and fn != "F0 every touch": continue
        R = [r for r in rows if r[1] == setn and f(r)]
        byd = stats(R); days = sorted(byd); A_ = np.array([byd[d] for d in days]); hold = np.array([d >= HOLD for d in days])
        if len(days) < 20: continue
        real, rnd, nr, nn = edge(A_)
        bs = []
        for _ in range(400):
            rr, rd, _, _ = edge(A_[b.integers(0, len(A_), len(A_))]); bs.append(rr - rd)
        bs = np.array(bs); ci = np.percentile(bs, [5, 95], axis=0)
        de = edge(A_[~hold]); ho = edge(A_[hold])
        bsd = []
        Ad = A_[~hold]
        for _ in range(400):
            rr, rd, _, _ = edge(Ad[b.integers(0, len(Ad), len(Ad))]); bsd.append(rr - rd)
        cid = np.percentile(np.array(bsd), [5, 95], axis=0)
        dE = de[0] - de[1]; hE = ho[0] - ho[1]
        passed = {m: bool(dE[j] > 0 and cid[0][j] > 0 and hE[j] > 0) for j, m in enumerate(METR)}
        key = f"{setn} | {fn}"
        out[key] = dict(touches=int(nr[0]), real={m: round(float(real[j]), 3) for j, m in enumerate(METR)}, random={m: round(float(rnd[j]), 3) for j, m in enumerate(METR)},
                        ci_edge={m: [round(float(ci[0][j]), 3), round(float(ci[1][j]), 3)] for j, m in enumerate(METR)},
                        design_edge={m: round(float(dE[j]), 3) for j, m in enumerate(METR)}, holdout_edge={m: round(float(hE[j]), 3) for j, m in enumerate(METR)},
                        design_n=int(de[2][0]), holdout_n=int(ho[2][0]), passed=passed)
        o = out[key]
        print(f"{key:44} {o['touches']:7} {real[0]:+.3f}/{rnd[0]:+.3f} {100*real[1]:5.1f}/{100*rnd[1]:4.1f}% {100*real[2]:5.1f}/{100*rnd[2]:4.1f}% {100*real[3]:4.1f}/{100*rnd[3]:4.1f}% | {o['ci_edge']['R']} | "
              f"R {dE[0]:+.3f}/{hE[0]:+.3f} t15 {100*dE[1]:+.1f}/{100*hE[1]:+.1f} tick {100*dE[3]:+.1f}/{100*hE[3]:+.1f} {'PASS:'+','.join(m for m,v in passed.items() if v) if any(passed.values()) else ''}")
json.dump(out, open("opt_amt_results.json", "w"), indent=1, default=float)
