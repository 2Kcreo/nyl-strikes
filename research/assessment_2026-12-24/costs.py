import numpy as np, assess as A, json
res = {}
for slip_in, slip_st, comm, lab in ((0, 0, 0, "no costs"), (0.25, 0.25, 0.25, "1 tick + comm"), (0.5, 0.5, 0.25, "2 ticks + comm (main test)"), (1.0, 1.0, 0.25, "4 ticks + comm")):
    A.SLIP_IN, A.SLIP_STOP, A.COMM = slip_in, slip_st, comm
    for v in ("NDX + QQQ layer 5 (Main options levels)", "Control: prior RTH high/low"):
        Rs, Ps, risks = [], [], []
        for k in A.KEYS:
            d = A.DAYS[k]; Zs = A.SETS(d)[v]
            for r_, p in A.trades(d, Zs, "reject", 2.0): Rs.append(r_); Ps.append(p)
        Rs = np.array(Rs); res[f"{v} | {lab}"] = dict(n=len(Rs), meanR=round(Rs.mean(), 3), usd=round(np.mean(Ps) * 20, 1), win=round(100 * (Rs > 0).mean(), 1))
        print(v[:40], lab, res[f"{v} | {lab}"], flush=True)
json.dump(res, open("costs_results.json", "w"), indent=1)
