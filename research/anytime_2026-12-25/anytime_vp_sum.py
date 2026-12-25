import pickle, numpy as np, json
rows = pickle.load(open("anytime_vp_rows.pkl", "rb")); HOLD = "2026-01-01"; b = np.random.default_rng(3)
def edge(R):
    """R: rows of one cell. per-day sums -> real mean, random mean, edge, CI, design/holdout edges."""
    byd = {}
    for d, _, _, _, k, v in R:
        e = byd.setdefault(d, np.zeros(4)); j = 0 if k == 0 else 2; e[j] += v; e[j + 1] += 1
    if not byd: return None
    days = sorted(byd); M = np.array([byd[d] for d in days]); hold = np.array([d >= HOLD for d in days])
    def f(X):
        s = X.sum(0)
        if s[1] < 1 or s[3] < 1: return np.nan, np.nan
        return s[0] / s[1], s[2] / s[3]
    r, rn = f(M); bs = []
    for _ in range(300):
        a, c = f(M[b.integers(0, len(M), len(M))]); bs.append(a - c)
    de = np.subtract(*f(M[~hold])) if (~hold).sum() else np.nan; ho = np.subtract(*f(M[hold])) if hold.sum() else np.nan
    return dict(n=int(M[:, 1].sum()), real=float(r), rnd=float(rn), edge=float(r - rn), lo=float(np.nanpercentile(bs, 5)), hi=float(np.nanpercentile(bs, 95)), design=float(de), holdout=float(ho))
fams = sorted({r[1] for r in rows}); sess = ["Asia 18-02", "London 02-08", "NY pre 08-0930", "NY AM 0930-12", "NY PM 12-16"]; out = {}
print("=== ALL HOURS TOGETHER ===")
for fn in fams:
    for rule in ("reject", "reclaim", "breakgo", "react"):
        o = edge([r for r in rows if r[1] == fn and r[3] == rule]); out[f"{fn} | ALL | {rule}"] = o
        ok = o and o["design"] > 0 and o["holdout"] > 0 and o["lo"] > 0
        u = 100 if rule == "react" else 1
        print(f"{fn:26} {rule:8} n{o['n']:5} real {u*o['real']:+7.2f} rnd {u*o['rnd']:+7.2f} edge {u*o['edge']:+6.2f} [{u*o['lo']:+.2f},{u*o['hi']:+.2f}] des/hold {u*o['design']:+.2f}/{u*o['holdout']:+.2f} {'PASS' if ok else ''}")
print("=== BY SESSION (cells that are positive after costs or pass) ===")
for fn in fams:
    for sn in sess:
        for rule in ("reject", "reclaim", "breakgo", "react"):
            o = edge([r for r in rows if r[1] == fn and r[2] == sn and r[3] == rule])
            if not o: continue
            out[f"{fn} | {sn} | {rule}"] = o
            ok = o["design"] > 0 and o["holdout"] > 0 and o["lo"] > 0
            u = 100 if rule == "react" else 1
            if ok: print(f"{fn:26} {sn:15} {rule:8} n{o['n']:5} real {u*o['real']:+7.2f} rnd {u*o['rnd']:+7.2f} edge {u*o['edge']:+6.2f} [{u*o['lo']:+.2f},{u*o['hi']:+.2f}] des/hold {u*o['design']:+.2f}/{u*o['holdout']:+.2f} PASS")
cells = [k for k in out if "| ALL |" not in k and out[k]]; p = sum(1 for k in cells if out[k]["design"] > 0 and out[k]["holdout"] > 0 and out[k]["lo"] > 0)
print("session cells", len(cells), "passed", p, "(chance alone ~", round(len(cells) * 0.05 * 0.5, 1), ")")
print("=== SESSION x rule, all families pooled: real R ===")
for sn in sess:
    print(sn, {rule: (round(o["real"], 3), round(o["edge"], 3)) for rule in ("reject", "reclaim", "breakgo") for o in [edge([r for r in rows if r[2] == sn and r[3] == rule])]})
json.dump(out, open("anytime_vp_results.json", "w"), indent=1)
