"""Payoff of the flow triggers: rebuild the same touches (same levels, same random lines, same order) from the
QQQ minute paths, attach exits, and join with research/flow/touches_*.csv.gz features.
Trade: enter at the touch minute's price, stop 15 NQ pts past the LEVEL, targets 15 / 22.5 / 30 / 45 NQ pts from
entry, otherwise exit after 60 min. 1 NQ pt cost per round trip (commission + slippage). Units: u = 10 NQ pts."""
import json, glob, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
from flow_build import levels

R = Path("research")
T = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("research/flow/touches_*.csv.gz"))], ignore_index=True)
days = sorted(T.day.unique())
rng = np.random.default_rng(7)
TG = {"15": 1.5, "22.5": 2.25, "30": 3.0, "45": 4.5}
rows = []
for day in days:
    j = json.loads((R / "ivlong" / f"{day}.json").read_text()); n = json.loads((R / "ivlong_ndx" / f"{day}.json").read_text())
    S = j["S"]; u = S * 0.00037
    px = np.array([np.nan if x is None else x for x in j["path"]], float); px = pd.Series(px).ffill().bfill().to_numpy()
    G = levels(j, n); lo, hi = px.min(), px.max()
    G["Random"] = list(rng.uniform(lo - 0.002 * S, hi + 0.002 * S, 40))
    for g, Ls in G.items():
        for L in set(round(x, 3) for x in Ls):
            start = 1
            for rep in range(2):
                i = None
                for m in range(start, 390):
                    nearp = abs(px[m] - L) <= 0.25 * u or (px[m - 1] - L) * (px[m] - L) < 0
                    if nearp and not abs(px[m - 1] - L) <= 0.25 * u: i = m; break
                if i is None: break
                side = 1 if px[i - 1] > L else -1
                rec = dict(day=day, g=g, rep=rep + 1, side=side, i=i)
                stop = L - side * 1.5 * u
                for name, t in TG.items():
                    tgt = px[i] + side * t * u; res = None
                    for k in range(i + 1, min(i + 61, 390)):
                        if (px[k] - stop) * side <= 0: res = (stop - px[i]) * side; break
                        if (px[k] - tgt) * side >= 0: res = (tgt - px[i]) * side; break
                    if res is None: res = (px[min(i + 60, 389)] - px[i]) * side
                    rec["pts_" + name] = res / u * 10 - 1.0
                rec["risk"] = (px[i] - stop) * side / u * 10
                rows.append(rec)
                start = i + 1
                while start < 390 and abs(px[start] - L) <= 1.0 * u: start += 1
P = pd.DataFrame(rows)
P = P[P.i >= 31].reset_index(drop=True)            # flow_build skipped touches before 10:01
key = ["day", "g", "rep", "side", "i"]
assert len(P) == len(T) and (P[key].astype(str).values == T[key].astype(str).values).all(), (len(P), len(T))
M = pd.concat([T, P.drop(columns=key)], axis=1)
print("touches", len(T), "matched", len(M))
M.to_csv("research/flow/payoff.csv.gz", index=False)
