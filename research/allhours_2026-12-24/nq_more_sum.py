import numpy as np, pickle, json, sys
rows = pickle.load(open(sys.argv[1] if len(sys.argv) > 1 else "nq_more_rows.pkl", "rb"))
day = np.array([r[0] for r in rows]); fam = np.array([r[1] for r in rows]); rule = np.array([r[2] for r in rows])
k = np.array([r[3] for r in rows]); R = np.array([r[4] for r in rows]); P = np.array([r[5] for r in rows])
days = np.unique(day); di = np.searchsorted(days, day); nd = len(days); HOLD = "2026-01-01"
b = np.random.default_rng(8)
def st(mask):
    real = mask & (k == 0); rnd = mask & (k > 0)
    if real.sum() == 0: return None
    rr = np.bincount(di[real], R[real], nd); rn = np.bincount(di[real], minlength=nd).astype(float); rp = np.bincount(di[real], P[real], nd)
    sr = np.bincount(di[rnd], R[rnd], nd) / 10; sn = np.bincount(di[rnd], minlength=nd) / 10
    f = lambda ix: (rr[ix].sum() / max(rn[ix].sum(), 1), sr[ix].sum() / max(sn[ix].sum(), 1e-9))
    m, ms = f(np.arange(nd)); bs = [np.subtract(*f(b.integers(0, nd, nd))) for _ in range(400)]
    return dict(n=int(rn.sum()), per_day=round(rn.sum() / nd, 2), win=round(100 * (R[real] > 0).mean(), 1), meanR=round(m, 3), randomR=round(ms, 3),
                edge=round(m - ms, 3), ci=[round(np.percentile(bs, 5), 3), round(np.percentile(bs, 95), 3)], usd_day=round(rp.sum() * 20 / nd, 1))
res = {}
for f_ in np.unique(fam):
    for ru in np.unique(rule):
        m_ = (fam == f_) & (rule == ru)
        a = st(m_)
        if not a: continue
        res[f"{f_} | {ru}"] = dict(all=a, design=st(m_ & (day < HOLD)), holdout=st(m_ & (day >= HOLD)))
json.dump(dict(days=nd, period=[days[0], days[-1]], results=res), open(sys.argv[2] if len(sys.argv) > 2 else "nq_more_results.json", "w"), indent=1, default=float)
print(f"days {nd} {days[0]} - {days[-1]}")
print(f"{'levels | rule':52} {'n/day':>6} {'win':>5} {'avgR':>7} {'edge':>7} {'90% range':>18} {'$/day':>7} | 2024-25 / 2026 edge")
for nm, o in sorted(res.items(), key=lambda kv: -kv[1]["all"]["edge"]):
    a = o["all"]; de = o["design"]["edge"] if o["design"] else float("nan"); he = o["holdout"]["edge"] if o["holdout"] else float("nan")
    flag = "  <- both periods +" if de > 0 and he > 0 and a["ci"][0] > 0 else ""
    print(f"{nm:52} {a['per_day']:6} {a['win']:5} {a['meanR']:+7.3f} {a['edge']:+7.3f} {str(a['ci']):>18} {a['usd_day']:7} | {de:+.3f} / {he:+.3f}{flag}")
