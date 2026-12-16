"""Do 'live' 0DTE NDX strikes (Vexity interval-map style) hold better than random? 2 years, research only.
Inputs: research/ndx0dte (0DTE NDXP volume per strike per 3 min), research/ivlong (QQQ minute path),
research/ivlong_ndx (NDX price at 9:31, ATM IV), research/ndxnyl (static NYL NDX strikes).
NDX path = QQQ path x (NDX 9:31 / QQQ 9:31). Gamma-weighted volume per strike = BS gamma (ATM IV) x volume x 100 x S^2 x 1%.
At minute t only buckets that ended by t are used (no look-ahead).
Active strikes at t = top 3 by gamma-volume in the last 30 min within 1% of price.
Touch = price enters a +/-5 pt zone from outside. Hold = price bounces 15 pts off its extreme before going 15 pts
through the level. Baseline = the same zones shifted 15-60 pts at the same times."""
import json, math, sys, gzip
from pathlib import Path
import numpy as np, pandas as pd

R = Path("research")
rng = np.random.default_rng(11)
SH = np.array([s * (1 if rng.random() < .5 else -1) for s in rng.uniform(15, 60, 10)])
HALF, MOVE = 5.0, 15.0

def gamma(S, K, T, iv):
    d1 = (np.log(S / K) + 0.5 * iv * iv * T) / (iv * np.sqrt(T))
    return np.exp(-0.5 * d1 * d1) / np.sqrt(2 * np.pi) / (S * iv * np.sqrt(T))

def touches(px, k, t0, t1):
    """Touch events of level k between minutes t0..t1 (entries). Returns list of (t, hold 0/1)."""
    out = []
    for t in range(max(t0, 1), min(t1, len(px))):
        a, b = px[t - 1], px[t]
        if abs(a - k) > HALF and abs(b - k) <= HALF:
            d = 1 if a > k else -1; ext = b; res = None
            for j in range(t, len(px)):
                q = px[j]
                ext = min(ext, q) if d == 1 else max(ext, q)
                if (q - ext) * d >= MOVE: res = 1; break
                if (k - q) * d >= MOVE: res = 0; break
            if res is not None: out.append((t, res))
    return out

