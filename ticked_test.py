"""Test 'Ticked'-style options levels (call/put walls by rank, vanna, charm, OI walls, max pain, gamma flip,
IV peaks, IV edge, 0DTE vs all-expiry, confluence) the same way as every other level test:
precision = turns inside zones / zone entries, vs the same zones moved 15-60 NQ pts.
Part A: QQQ minute path, 2 years. Part B: Creo's real NQ tape (RTH, and Asia/London with yesterday's levels)."""
import json, sys, os, numpy as np
from pathlib import Path
import opt_lib as L

OG = Path("research/optgreeks")
for d in L.D:
    f = OG / f"{d['day']}.json"; d["og"] = json.loads(f.read_text()) if f.exists() else None
DD = [d for d in L.D if d["og"]]
print("days with greeks", len(DD), flush=True)

def top(rows, col, n, sign=1):
    r = sorted([x for x in rows if sign * x[col] > 0], key=lambda x: -sign * x[col])
    return [x[0] for x in r[:n]]

def toplarge(rows, col, n): return [x[0] for x in sorted(rows, key=lambda x: -x[col])[:n]]

def iv_peaks(og):
    sm = sorted(og["smile"]); S = og["S"]
    if len(sm) < 7: return []
    k = np.array([a for a, _ in sm]); v = np.array([b for _, b in sm]); v = np.convolve(v, np.ones(3) / 3, "same")
    out = []
    for side in (1, -1):
        idx = [i for i in range(1, len(k) - 1) if v[i] > v[i - 1] and v[i] >= v[i + 1] and side * (k[i] - S) > 0]
        if not idx: continue
        i = min(idx, key=lambda i: abs(k[i] - S))
        den = v[i - 1] - 2 * v[i] + v[i + 1]
        off = 0.5 * (v[i - 1] - v[i + 1]) / den if den else 0
        out.append(float(k[i] + off * (k[i + 1] - k[i])))
    return out

def iv_edge(og):
    S = og["S"]; m = og["atm_iv"] * np.sqrt(1 / 252); return [S * (1 + m), S * (1 - m)]

def defs(og):
    """name -> list of QQQ prices"""
    z, a = og["0dte"], og["adte"]; out = {}
    for tag, R in (("0DTE", z), ("ADTE", a)):
        out[f"{tag} CW 1"] = top(R, 1, 1); out[f"{tag} CW 1-3"] = top(R, 1, 3)
        out[f"{tag} PW 1"] = top(R, 1, 1, -1); out[f"{tag} PW 1-3"] = top(R, 1, 3, -1)
        out[f"{tag} +VEX 1 / -VEX 1"] = top(R, 2, 1) + top(R, 2, 1, -1)
        out[f"{tag} +CEX 1 / -CEX 1"] = top(R, 3, 1) + top(R, 3, 1, -1)
        out[f"{tag} call OI 1 / put OI 1"] = toplarge(R, 4, 1) + toplarge(R, 5, 1)
        out[f"{tag} call OI 1-3 / put OI 1-3"] = toplarge(R, 4, 3) + toplarge(R, 5, 3)
    out["Max pain"] = [og["maxpain"]] if og.get("maxpain") else []
    out["Gamma flip"] = og["flip"][:2]
    out["0DTE IV peak hi / lo"] = iv_peaks(og)
    out["IV edge hi / lo (1-day IV range)"] = iv_edge(og)
    return out

COMBO_PARTS = ["0DTE CW 1-3", "0DTE PW 1-3", "ADTE CW 1-3", "ADTE PW 1-3", "0DTE +VEX 1 / -VEX 1", "0DTE +CEX 1 / -CEX 1",
               "ADTE +VEX 1 / -VEX 1", "ADTE +CEX 1 / -CEX 1", "0DTE call OI 1 / put OI 1", "ADTE call OI 1 / put OI 1",
               "Max pain", "Gamma flip", "0DTE IV peak hi / lo", "IV edge hi / lo (1-day IV range)"]

def group(pts, tol):
    """pts: list of (price, type). Chain within tol. Returns list of (centre, n_types)."""
    pts = sorted(pts); out = []; i = 0
    while i < len(pts):
        j = i
        while j + 1 < len(pts) and pts[j + 1][0] - pts[j][0] <= tol: j += 1
        g = pts[i:j + 1]; out.append((float(np.mean([p for p, _ in g])), len({t for _, t in g}))); i = j + 1
    return out

CATS = {"gamma": ["0DTE CW 1-3", "0DTE PW 1-3", "ADTE CW 1-3", "ADTE PW 1-3"],
        "vanna": ["0DTE +VEX 1 / -VEX 1", "ADTE +VEX 1 / -VEX 1"],
        "charm": ["0DTE +CEX 1 / -CEX 1", "ADTE +CEX 1 / -CEX 1"],
        "open interest": ["0DTE call OI 1 / put OI 1", "ADTE call OI 1 / put OI 1"]}

