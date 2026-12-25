import numpy as np, pickle, json, datetime as dt
S = np.load("series.npz"); T = S["T"]; EP = dt.datetime(2020, 1, 1)
tr = pickle.load(open("allday_all_trades.pkl", "rb"))
fam = np.array([t[0] for t in tr]); rule = np.array([t[1] for t in tr]); k = np.array([t[2] for t in tr])
bar = np.array([t[3] for t in tr]); R = np.array([t[4] for t in tr]); P = np.array([t[5] for t in tr])
tday = ((T[bar] + 360) // 1440).astype(int)          # Globex day number
m = (T[bar] % 1440).astype(int)
sess = np.where((m >= 1080) | (m < 120), 0, np.where(m < 480, 1, np.where(m < 570, 2, np.where(m < 720, 3, np.where(m < 960, 4, 5)))))
SN = ["Asia 18-02", "London 02-08", "Pre-NY 08-09:30", "NY AM 09:30-12", "NY PM 12-16", "After 16-17"]
hold_day = (dt.datetime(2026, 1, 1) - EP).days
days = np.unique(tday); di = np.searchsorted(days, tday); nd = len(days)
b = np.random.default_rng(5)
def st(mask):
    real = mask & (k == 0); rnd = mask & (k > 0)
    rr = np.bincount(di[real], R[real], nd); rn = np.bincount(di[real], minlength=nd).astype(float); rp = np.bincount(di[real], P[real], nd)
    sr = np.bincount(di[rnd], R[rnd], nd) / 10; sn = np.bincount(di[rnd], minlength=nd) / 10
    if rn.sum() == 0: return None
    f = lambda ix: (rr[ix].sum() / max(rn[ix].sum(), 1), sr[ix].sum() / max(sn[ix].sum(), 1e-9))
    mr, ms = f(np.arange(nd)); bs = [np.subtract(*f(b.integers(0, nd, nd))) for _ in range(300)]
    return dict(n=int(rn.sum()), per_day=round(rn.sum() / nd, 2), win=round(100 * (R[real] > 0).mean(), 1), meanR=round(mr, 3),
                randomR=round(ms, 3), edge=round(mr - ms, 3), ci=[round(np.percentile(bs, 5), 3), round(np.percentile(bs, 95), 3)],
                usd_day=round(rp.sum() * 20 / nd, 1))
res = {}
for f_ in np.unique(fam):
    for ru in ("reject", "reclaim"):
        base = (fam == f_) & (rule == ru)
        o = {"all": st(base), "design": st(base & (tday < hold_day)), "holdout": st(base & (tday >= hold_day))}
        for s_ in range(6): o[SN[s_]] = st(base & (sess == s_))
        res[f"{f_} | {ru}"] = o
json.dump(res, open("allday_all_results.json", "w"), indent=1, default=float)
rows = sorted(res.items(), key=lambda kv: -(kv[1]["all"]["edge"] if kv[1]["all"] else -9))
print(f"{'family | rule':40} {'n/day':>6} {'win':>5} {'avgR':>7} {'rand':>7} {'edge':>7} {'90% range':>16} {'$/day':>8} | design edge / holdout edge | best session")
for nm, o in rows:
    a = o["all"]
    if not a: continue
    best = max(SN, key=lambda s_: (o[s_]["meanR"] if o[s_] and o[s_]["n"] >= 150 else -9))
    bo = o[best] or {"meanR": float("nan"), "edge": float("nan"), "n": 0, "usd_day": 0}
    de = o["design"]["edge"] if o["design"] else float("nan"); he = o["holdout"]["edge"] if o["holdout"] else float("nan")
    print(f"{nm:40} {a['per_day']:6} {a['win']:5} {a['meanR']:+7.3f} {a['randomR']:+7.3f} {a['edge']:+7.3f} {str(a['ci']):>16} {a['usd_day']:8} | {de:+.3f} / {he:+.3f} | {best}: {bo['meanR']:+.3f}R edge {bo['edge']:+.3f} n {bo['n']} ${bo['usd_day']}/day")

# ---- by hour of day (ET), all families pooled and per family, rejection and reclaim
hr = (m // 60).astype(int)
order = list(range(18, 24)) + list(range(0, 17))
byhour = {}
for ru in ("reject", "reclaim"):
    byhour[ru] = {}
    print(f"\n== all families pooled, {ru}, by hour (ET)")
    for h in order:
        base = (rule == ru) & (hr == h)
        a = st(base); d_ = st(base & (tday < hold_day)); ho = st(base & (tday >= hold_day))
        if not a: continue
        byhour[ru][h] = {"all": a, "design": d_, "holdout": ho}
        print(f"  {h:02d}:00  n {a['n']:6} win {a['win']:5} {a['meanR']:+.3f}R vs random {a['randomR']:+.3f} edge {a['edge']:+.3f} {a['ci']}  design {d_['edge'] if d_ else float('nan'):+.3f} / holdout {ho['edge'] if ho else float('nan'):+.3f}")
# per family: best 3 hours by edge (n >= 150), with design / holdout
fh = {}
for f_ in np.unique(fam):
    for ru in ("reject", "reclaim"):
        L = []
        for h in order:
            base = (fam == f_) & (rule == ru) & (hr == h)
            if (base & (k == 0)).sum() < 150: continue
            a = st(base); d_ = st(base & (tday < hold_day)); ho = st(base & (tday >= hold_day))
            L.append((h, a, d_, ho))
        fh[f"{f_} | {ru}"] = [(h, a, d_, ho) for h, a, d_, ho in L]
json.dump({"by_hour_pooled": byhour, "by_hour_family": {k_: [[h, a, d_, ho] for h, a, d_, ho in v] for k_, v in fh.items()}}, open("allday_hours.json", "w"), indent=1, default=float)
print("\n== hours where the edge was positive in BOTH 2024-25 and 2026 (n >= 150, per family and rule), best first")
cands = []
for nm, L in fh.items():
    for h, a, d_, ho in L:
        if d_ and ho and d_["edge"] > 0 and ho["edge"] > 0: cands.append((min(d_["edge"], ho["edge"]), nm, h, a, d_, ho))
cands.sort(reverse=True)
print("  combos tested:", sum(len(v) for v in fh.values()), " passing both halves:", len(cands))
for x in cands[:15]:
    _, nm, h, a, d_, ho = x
    print(f"  {nm:38} {h:02d}:00  n {a['n']:5} {a['meanR']:+.3f}R  edge {a['edge']:+.3f} {a['ci']}  design {d_['edge']:+.3f} / holdout {ho['edge']:+.3f}  ${a['usd_day']}/day")
