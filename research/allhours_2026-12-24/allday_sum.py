import numpy as np, pickle, json, datetime as dt, sys, collections
S = np.load("series.npz"); T = S["T"]; EP = dt.datetime(2020, 1, 1)
trades = pickle.load(open(sys.argv[1] if len(sys.argv) > 1 else "allday_trades.pkl", "rb"))
def tday(i): return (EP + dt.timedelta(minutes=int(T[i]) + 360)).date().isoformat()
def session(i):
    m = int(T[i] % 1440)
    return "Asia 18:00-02:00" if (m >= 1080 or m < 120) else "London 02:00-08:00" if m < 480 else "Pre-NY 08:00-09:30" if m < 570 else \
           "NY AM 09:30-12:00" if m < 720 else "NY PM 12:00-16:00" if m < 960 else "After 16:00-17:00"
rows = [(k, s, tday(i), session(i), R, p) for k, s, i, R, p in trades]
alldays = sorted({r[2] for r in rows}); HOLD = "2026-01-01"
b = np.random.default_rng(2)
def stats(sel):
    R = [r for r in rows if sel(r)]
    days = sorted({r[2] for r in R} | set(alldays)); di = {d: i for i, d in enumerate(days)}; nd = len(days)
    A = np.zeros((nd, 6))   # real R sum, real n, real pts, random R sum, random n, random pts (per shift avg)
    for k, s, d, ss, Rv, p in R:
        j = di[d]
        if k == 0: A[j, 0] += Rv; A[j, 1] += 1; A[j, 2] += p
        else: A[j, 3] += Rv / 10; A[j, 4] += 0.1; A[j, 5] += p / 10
    f = lambda X: (X[:, 0].sum() / max(X[:, 1].sum(), 1), X[:, 3].sum() / max(X[:, 4].sum(), 1e-9))
    m, mr = f(A); bs = [np.subtract(*f(A[b.integers(0, nd, nd)])) for _ in range(500)]
    wins = sum(1 for r in R if r[0] == 0 and r[4] > 0)
    pnl = A[:, 2] * 20; eq = np.cumsum(pnl)
    return dict(trades=int(A[:, 1].sum()), per_day=round(A[:, 1].mean(), 2), win=round(100 * wins / max(A[:, 1].sum(), 1), 1),
                meanR=round(m, 3), randomR=round(mr, 3), edge=round(m - mr, 3), ci=[round(np.percentile(bs, 5), 3), round(np.percentile(bs, 95), 3)],
                usd_trade=round(A[:, 2].sum() * 20 / max(A[:, 1].sum(), 1), 1), usd_day=round(pnl.mean(), 1), max_dd=round(float((np.maximum.accumulate(eq) - eq).max()), 0))
out = {}
SESS = ["Asia 18:00-02:00", "London 02:00-08:00", "Pre-NY 08:00-09:30", "NY AM 09:30-12:00", "NY PM 12:00-16:00", "After 16:00-17:00"]
for setup in sorted({r[1] for r in rows}) + ["BOTH"]:
    ok = (lambda r: True) if setup == "BOTH" else (lambda r, s=setup: r[1] == s)
    o = {"all hours": stats(ok), "design (2024-25)": stats(lambda r: ok(r) and r[2] < HOLD), "holdout (2026)": stats(lambda r: ok(r) and r[2] >= HOLD)}
    for ss in SESS: o[ss] = stats(lambda r, ss=ss: ok(r) and r[3] == ss)
    out[setup] = o
    print(f"\n## {setup}")
    for k, v in o.items(): print(f"  {k:22} n {v['trades']:5} ({v['per_day']}/day) win {v['win']}% {v['meanR']:+.3f}R vs random {v['randomR']:+.3f} edge {v['edge']:+.3f} {v['ci']} ${v['usd_trade']}/trade ${v['usd_day']}/day maxDD ${v['max_dd']}")
json.dump(dict(days=len(alldays), period=[alldays[0], alldays[-1]], results=out), open(sys.argv[2] if len(sys.argv) > 2 else "allday_results.json", "w"), indent=1, default=float)
