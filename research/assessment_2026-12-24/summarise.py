import pickle, json, numpy as np, collections, datetime as dt
from assess import DAYS, KEYS, VARS, RULES
rows = pickle.load(open("rows.pkl", "rb"))
b = np.random.default_rng(11)
# ex-ante volatility regime: median RTH range of the previous 10 tape days
rngs = {k: max(DAYS[k]["hi"]) - min(DAYS[k]["lo"]) for k in KEYS}
reg = {}
for i, k in enumerate(KEYS):
    if i < 10: continue
    reg[k] = np.median([rngs[KEYS[j]] for j in range(i - 10, i)])
qs = np.quantile(list(reg.values()), [1 / 3, 2 / 3])
regime = {k: ("low vol" if v <= qs[0] else "mid vol" if v <= qs[1] else "high vol") for k, v in reg.items()}
quarter = lambda k: f"{k[:4]}Q{(int(k[5:7]) - 1) // 3 + 1}"
MID = KEYS[len(KEYS) // 2]

def lv_lift(R, t):
    A = [r[f"lv{t}"] for r in R if r[f"lv{t}"] is not None]
    if not A: return None
    c = np.array([a[0] for a in A]); e = np.array([a[1] for a in A])
    def f(idx):
        cc, ee = c[idx].sum(0), e[idx].sum(0)
        if ee[0] == 0: return np.nan
        p = cc[0] / ee[0]; ps = np.mean(cc[1:] / np.maximum(ee[1:], 1)); return p / ps - 1
    n = len(A); bs = [f(b.integers(0, n, n)) for _ in range(400)]
    return dict(lift=round(f(np.arange(n)), 3), ci=[round(np.nanpercentile(bs, 5), 3), round(np.nanpercentile(bs, 95), 3)], days=n,
                entries_day=round(e[:, 0].mean(), 1))

def tr_stats(R, key):
    real = [(r["day"], x) for r in R for x in r[key][0]]
    shf_day = {}
    for r in R:
        s = [x for sh in r[key][1] for x in sh]; shf_day[r["day"]] = (sum(a for a, _ in s), len(s) / 10.0, sum(p for _, p in s))
    if not real: return dict(n=0)
    days = sorted({r["day"] for r in R}); idx = {d: i for i, d in enumerate(days)}
    rr = np.zeros(len(days)); rn = np.zeros(len(days)); rp = np.zeros(len(days)); sr = np.zeros(len(days)); sn = np.zeros(len(days))
    for d, (Rv, p) in real: rr[idx[d]] += Rv; rn[idx[d]] += 1; rp[idx[d]] += p
    for d, (a, n_, p) in shf_day.items(): sr[idx[d]] += a / 10.0; sn[idx[d]] += n_
    def f(ix):
        m = rr[ix].sum() / max(rn[ix].sum(), 1); ms = sr[ix].sum() / max(sn[ix].sum(), 1e-9); return m, ms, m - ms
    n = len(days); bs = np.array([f(b.integers(0, n, n)) for _ in range(500)])
    m, ms, ed = f(np.arange(n))
    wins = np.mean([x[0] > 0 for _, x in real])
    return dict(n=int(rn.sum()), trades_day=round(rn.sum() / n, 2), win=round(100 * wins, 1), meanR=round(m, 3),
                meanR_ci=[round(np.percentile(bs[:, 0], 5), 3), round(np.percentile(bs[:, 0], 95), 3)],
                usd_per_trade=round(rp.sum() / max(rn.sum(), 1) * 20, 1), randomR=round(ms, 3),
                edgeR=round(ed, 3), edge_ci=[round(np.percentile(bs[:, 2], 5), 3), round(np.percentile(bs[:, 2], 95), 3)])

out = {"period": [KEYS[0], KEYS[-1]], "days": len(KEYS), "split_date": MID, "vol_cut_pts": [round(q, 1) for q in qs], "results": {}}
by = collections.defaultdict(list)
for r in rows: by[r["var"]].append(r)
for v in VARS:
    R = by[v]; o = {}
    for t in (15, 30):
        o[f"level_t{t}"] = lv_lift(R, t)
        o[f"level_t{t}_first_half"] = lv_lift([r for r in R if r["day"] < MID], t)
        o[f"level_t{t}_second_half"] = lv_lift([r for r in R if r["day"] >= MID], t)
    for rule, Rr in RULES:
        k = f"{rule}{Rr}"
        o[k] = tr_stats(R, k)
        o[k + "_first_half"] = tr_stats([r for r in R if r["day"] < MID], k)
        o[k + "_second_half"] = tr_stats([r for r in R if r["day"] >= MID], k)
        o[k + "_by_regime"] = {g: tr_stats([r for r in R if regime.get(r["day"]) == g], k) for g in ("low vol", "mid vol", "high vol")}
        o[k + "_by_quarter"] = {q: tr_stats([r for r in R if quarter(r["day"]) == q], k) for q in sorted({quarter(x) for x in KEYS})}
    out["results"][v] = o
# walk-forward: each quarter, use the variant with the best edge over all earlier quarters (reject 2R), options variants only
cands = VARS[:6]; Q = sorted({quarter(x) for x in KEYS}); wf = []
for qi in range(2, len(Q)):
    prior = [x for x in KEYS if quarter(x) < Q[qi]]
    best = max(cands, key=lambda v: tr_stats([r for r in by[v] if r["day"] in set(prior)], "reject2.0").get("edgeR", -9))
    nxt = tr_stats([r for r in by[best] if quarter(r["day"]) == Q[qi]], "reject2.0")
    fixed = tr_stats([r for r in by["NDX + QQQ layer 5 (Main options levels)"] if quarter(r["day"]) == Q[qi]], "reject2.0")
    wf.append(dict(quarter=Q[qi], picked=best, picked_next=nxt, main_next=fixed))
out["walk_forward"] = wf
json.dump(out, open("assess_results.json", "w"), indent=1)
for v in VARS:
    o = out["results"][v]
    print(f"\n## {v}")
    print("  level t15", o["level_t15"], " t30", o["level_t30"])
    print("  halves t15", o["level_t15_first_half"]["lift"] if o["level_t15_first_half"] else None, o["level_t15_second_half"]["lift"] if o["level_t15_second_half"] else None)
    for rule, Rr in RULES:
        k = f"{rule}{Rr}"; s = o[k]
        print(f"  {k}: {s}")
        print(f"     halves edge {o[k+'_first_half'].get('edgeR')} / {o[k+'_second_half'].get('edgeR')}  regimes " + " ".join(f"{g}:{o[k+'_by_regime'][g].get('edgeR')}" for g in o[k+'_by_regime']))
print("\nwalk-forward"); [print(" ", w["quarter"], w["picked"][:30], w["picked_next"].get("edgeR"), w["picked_next"].get("meanR"), "| Main", w["main_next"].get("edgeR"), w["main_next"].get("meanR"), w["main_next"].get("n")) for w in wf]