def sets_for(d, u):
    og = d["og"]; D_ = defs(og); S = {}
    for k, v in D_.items(): S[k] = [(c, 0.5 * u if n >= 2 else 0.25 * u) for c, n in group([(p, k) for p in v], 0.5 * u)]
    allp = [(p, k) for k in COMBO_PARTS for p in D_[k]]
    g = group(allp, 0.5 * u)
    S["ALL Ticked-style levels (zones)"] = [(c, 0.5 * u if n >= 2 else 0.25 * u) for c, n in g]
    S["Confluence: 2+ types line up"] = [(c, 0.5 * u) for c, n in g if n >= 2]
    S["Confluence: 3+ types line up"] = [(c, 0.5 * u) for c, n in g if n >= 3]
    S["Single type only (no confluence)"] = [(c, 0.25 * u) for c, n in g if n == 1]
    # gamma / vanna / charm / open interest / IV walls stacking up (counted by category, not by label)
    cp = [(p, cat) for cat, ks in CATS.items() for k in ks for p in D_[k]]
    cp += [(k, "IV wall") for k, sd, sc, l in d.get("wq", []) if l <= 12]
    g5 = group(cp, 0.5 * u)
    S["IV walls (QQQ, layer 12)"] = [(c, 0.25 * u) for c, n in group([(k, "IV wall") for k, sd, sc, l in d.get("wq", []) if l <= 12], 0.5 * u)]
    for m in (2, 3, 4, 5):
        S[f"Gamma/vanna/charm/OI/IV-wall stack: {m}+ of 5 line up"] = [(c, 0.5 * u) for c, n in g5 if n >= m]
    S["Same 5 categories, any (no stacking needed)"] = [(c, 0.5 * u if n >= 2 else 0.25 * u) for c, n in g5]
    return S

def run_qqq():
    L.D[:] = DD
    for d in DD: d["S_"] = sets_for(d, d["u"])
    names = list(DD[0]["S_"].keys()); res = []
    for nm in names:
        for tk in ("t15", "t30"):
            res.append(L.evaluate(nm, lambda d, nm=nm: d["S_"].get(nm, []), tk))
    return res

# ---------- Part B: NQ tape ----------
def run_tape():
    sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
    import vp_test as V
    rows = {}
    bydate = {d["day"]: d for d in DD}
    days = V.DAYS
    for i, day in enumerate(days):
        x = V.D[day]
        for sess, src_day, win in (("NY RTH", day, None), ("Asia (yesterday's levels)", days[i - 1] if i else None, (0, 480)), ("London (yesterday's levels)", days[i - 1] if i else None, (480, 840))):
            d = bydate.get(src_day) if src_day else None
            if d is None or "close" not in x: continue
            y = V.D.get(src_day)
            if y is None or "close" not in y: continue
            r = y["close"][1] / d["S"]                         # NQ / QQQ at 9:31 of the day the levels were made
            px = x["close"] if win is None else x["gclose"][win[0]:win[1]]
            if np.ptp(px) < 10: continue
            u = d["u"]
            S_ = sets_for(d, u)
            tt = {t: V.zigzag(px, t) for t in (15, 30)}
            for nm, Zs in S_.items():
                Zn = [(c * r, h * r) for c, h in Zs]
                if not Zn: continue
                for t in (15, 30):
                    c, e = V.score(px, Zn, tt[t], 5)
                    rows.setdefault((sess, nm, t), []).append((day, c[0], c[1:].mean(), e[0], e[1:].mean()))
    out = []
    for (sess, nm, t), R in rows.items():
        A = np.array([r_[1:] for r_ in R], float); h = len(A) // 2
        lift = lambda A: A[:, 0].sum() / max(1, A[:, 3].sum()) / (A[:, 1].sum() / max(1, A[:, 3].sum())) - 1 if A[:, 1].sum() else np.nan
        # precision lift = (caught/entries) / (caught_shift/entries_shift)
        pl = lambda A: (A[:, 0].sum() / max(1, A[:, 2].sum())) / (A[:, 1].sum() / max(1e-9, A[:, 3].sum())) - 1
        b = np.random.default_rng(3); bs = [pl(A[b.integers(0, len(A), len(A))]) for _ in range(300)]
        out.append(dict(session=sess, set=nm, turns=t, days=len(A), entries_per_day=round(A[:, 2].mean(), 1), lift=round(pl(A), 3),
                        ci=[round(np.nanpercentile(bs, 5), 3), round(np.nanpercentile(bs, 95), 3)], halves=[round(pl(A[:h]), 3), round(pl(A[h:]), 3)]))
    return out

if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else "both"
    res = {}
    if part in ("qqq", "both"): res["qqq_path"] = run_qqq()
    if part in ("tape", "both"): res["nq_tape"] = run_tape()
    json.dump(res, open("research/ticked_results.json", "w"), indent=1)
