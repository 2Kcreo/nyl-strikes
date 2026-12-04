"""Which Stacked settings catch the day's real turns with the fewest zones? (2 years, QQQ minute paths)

Turns: zigzag swing highs/lows on the 9:30-16:00 path that reversed at least 15 NQ pts (minor) or 30 NQ pts (major).
A turn is "caught" if it lands inside a zone: stacks +/- 5 NQ pts, singles +/- 2.5 (Creo's settings), or the
tested zone size. Baseline: the SAME levels shifted 15-60 NQ pts up or down (same count, same spacing, wrong
place), 20 shifts per day. Lift = caught by real levels / caught by shifted levels. 1.00 = no better than chance.
Levels: QQQ NYL strikes (dens <= per-layer), QQQ + NDX IV walls (layer <= per-side). NDX NYL strikes are not in
the research archive, so they are left out here.
u = 10 NQ pts = QQQ price x 0.00037.
"""
import json, itertools
from pathlib import Path
import numpy as np, pandas as pd
from stack_test import walls, stacks

R = Path("research")
rng = np.random.default_rng(11)


def zigzag(px, th):
    """Swing highs/lows that were followed by a reversal of at least th."""
    piv = []; hi = lo = px[0]; hi_i = lo_i = 0; d = 0
    for i, p in enumerate(px):
        if p > hi: hi, hi_i = p, i
        if p < lo: lo, lo_i = p, i
        if d >= 0 and hi - p >= th:                 # top confirmed
            piv.append((hi_i, hi)); d = -1; lo, lo_i = p, i; hi, hi_i = p, i
        elif d <= 0 and p - lo >= th:               # bottom confirmed
            piv.append((lo_i, lo)); d = 1; hi, hi_i = p, i; lo, lo_i = p, i
    return [(i, p) for i, p in piv if i >= 5]          # skip the first 5 minutes


days = []
for f in sorted((R / "ivlong").glob("20*.json")):
    j = json.loads(f.read_text())
    nf = R / "ivlong_ndx" / f.name
    if not nf.exists(): continue
    n = json.loads(nf.read_text())
    px = pd.Series([np.nan if x is None else x for x in j["path"]]).ffill().bfill().to_numpy()
    if np.isnan(px).all(): continue
    S = j["S"]; u = S * 0.00037
    conv = S / n["S_ndx"]
    wq = walls(j["cand"], j["cand_cols"], S, j["pc_all"])
    wn = [(k * conv, s, sc, l) for k, s, sc, l in walls(n["cand"], n["cand_cols"], n["S_ndx"], n["pc_all"])]
    days.append(dict(day=j["day"], u=u, px=px, nyl=[(float(k), d) for k, d, _ in j["nyl"]], wq=wq, wn=wn,
                     t15=zigzag(px, 1.5 * u), t30=zigzag(px, 3.0 * u)))
print("days", len(days))
SHIFTS = [s * (1 if rng.random() < .5 else -1) for s in rng.uniform(1.5, 6.0, 20)]   # in u


def levels(d, L, W, tol, mn):
    items = [(k, "N", 0, dens, 9) for k, dens in d["nyl"] if dens <= L]
    items += [(k, "Q", sc, l, s) for k, s, sc, l in d["wq"] if l <= W]
    items += [(k, "X", sc, l, s) for k, s, sc, l in d["wn"] if l <= W]
    st, sg = [], []
    for g in stacks(items, tol * d["u"] / 10):
        c = float(np.mean([x[0] for x in g]))
        (st if len(g) >= mn else sg).append(c)
    return np.array(st), np.array(sg)


def caught(turns, centers, half):
    if not len(centers) or not turns: return 0
    t = np.array([p for _, p in turns])
    return int((np.abs(t[:, None] - centers[None, :]) <= half).any(axis=1).sum())


def run(L, W, tol, mn, zs, zg, singles):
    rows = []
    for d in days:
        u = d["u"]; st, sg = levels(d, L, W, tol, mn)
        lo, hi = d["px"].min(), d["px"].max()
        near = lambda c: int(((c >= lo - 2 * u) & (c <= hi + 2 * u)).sum())     # zones in play that day
        for name, T in (("t15", d["t15"]), ("t30", d["t30"])):
            def score(off):
                c = caught(T, st + off, zs * u / 10)
                if singles:
                    hit_s = set(i for i, (_, p) in enumerate(T) if len(st) and (np.abs(st + off - p) <= zs * u / 10).any())
                    for i, (_, p) in enumerate(T):
                        if i not in hit_s and len(sg) and (np.abs(sg + off - p) <= zg * u / 10).any(): c += 1
                return c
            real = score(0.0)
            rand = np.mean([score(s * u) for s in SHIFTS])
            rows.append(dict(day=d["day"], t=name, turns=len(T), real=real, rand=rand,
                             zones=near(st) + (near(sg) if singles else 0), stacks=near(st), singles_n=near(sg)))
    df = pd.DataFrame(rows)
    out = {}
    for t in ("t15", "t30"):
        x = df[df.t == t]
        out[t] = dict(caught=round(100 * x.real.sum() / x.turns.sum(), 1), shifted=round(100 * x.rand.sum() / x.turns.sum(), 1),
                      lift=round(x.real.sum() / max(1e-9, x.rand.sum()), 3))
    z = df[df.t == "t15"]
    return dict(L=L, W=W, tol=tol, mn=mn, zs=zs, zg=zg, singles=singles,
                stacks_in_play=round(z.stacks.mean(), 1), singles_in_play=round(z.singles_n.mean(), 1),
                zones_in_play=round(z.zones.mean(), 1),
                **{f"{t}_{k}": v for t in out for k, v in out[t].items()})


res = []
# 1. per-layer / per-side grid at Creo's zones (stacks 5, singles 2.5), with and without singles
for L, W, singles in itertools.product((5, 8, 12, 20), (8, 12, 20), (True, False)):
    res.append(run(L, W, 5.0, 2, 5.0, 2.5, singles)); print(res[-1])
# 2. stack tolerance and min stack at 12/12 and 20/20
for L, W in ((12, 12), (20, 20)):
    for tol, mn in ((3.0, 2), (8.0, 2), (5.0, 3)):
        res.append(run(L, W, tol, mn, 5.0, 2.5, True)); print(res[-1])
# 3. zone sizes at 12/12 and 20/20
for L, W in ((12, 12), (20, 20)):
    for zs, zg in ((3.0, 1.5), (7.5, 3.75)):
        res.append(run(L, W, 5.0, 2, zs, zg, True)); print(res[-1])
pd.DataFrame(res).to_csv("research/settings_test.csv", index=False)
