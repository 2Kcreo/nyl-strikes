"""Current MotiveWave Main (NYL Main + overnight H/L + 3D + 7D nodes, traded as rejections) vs the top-3 combo
(liquidity 1m reclaim + prior RTH high/low rejection + 3-day node rejection). Same days, same costs, same random shifts."""
import pickle, numpy as np, json
import assess as A
rows = pickle.load(open("rows.pkl", "rb")); ob = pickle.load(open("obmsnr_rows.pkl", "rb"))
get = lambda R, var, key: {r["day"]: r[key] for r in R if r["var"] == var}
main = get(rows, "Main full daytime (options + ON H/L + 3D + 7D)", "reject2.0")
prth = get(rows, "Control: prior RTH high/low", "reject2.0")
liq = get(ob, "Liquidity 1m live at 9:30", "reclaim2.0")
n3 = {}
for d in A.KEYS:
    x = A.DAYS[d]; Z = A.vp_zones(x, on=False, n7=False)
    n3[d] = (A.trades(x, Z, "reject", 2.0), [A.trades(x, [(c + o, h) for c, h in Z], "reject", 2.0) for o in A.SHIFTS[:10]])
days = [d for d in A.KEYS if d in liq and d in prth and d in main]
def combo(parts):
    return {d: (sum((p[d][0] for p in parts), []), [sum((p[d][1][k] for p in parts), []) for k in range(10)]) for d in days}
sets = {"Current MotiveWave (Main preset)": {d: main[d] for d in days},
        "Top-3 combined": combo([liq, prth, n3]),
        "  1. Liquidity reclaim": {d: liq[d] for d in days}, "  2. Prior RTH high/low": {d: prth[d] for d in days}, "  3. 3-day nodes": {d: n3[d] for d in days}}
b = np.random.default_rng(1); mid = days[len(days) // 2]
def stats(S, sub=None):
    ds = [d for d in days if sub is None or sub(d)]
    R = np.array([[sum(r for r, _ in S[d][0]), len(S[d][0]), sum(p for _, p in S[d][0]),
                   np.mean([sum(r for r, _ in sh) for sh in S[d][1]]), np.mean([len(sh) for sh in S[d][1]]), np.mean([sum(p for _, p in sh) for sh in S[d][1]])] for d in ds])
    wins = sum(sum(r > 0 for r, _ in S[d][0]) for d in ds)
    f = lambda A_: (A_[:, 0].sum() / max(A_[:, 1].sum(), 1), A_[:, 3].sum() / max(A_[:, 4].sum(), 1e-9))
    m, mr = f(R); bs = [f(R[b.integers(0, len(R), len(R))]) for _ in range(600)]; e = [x - y for x, y in bs]
    pnl_day = R[:, 2] * 20; eq = np.cumsum(pnl_day); dd = float((np.maximum.accumulate(eq) - eq).max())
    return dict(days=len(ds), trades=int(R[:, 1].sum()), trades_per_day=round(R[:, 1].mean(), 2), win=round(100 * wins / max(R[:, 1].sum(), 1), 1),
                meanR=round(m, 3), randomR=round(mr, 3), edgeR=round(m - mr, 3), edge_ci=[round(np.percentile(e, 5), 3), round(np.percentile(e, 95), 3)],
                usd_per_trade=round(R[:, 2].sum() * 20 / max(R[:, 1].sum(), 1), 1), usd_per_day=round(pnl_day.mean(), 1),
                usd_total=round(pnl_day.sum(), 0), random_usd_per_day=round(R[:, 5].mean() * 20, 1), max_dd_usd=round(dd, 0),
                pct_days_green=round(100 * np.mean(pnl_day > 0), 1))
out = {}
for nm, S in sets.items():
    o = stats(S); o["first_half_edge"] = stats(S, lambda d: d < mid)["edgeR"]; o["second_half_edge"] = stats(S, lambda d: d >= mid)["edgeR"]
    o["first_half_usd_day"] = stats(S, lambda d: d < mid)["usd_per_day"]; o["second_half_usd_day"] = stats(S, lambda d: d >= mid)["usd_per_day"]
    out[nm] = o; print(nm, o)
json.dump(dict(period=[days[0], days[-1]], split=mid, results=out), open("compare_combo.json", "w"), indent=1, default=float)
