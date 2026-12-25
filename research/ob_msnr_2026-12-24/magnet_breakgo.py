"""Run the pre-registered magnet and break-and-go tests (see PRESPEC_magnet_breakgo.md)."""
import json, pickle, numpy as np
import assess as A
from pathlib import Path
OG = Path("/home/claude/nyl-strikes/research/optgreeks")
DAYS = A.DAYS; KEYS = [k for k in A.KEYS if (OG / f"{k}.json").exists()]
SH = A.SHIFTS[:10]; HOLD = "2026-01-01"
def levels(d, day):
    og = json.loads((OG / f"{day}.json").read_text()); r = d["r"]
    main = [(c, h) for c, h, _ in d["ndx"]] + [(c, h) for c, h, _ in d["q5"]]
    def top(rows, sign, n=3):
        R = sorted([x for x in rows if sign * x[1] > 0 and abs(x[0] / og["S"] - 1) <= 0.03], key=lambda x: -sign * x[1])[:n]
        return [(x[0] * r, 2.5) for x in R]
    return {"NYL Main": main, "+GEX top 3 (all expiries)": top(og["adte"], 1), "-GEX top 3 (all expiries)": top(og["adte"], -1),
            "+GEX top 3 (0DTE)": top(og["0dte"], 1), "-GEX top 3 (0DTE)": top(og["0dte"], -1)}
def magnet(d, Z):
    C, H, L = map(np.asarray, (d["close"], d["hi"], d["lo"])); out = []
    for t in range(30, 331, 30):
        p = C[t - 1]; cand = [(abs(c - p), c, h) for c, h in Z if 10 <= abs(c - p) - h <= 60]
        if not cand: continue
        _, c, h = min(cand); e = min(t + 60, 390); up = c > p
        reach = bool((H[t:e] >= c - h).any()) if up else bool((L[t:e] <= c + h).any())
        mv = (C[e - 1] - p) * (1 if up else -1); out.append((reach, mv))
    pin = None
    p = C[329]; cand = [(abs(c - p), c) for c, h in Z if abs(c - p) <= 40]
    if cand:
        _, c = min(cand); pin = (abs(C[389] - c) < abs(p - c), abs(p - c) - abs(C[389] - c))
    return out, pin
def breakgo(d, Z):
    C, H, L = map(np.asarray, (d["close"], d["hi"], d["lo"])); out = []
    for c, h in Z:
        top, bot = c + h, c - h
        for i in range(5, 330):
            up = C[i - 1] <= top and C[i] > top and C[i - 1] >= bot - 50 and C[i - 1] < top
            dn = C[i - 1] >= bot and C[i] < bot and C[i - 1] > bot
            if not (up or dn): continue
            if up and C[i - 1] < bot: pass
            side = 1 if up else -1; brk = C[i]
            # continuation rate
            cont = False
            for j in range(i + 1, min(i + 31, 390)):
                if (C[j] < c) if side == 1 else (C[j] > c): break
                if (H[j] >= brk + 15) if side == 1 else (L[j] <= brk - 15): cont = True; break
            # trade
            entry = brk + side * A.SLIP_IN; stop = (bot - 1) if side == 1 else (top + 1); risk = (entry - stop) * side
            pnl = None
            if 2 <= risk <= 25:
                tgt = entry + side * 2 * risk
                for k in range(i + 1, min(i + 31, 390)):
                    if (L[k] <= stop) if side == 1 else (H[k] >= stop): pnl = -risk - A.SLIP_STOP; break
                    if (H[k] > tgt) if side == 1 else (L[k] < tgt): pnl = 2 * risk; break
                if pnl is None: k = min(i + 30, 389); pnl = (C[k] - entry) * side
                pnl -= A.COMM
            out.append((cont, None if pnl is None else pnl / risk))
            break
    return out
res = {}
for day in KEYS:
    d = DAYS[day]; S = levels(d, day)
    for nm, Z in S.items():
        if not Z: continue
        for k, off in enumerate(np.concatenate([[0.0], SH])):
            Zk = [(c + off, h) for c, h in Z]
            m, pin = magnet(d, Zk); bg = breakgo(d, Zk)
            res.setdefault(nm, []).append((day, k, m, pin, bg))
pickle.dump(res, open("magnet_breakgo_rows.pkl", "wb"))
b = np.random.default_rng(4)
def summarize(R, period):
    R = [x for x in R if (x[0] < HOLD) == (period == "design")]
    days = sorted({x[0] for x in R}); di = {d: i for i, d in enumerate(days)}; nd = len(days)
    acc = {key: np.zeros((nd, 2, 2)) for key in ("reach", "move", "pin", "pinred", "cont", "R")}   # [day, real/random, sum/count]
    for day, k, m, pin, bg in R:
        j = di[day]; g = 0 if k == 0 else 1; w = 1.0 if k == 0 else 0.1
        for reach, mv in m: acc["reach"][j, g] += [w * reach, w]; acc["move"][j, g] += [w * mv, w]
        if pin: acc["pin"][j, g] += [w * pin[0], w]; acc["pinred"][j, g] += [w * pin[1], w]
        for cont, rr in bg:
            acc["cont"][j, g] += [w * cont, w]
            if rr is not None: acc["R"][j, g] += [w * rr, w]
    o = {"days": nd}
    for key, A_ in acc.items():
        def f(ix): s = A_[ix].sum(0); return s[0, 0] / max(s[0, 1], 1e-9), s[1, 0] / max(s[1, 1], 1e-9)
        r_, s_ = f(np.arange(nd)); bs = [np.subtract(*f(b.integers(0, nd, nd))) for _ in range(500)]
        sc = 100 if key in ("reach", "pin", "cont") else 1
        o[key] = dict(real=round(sc * r_, 2), random=round(sc * s_, 2), diff=round(sc * (r_ - s_), 2),
                      ci=[round(sc * np.percentile(bs, 5), 2), round(sc * np.percentile(bs, 95), 2)], n=int(A_[:, 0, 1].sum()))
    return o
out = {}
for nm, R in res.items():
    out[nm] = {p: summarize(R, p) for p in ("design", "holdout")}
    for p in ("design", "holdout"):
        o = out[nm][p]
        print(f"{nm:28} {p:8} days {o['days']:3} | reach {o['reach']['real']}% vs {o['reach']['random']}% ({o['reach']['diff']:+} {o['reach']['ci']}) | move {o['move']['diff']:+} pts {o['move']['ci']} | pin {o['pin']['real']}% vs {o['pin']['random']}% ({o['pin']['diff']:+}) | cont {o['cont']['real']}% vs {o['cont']['random']}% ({o['cont']['diff']:+} {o['cont']['ci']}) n {o['cont']['n']} | trade {o['R']['real']:+}R vs {o['R']['random']:+}R ({o['R']['diff']:+} {o['R']['ci']})")
json.dump(out, open("magnet_breakgo_results.json", "w"), indent=1, default=float)
