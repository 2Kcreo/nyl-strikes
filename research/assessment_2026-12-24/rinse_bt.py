"""Prop Rinse (PropRinse.jar, Dec 24 source) opening-drive rule on Creo's NQ tape, with and without NYL filters.
Rules copied from RinseEngine: drive = close(9:34) - open(9:30); trade if |drive| >= 0.12 x median RTH range of the
last 10 full sessions; follow the drive at the 9:35 open; stop = 0.125 x normal range sized to $500 risk
(whole contracts, stop nudged within 0.75-1.35x); target = $ target / (qty x $20); flat 15:54; stop checked first."""
import json, sys, pickle, numpy as np
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
from assess import SHIFTS
LV = pickle.load(open("days.pkl", "rb"))
PV, TICK, SLIP, COMM = 20.0, 0.25, 0.5, 5.0     # slippage pts on entry and stop; commission $ per contract round trip
def size(raw, risk, tgt, maxq=20):
    want = risk / (raw * PV)
    if want < 0.75: return None
    q = min(max(1, round(want)), maxq); st = risk / (q * PV); st = max(raw * 0.75, min(raw * 1.35, st))
    return q, np.floor(st / TICK + 1e-9) * TICK, np.ceil(tgt / (q * PV) / TICK - 1e-9) * TICK
days = [d for d in V.DAYS if "close" in V.D[d] and len(V.D[d]["close"]) >= 390 and V.D[d].get("n_rth", 0) >= 20000]
rng_ = {d: max(V.D[d]["hi1"]) - min(V.D[d]["lo1"]) for d in days}
def zones_main(d): z = LV[d]; return [(c, h) for c, h, _ in z["ndx"]] + [(c, h) for c, h, _ in z["q5"]]
def run(target_usd):
    out = []
    for i, d in enumerate(days):
        if i < 10: continue
        x = V.D[d]; C, H, L = x["close"], x["hi1"], x["lo1"]
        normal = float(np.median([rng_[days[j]] for j in range(i - 10, i)]))
        drive = C[4] - x["open"]
        if abs(drive) < 0.12 * normal: continue
        side = 1 if drive > 0 else -1; z = size(0.125 * normal, 500, target_usd + 10)
        if z is None: continue
        q, stp, tgp = z; entry = C[4] + side * SLIP; sl = entry - side * stp; tp = entry + side * tgp; pnl = None
        for k in range(5, 385):
            if (L[k] <= sl) if side == 1 else (H[k] >= sl): pnl = (-stp - SLIP) * q * PV; res = -1; break
            if (H[k] > tp) if side == 1 else (L[k] < tp): pnl = tgp * q * PV; res = 1; break
        if pnl is None: pnl = (C[384] - entry) * side * q * PV; res = 0
        pnl -= COMM * q
        out.append(dict(day=d, side=side, q=q, stop=stp, tgt=tgp, entry=entry, res=res, pnl=pnl))
    return out
def blocked(t, Zs, off=0.0):
    a, b = sorted([t["entry"], t["entry"] + t["side"] * t["stop"]])
    return any((c + off + h) >= a and (c + off - h) <= b for c, h in Zs)
def behind(t, Zs, off=0.0):
    a, b = sorted([t["entry"], t["entry"] - t["side"] * t["stop"]])
    return any((c + off + h) >= a and (c + off - h) <= b for c, h in Zs)
def st(T):
    if not T: return dict(n=0)
    p = np.array([t["pnl"] for t in T]); eq = np.cumsum(p); dd = float((np.maximum.accumulate(eq) - eq).max())
    b = np.random.default_rng(5); bs = [p[b.integers(0, len(p), len(p))].mean() for _ in range(1000)]
    return dict(n=len(T), win=round(100 * np.mean([t["res"] == 1 for t in T]), 1), stopped=round(100 * np.mean([t["res"] == -1 for t in T]), 1),
                avg_usd=round(p.mean(), 0), ci90=[round(np.percentile(bs, 5), 0), round(np.percentile(bs, 95), 0)], total_usd=round(p.sum(), 0), max_dd_usd=round(dd, 0))
res = {}
for lab, tg in (("eval ($3,000 target)", 3000), ("funded ($1,500 target)", 1500)):
    T = run(tg); Tl = [t for t in T if t["day"] in LV]; mid = Tl[len(Tl) // 2]["day"] if Tl else None
    r = {"all tape days": st(T), "days with NYL levels (baseline)": st(Tl),
         "baseline first half": st([t for t in Tl if t["day"] < mid]), "baseline second half": st([t for t in Tl if t["day"] >= mid])}
    for fn, nm in ((lambda t, Z, o=0: not blocked(t, Z, o), "F1 skip if a NYL zone sits within 1 stop-distance ahead"),
                   (lambda t, Z, o=0: behind(t, Z, o), "F2 only if a NYL zone sits between entry and stop")):
        keep = [t for t in Tl if fn(t, zones_main(t["day"]))]
        rnd = [st([t for t in Tl if fn(t, zones_main(t["day"]), off)]) for off in SHIFTS[:10]]
        r[nm] = st(keep); r[nm]["random_filter_avg_usd"] = round(np.mean([x["avg_usd"] for x in rnd if x["n"]]), 0)
        r[nm]["random_filter_n"] = round(np.mean([x["n"] for x in rnd]), 0)
        r[nm + " | first half"] = st([t for t in keep if t["day"] < mid]); r[nm + " | second half"] = st([t for t in keep if t["day"] >= mid])
    res[lab] = r
    print("\n==", lab, "split", mid); [print(f"  {k}: {v}") for k, v in r.items()]
json.dump(res, open("rinse_results.json", "w"), indent=1)
