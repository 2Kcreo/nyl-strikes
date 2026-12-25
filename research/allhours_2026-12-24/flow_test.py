"""Options flow (QQQ and NDXP, 0-1 DTE, customer side signed by fill vs mid) on NQ. Design 2024-25, holdout 2026.
F1 direction: does the last 15 min of net customer delta flow predict NQ's next 15 / 30 min?
F2 at levels: when NQ touches a zone (NYL Main, liquidity live at 9:30, prior RTH high/low, VP 3D+7D, overnight
   high/low), does a rejection happen more often when the last 15 min of flow points the bounce way? Compared with the
   same split at random lines, so we can see whether flow helps at levels or just everywhere."""
import numpy as np, pandas as pd, pickle, json, sys
from pathlib import Path
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
FS = Path("/home/claude/nyl-strikes/research/flowseries"); HOLD = "2026-01-01"
NYL = pickle.load(open("days.pkl", "rb")); E = pickle.load(open("engines.pkl", "rb"))
S = np.load("series.npz"); T, H_, L_ = S["T"], S["H"], S["L"]
import datetime as dt
EP = dt.datetime(2020, 1, 1)
def load(sym, d):
    f = FS / sym / f"{d}.csv.gz"
    return pd.read_csv(f) if f.exists() else None
# liquidity live at 9:30 (1m and 5m), from the engine objects
def liq930(d):
    t0 = int((dt.datetime.fromisoformat(d).replace(hour=9, minute=30) - EP).total_seconds() // 60); i930 = int(np.searchsorted(T, t0)) - 1
    out = []
    for kk in (1, 5):
        for hi, p, born in E[f"ob{kk}"][1]:
            if born > t0 or born < t0 - 20 * 1440: continue
            b = int(np.searchsorted(T, born)) - 1
            seg = (H_[b + 1:i930 + 1] > p) if hi else (L_[b + 1:i930 + 1] < p)
            if not seg.any(): out.append((p, 2.5))
    return out
if __name__ == "__main__":
    res1 = []; res2 = []
    for d in sorted(NYL):
        x = V.D[d]; C, H, L = np.asarray(x["close"]), np.asarray(x["hi1"]), np.asarray(x["lo1"])
        F = {s: load(s, d) for s in ("QQQ", "NDXP")}
        if all(v is None for v in F.values()): continue
        fl = {s: (v["dlt"].to_numpy(float) if v is not None else None) for s, v in F.items()}
        # F1: every 15 minutes from 9:45 to 15:30
        for t in range(15, 361, 15):
            r15 = C[min(t + 15, 389)] - C[t - 1]; r30 = C[min(t + 30, 389)] - C[t - 1]
            res1.append((d, t, *(np.nan if fl[s] is None else fl[s][t - 15:t].sum() for s in ("QQQ", "NDXP")), r15, r30))
        # F2: zone touches with flow alignment
        z = NYL[d]
        fams = {"NYL Main": [(c, h) for c, h, _ in z["ndx"]] + [(c, h) for c, h, _ in z["q5"]], "Liquidity (live at 9:30)": liq930(d),
                "Prior RTH high/low": [(c, 2.5) for c in z["prth"]], "VP 3D + 7D": A.vp_zones(z, on=False), "Overnight high/low": [(c, 2.5) for c in z["on"]]}
        for fam, Z in fams.items():
            for k, off in enumerate(np.concatenate([[0.0], A.SHIFTS[:10]])):
                for c0, h in Z:
                    c = c0 + off; top, bot = c + h, c - h; last = -99
                    for i in range(15, 361):
                        if not (L[i] <= top and H[i] >= bot) or i - last < 3: continue
                        side = 1 if C[i - 1] > top else -1 if C[i - 1] < bot else 0
                        last = i
                        if side == 0: continue
                        o = 0
                        for j in range(i, min(i + 60, 390)):
                            up, dn = H[j] >= top + 10, L[j] <= bot - 10
                            if side == 1:
                                if dn: o = -1; break
                                if up: o = 1; break
                            else:
                                if up: o = -1; break
                                if dn: o = 1; break
                        if o == 0: continue
                        al = {s: (np.nan if fl[s] is None else np.sign(fl[s][i - 15:i].sum()) * side) for s in ("QQQ", "NDXP")}
                        res2.append((d, fam, k, o, al["QQQ"], al["NDXP"]))
    pickle.dump((res1, res2), open("flow_rows.pkl", "wb"))
    # ---- summaries
    b = np.random.default_rng(3); out = {}
    R1 = pd.DataFrame(res1, columns=["day", "t", "QQQ", "NDXP", "r15", "r30"])
    for s in ("QQQ", "NDXP"):
        for per, m in (("design", R1.day < HOLD), ("holdout", R1.day >= HOLD)):
            X = R1[m].dropna(subset=[s]).copy()
            if len(X) < 50: continue
            X["z"] = X[s] / X[s].std()
            o = dict(n=len(X), corr15=round(X[s].corr(X.r15), 3), corr30=round(X[s].corr(X.r30), 3),
                     strong_buy_next30=round(X[X.z > 1].r30.mean(), 2), strong_sell_next30=round(X[X.z < -1].r30.mean(), 2),
                     hit30=round(100 * (np.sign(X[s]) == np.sign(X.r30)).mean(), 1), n_strong=int((X.z.abs() > 1).sum()))
            out[f"F1 {s} {per}"] = o; print("F1", s, per, o)
    R2 = pd.DataFrame(res2, columns=["day", "fam", "k", "o", "QQQ", "NDXP"])
    for s in ("QQQ", "NDXP"):
        for fam in R2.fam.unique():
            for per, m in (("design", R2.day < HOLD), ("holdout", R2.day >= HOLD)):
                X = R2[m & (R2.fam == fam)].dropna(subset=[s])
                if len(X) < 100: continue
                rr = lambda M: 100 * (M.o == 1).mean() if len(M) else np.nan
                real, rnd = X[X.k == 0], X[X.k > 0]
                o = dict(real_with=round(rr(real[real[s] > 0]), 1), real_against=round(rr(real[real[s] < 0]), 1),
                         rnd_with=round(rr(rnd[rnd[s] > 0]), 1), rnd_against=round(rr(rnd[rnd[s] < 0]), 1), n_real=len(real))
                o["flow_help_at_level"] = round(o["real_with"] - o["real_against"], 1); o["flow_help_at_random"] = round(o["rnd_with"] - o["rnd_against"], 1)
                o["extra_from_level"] = round(o["flow_help_at_level"] - o["flow_help_at_random"], 1)
                out[f"F2 {s} {fam} {per}"] = o; print("F2", s, fam, per, o)
    json.dump(out, open("flow_results.json", "w"), indent=1, default=float)
    