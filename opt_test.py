"""Level optimisation: which zone sets catch the day's turns better than the SAME zones moved elsewhere?

For each day and each candidate zone set (centre, half-width) in QQQ price:
  capture   = share of turns (zigzag swing highs/lows, 15 and 30 NQ pts) that land inside a zone
  precision = turns inside zones / times price ENTERS a zone (controls for how often zones get touched)
Baseline: the same set shifted +/- 15..60 NQ pts (20 shifts). Lift > 1 = location matters.
Lift CIs: bootstrap over days (90%). u = 10 NQ pts = QQQ x 0.00037.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from stack_test import walls, stacks

R = Path("research")
rng = np.random.default_rng(5)
SH = np.array([s * (1 if rng.random() < .5 else -1) for s in rng.uniform(1.5, 6.0, 20)])   # shifts in u


def zigzag(px, th):
    piv = []; hi = lo = px[0]; hi_i = lo_i = 0; d = 0
    for i, p in enumerate(px):
        if p > hi: hi, hi_i = p, i
        if p < lo: lo, lo_i = p, i
        if d >= 0 and hi - p >= th: piv.append((hi_i, hi, 1)); d = -1; lo, lo_i = p, i; hi, hi_i = p, i
        elif d <= 0 and p - lo >= th: piv.append((lo_i, lo, -1)); d = 1; hi, hi_i = p, i; lo, lo_i = p, i
    return [x for x in piv if x[0] >= 5]


# ---------------- load days
D = []
prev = None
for f in sorted((R / "ivlong").glob("20*.json")):
    j = json.loads(f.read_text()); nf = R / "ivlong_ndx" / f.name
    px = pd.Series([np.nan if x is None else x for x in j["path"]]).ffill().bfill().to_numpy()
    if np.isnan(px).all(): prev = None; continue
    S = j["S"]; u = S * 0.00037
    rec = dict(day=j["day"], S=S, u=u, px=px, em=j.get("em") or 0, prevC=j.get("prevC") or S,
               nyl=[(float(k), d, nt) for k, d, nt in j["nyl"]],
               cand=pd.DataFrame(j["cand"], columns=j["cand_cols"]), t15=zigzag(px, 1.5 * u), t30=zigzag(px, 3 * u),
               prev=prev)
    rec["wq"] = walls(j["cand"], j["cand_cols"], S, j["pc_all"])
    if nf.exists():
        n = json.loads(nf.read_text()); conv = S / n["S_ndx"]
        rec["wn"] = [(k * conv, s, sc, l) for k, s, sc, l in walls(n["cand"], n["cand_cols"], n["S_ndx"], n["pc_all"])]
    else: rec["wn"] = []
    D.append(rec)
    prev = dict(px=px, t15=rec["t15"])
print("days", len(D), D[0]["day"], D[-1]["day"], flush=True)


# ---------------- scoring
def day_score(d, Z, turns):
    """Z: array (n,2) centre, half. Returns caught, entries for offsets 0 and each shift."""
    if len(Z) == 0: return np.zeros(1 + len(SH)), np.zeros(1 + len(SH))
    px = d["px"][5:]; u = d["u"]
    T = np.array([p for _, p, _ in turns]) if turns else np.zeros(0)
    cs, es = [], []
    for off in np.concatenate([[0.0], SH * u]):
        c = Z[:, 0] + off; h = Z[:, 1]
        inz = np.abs(px[:, None] - c[None, :]) <= h[None, :]
        ent = int((inz[1:] & ~inz[:-1]).sum() + inz[0].sum())
        cau = int((np.abs(T[:, None] - c[None, :]) <= h[None, :]).any(axis=1).sum()) if len(T) else 0
        cs.append(cau); es.append(ent)
    return np.array(cs, float), np.array(es, float)


def evaluate(name, fn, turns_key="t15"):
    rows = []
    for d in D:
        Z = fn(d)
        Z = np.array(Z, float).reshape(-1, 2) if len(Z) else np.zeros((0, 2))
        c, e = day_score(d, Z, d[turns_key])
        lo, hi = d["px"].min(), d["px"].max()
        inplay = int(((Z[:, 0] >= lo - 2 * d["u"]) & (Z[:, 0] <= hi + 2 * d["u"])).sum()) if len(Z) else 0
        rows.append((len(d[turns_key]), c[0], c[1:].mean(), e[0], e[1:].mean(), inplay))
    A = np.array(rows)
    def stats(A):
        cap, caps = A[:, 1].sum() / A[:, 0].sum(), A[:, 2].sum() / A[:, 0].sum()
        prec = A[:, 1].sum() / max(1, A[:, 3].sum()); precs = A[:, 2].sum() / max(1, A[:, 4].sum())
        return cap, caps, prec, precs
    cap, caps, prec, precs = stats(A)
    bl = []; bp = []
    for _ in range(400):
        B = A[rng.integers(0, len(A), len(A))]
        a, b, c_, d_ = stats(B); bl.append(a / b if b else np.nan); bp.append(c_ / d_ if d_ else np.nan)
    half = len(A) // 2
    l1 = stats(A[:half]); l2 = stats(A[half:])
    out = dict(set=name, turns=turns_key, zones_in_play=round(A[:, 5].mean(), 1),
               capture=round(100 * cap, 1), capture_shifted=round(100 * caps, 1), cap_lift=round(cap / caps, 3) if caps else None,
               cap_lift_ci=[round(np.nanpercentile(bl, 5), 3), round(np.nanpercentile(bl, 95), 3)],
               precision=round(100 * prec, 2), precision_shifted=round(100 * precs, 2),
               prec_lift=round(prec / precs, 3) if precs else None,
               prec_lift_ci=[round(np.nanpercentile(bp, 5), 3), round(np.nanpercentile(bp, 95), 3)],
               prec_lift_y1=round(l1[2] / l1[3], 3) if l1[3] else None, prec_lift_y2=round(l2[2] / l2[3], 3) if l2[3] else None)
    print(json.dumps(out), flush=True)
    return out


# ---------------- zone builders (half widths in u: 0.5 = 5 NQ pts)
def items(d, L=20, W=20):
    it = [(k, "N", nt, dens, 9) for k, dens, nt in d["nyl"] if dens <= L]
    it += [(k, "Q", sc, l, s) for k, s, sc, l in d["wq"] if l <= W]
    it += [(k, "X", sc, l, s) for k, s, sc, l in d["wn"] if l <= W]
    return it


def groups(d, tol=5.0):
    return stacks(items(d), tol * d["u"] / 10)


def Zs(d, cs, half=0.5): return [(c, half * d["u"]) for c in cs]


def gsel(pred, half_st=0.5, half_sg=0.25):
    def fn(d):
        out = []
        for g in groups(d):
            if pred(g):
                out.append((float(np.mean([x[0] for x in g])), (half_st if len(g) >= 2 else half_sg) * d["u"]))
        return out
    return fn


def topk(col, k, side=None, key=None):
    def fn(d):
        c = d["cand"].copy()
        if side == "up": c = c[c.k >= d["S"]]
        if side == "dn": c = c[c.k <= d["S"]]
        v = c.eval(key) if key else c[col]
        c = c.assign(v=v).sort_values("v", ascending=False).head(k)
        return Zs(d, c.k.tolist())
    return fn


def blocks(col_expr, k, w=3):
    def fn(d):
        c = d["cand"].sort_values("k").reset_index(drop=True)
        v = c.eval(col_expr).to_numpy(); ks = c.k.to_numpy()
        if len(v) < w: return []
        s = np.convolve(v, np.ones(w), "valid"); used = np.zeros(len(s), bool); out = []
        for i in np.argsort(-s):
            if len(out) >= k: break
            if used[max(0, i - w + 1):i + w].any(): continue
            used[i] = True
            lo, hi = ks[i], ks[i + w - 1]
            out.append(((lo + hi) / 2, (hi - lo) / 2 + 0.5 * d["u"]))
        return out
    return fn


types = lambda g: frozenset(x[1] for x in g)
res = []
T = sys.argv[1] if len(sys.argv) > 1 else "t15"
# 0. current setup
res.append(evaluate("ALL 20/20 (stacks+singles)", gsel(lambda g: True), T))
res.append(evaluate("Stacks only", gsel(lambda g: len(g) >= 2), T))
res.append(evaluate("Singles only", gsel(lambda g: len(g) == 1), T))
# 1. composition
for name, want in [("NYL+QQQ IVW", {"N", "Q"}), ("NYL+NDX IVW", {"N", "X"}), ("QQQ IVW+NDX IVW", {"Q", "X"}), ("NYL+QQQ+NDX", {"N", "Q", "X"})]:
    res.append(evaluate("Stack has " + name, gsel(lambda g, want=want: len(g) >= 2 and want <= types(g)), T))
res.append(evaluate("Single NYL only", gsel(lambda g: len(g) == 1 and g[0][1] == "N"), T))
res.append(evaluate("Single QQQ IVW only", gsel(lambda g: len(g) == 1 and g[0][1] == "Q"), T))
res.append(evaluate("Single NDX IVW only", gsel(lambda g: len(g) == 1 and g[0][1] == "X"), T))
# 2. ranking inside the lists
for L in (5, 8, 12, 20):
    res.append(evaluate(f"NYL layer L{L} only", lambda d, L=L: Zs(d, [k for k, dens, nt in d["nyl"] if dens == L], 0.25), T))
for n in (2, 3):
    res.append(evaluate(f"NYL with {n}+ tags", lambda d, n=n: Zs(d, [k for k, dens, nt in d["nyl"] if nt >= n], 0.25), T))
for K in (3, 5):
    res.append(evaluate(f"Top {K} QQQ IV walls by score", lambda d, K=K: Zs(d, [k for k, s, sc, l in sorted(d["wq"], key=lambda x: -x[2])[:K]], 0.25), T))
res.append(evaluate("QQQ IV walls layer 5 only", lambda d: Zs(d, [k for k, s, sc, l in d["wq"] if l <= 5], 0.25), T))
# 3. raw options data, top strikes
for K in (3, 5):
    res.append(evaluate(f"Top {K} total OI strikes", topk(None, K, key="oi_call + oi_put"), T))
    res.append(evaluate(f"Top {K} |GEX| strikes", topk(None, K, key="abs(gex)"), T))
    res.append(evaluate(f"Top {K} near-term GEX strikes", topk(None, K, key="abs(gex_cov_near)"), T))
res.append(evaluate("Top 2 call-OI above + top 2 put-OI below", lambda d: topk("oi_call", 2, "up")(d) + topk("oi_put", 2, "dn")(d), T))
res.append(evaluate("Top 3 'rich' strikes", topk("rich", 3), T))
res.append(evaluate("Top 3 curvature strikes", topk(None, 3, key="abs(curv)"), T))
# 4. concentrated blocks
for K in (2, 3):
    for w in (3, 5):
        res.append(evaluate(f"Top {K} OI blocks ({w} strikes)", blocks("oi_call + oi_put", K, w), T))
        res.append(evaluate(f"Top {K} |GEX| blocks ({w} strikes)", blocks("abs(gex)", K, w), T))
# 5. distance from the open
res.append(evaluate("ALL inside 1 EM of open", lambda d: [z for z in gsel(lambda g: True)(d) if abs(z[0] - d["S"]) <= d["em"]], T))
res.append(evaluate("ALL outside 1 EM of open", lambda d: [z for z in gsel(lambda g: True)(d) if abs(z[0] - d["S"]) > d["em"]], T))
# 6. benchmarks
res.append(evaluate("Prior close", lambda d: Zs(d, [d["prevC"]]), T))
res.append(evaluate("Open +/- 1 EM", lambda d: Zs(d, [d["S"] + d["em"], d["S"] - d["em"]]), T))
res.append(evaluate("Open +/- 0.5 EM", lambda d: Zs(d, [d["S"] + d["em"] / 2, d["S"] - d["em"] / 2]), T))
res.append(evaluate("Yesterday high/low", lambda d: Zs(d, [d["prev"]["px"].max(), d["prev"]["px"].min()]) if d["prev"] else [], T))
res.append(evaluate("Yesterday's 15-pt turns", lambda d: Zs(d, [p for _, p, _ in d["prev"]["t15"]]) if d["prev"] else [], T))
res.append(evaluate("QQQ $5 round numbers", lambda d: Zs(d, list(np.arange(np.floor(d["S"] / 5) * 5 - 20, d["S"] + 25, 5.0)), 0.25), T))
pd.DataFrame(res).to_csv(f"research/opt_test_{T}.csv", index=False)