rows = []
days = sorted(p.name[:10] for p in (R / "ndx0dte").glob("*.csv.gz"))
for day in days:
    q = R / "ivlong" / f"{day}.json"; n = R / "ivlong_ndx" / f"{day}.json"
    if not q.exists() or not n.exists(): continue
    jq = json.loads(q.read_text()); jn = json.loads(n.read_text())
    path = pd.Series([np.nan if x is None else x for x in jq["path"]]).ffill().bfill().to_numpy()
    px = path * jn["S_ndx"] / jq["S"]; iv = max(jn.get("atm_iv") or 0.2, 0.05)
    v = pd.read_csv(R / "ndx0dte" / f"{day}.csv.gz")
    if v.empty: continue
    B = int(v.b.max()) + 1
    ks = np.sort(v.k.unique())
    gv = np.zeros((B, len(ks))); gn = np.zeros((B, len(ks)))
    ki = np.searchsorted(ks, v.k.to_numpy())
    for b, kk, cv, pv in zip(v.b.to_numpy(), ki, v.cv.to_numpy(), v.pv.to_numpy()):
        m = min(b * 3 + 1, len(px) - 1); S = px[m]; T = max((390 - m) / 390 / 252, 1 / (252 * 390))
        g = gamma(S, ks[kk], T, iv) * 100 * S * S * 0.01
        gv[b, kk] += g * (cv + pv); gn[b, kk] += g * (cv - pv)
    stat = []
    f = R / "ndxnyl" / f"{day}.json"
    if f.exists():
        stat = [float(s["k"]) for s in json.loads(f.read_text())["strikes"]]   # NDX path is built on the same prior-close NDX/QQQ
    # live active strikes, re-picked every 3 minutes
    for b in range(10, B):                    # from 10:00 (needs 30 min of data)
        t0, t1 = b * 3, b * 3 + 3             # buckets < b are complete at minute b*3
        rec = gv[max(0, b - 10):b].sum(0); prev = gv[max(0, b - 20):max(0, b - 10)].sum(0)
        net = gn[max(0, b - 10):b].sum(0); p = px[t0]
        ok = np.abs(ks - p) <= 0.01 * p
        if not ok.any() or rec[ok].max() <= 0: continue
        idx = np.where(ok)[0][np.argsort(-rec[ok])][:3]
        for rank, i in enumerate(idx):
            if rec[i] <= 0: continue
            tags = dict(rank=rank + 1, teal=int(net[i] > 0), building=int(rec[i] > prev[i]),
                        round100=int(ks[i] % 100 == 0), nyl=int(any(abs(ks[i] - s) <= 5 for s in stat)))
            for off_i, off in enumerate(np.concatenate([[0.0], SH])):
                for t, h in touches(px, ks[i] + off, t0, t1):
                    rows.append(dict(day=day, set="live", shifted=int(off_i > 0), hold=h, **tags))
    # static comparisons (same touch rule, all day from 10:00)
    lo, hi = px.min() - 100, px.max() + 100
    sets = {"static NYL NDX": [s for s in stat if lo <= s <= hi],
            "static NDX round 100s": list(np.arange(np.ceil(lo / 100) * 100, hi, 100))}
    for name, lv in sets.items():
        for k in lv:
            for off_i, off in enumerate(np.concatenate([[0.0], SH])):
                for t, h in touches(px, k + off, 30, len(px)):
                    rows.append(dict(day=day, set=name, shifted=int(off_i > 0), hold=h, rank=0, teal=-1, building=-1, round100=-1, nyl=-1))
    print(day, len(rows), flush=True)

df = pd.DataFrame(rows); df.to_csv(R / "ndx0dte_touches.csv.gz", index=False, compression="gzip")

def summ(sub, name):
    r, s = sub[sub.shifted == 0], sub[sub.shifted == 1]
    if len(r) < 30: return None
    days_ = r.day.unique(); bl = []
    gr, gs = r.groupby("day").hold.agg(["sum", "count"]), s.groupby("day").hold.agg(["sum", "count"])
    for _ in range(400):
        pick = rng.choice(days_, len(days_))
        a = gr.reindex(pick).fillna(0).sum(); c = gs.reindex(pick).fillna(0).sum()
        if a["count"] and c["count"]: bl.append(a["sum"] / a["count"] - c["sum"] / c["count"])
    half = sorted(days_)[len(days_) // 2]
    y1 = r[r.day < half].hold.mean() - s[s.day < half].hold.mean(); y2 = r[r.day >= half].hold.mean() - s[s.day >= half].hold.mean()
    out = dict(set=name, touches=len(r), touches_per_day=round(len(r) / max(1, len(days_)), 1), hold=round(100 * r.hold.mean(), 1),
               hold_shifted=round(100 * s.hold.mean(), 1), diff=round(100 * (r.hold.mean() - s.hold.mean()), 1),
               ci=[round(100 * np.percentile(bl, 5), 1), round(100 * np.percentile(bl, 95), 1)], halves=[round(100 * y1, 1), round(100 * y2, 1)])
    print(json.dumps(out)); return out

res = [summ(df[df.set == "live"], "LIVE 0DTE top-3 strikes (all)")]
L = df[df.set == "live"]
for col, lab in (("rank", "rank"), ("teal", "teal (net +) vs red"), ("building", "building vs fading"), ("round100", "round 100"), ("nyl", "also a NYL NDX strike")):
    for v in sorted(L[col].unique()):
        res.append(summ(L[L[col] == v], f"LIVE | {lab} = {v}"))
for name in ("static NYL NDX", "static NDX round 100s"):
    res.append(summ(df[df.set == name], name))
json.dump([r for r in res if r], open(R / "ndx0dte_results.json", "w"), indent=1)
