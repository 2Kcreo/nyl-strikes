"""Real-time published levels (docs/data/stacked/<day>.json, committed 9:32 ET) on Yahoo 1-minute NQ=F,
Nov 30 - Dec 23 2026 (full RTH days only). QQQ ratio = reproduced pre-market median (matches the study's locks
within 0.3 pt); NDX ratio = NQ/NDX at 9:45 (so scoring starts 9:45). Small sample: implementation check."""
import json, re, numpy as np, assess as A
from live_load import NQ, QQ, NX
from live_ratio import rows as RAT
rat = {r["day"]: r["premkt_reproduced"] for r in RAT}
def parse(js):
    pts = []
    for ln in js["nyl"].split("\n"):
        m = re.match(r"^\s*([\d.]+)(?:\s+L(\d+))?\s*$", ln)
        if not m: continue
        k = float(m.group(1)); lay = int(m.group(2)) if m.group(2) else 0
        pts.append(("NN" if k > 5000 else "NQ", k, lay))
    for ln in (js.get("iv") or "").split("\n"):
        m = re.match(r"^\s*([\d.]+)\s+IVW\s+\w+\s+\d+\s+L(\d+)", ln)
        if m: k = float(m.group(1)); pts.append(("IN" if k > 5000 else "IQ", k, int(m.group(2))))
    return pts
res = {}
days = []
for d in sorted(rat):
    n, x = NQ[d], NX.get(d, {})
    if sum(570 <= k < 960 for k in n) < 385 or 585 not in x or d >= "2026-12-24": continue
    try: js = json.load(open(f"/home/claude/nyl-strikes/docs/data/stacked/{d}.json"))
    except FileNotFoundError: continue
    rq = rat[d]; rn = n[585][3] / x[585][3]
    P = [(k * (rn if s in ("NN", "IN") else rq), s, lay) for s, k, lay in parse(js) if s == "NN" or lay <= 12]
    P.sort(); Z = []; a = 0
    while a < len(P):
        b = a
        while b + 1 < len(P) and P[b + 1][0] - P[b][0] <= 5.0: b += 1
        g = P[a:b + 1]; nn = [p for p, s, _ in g if s == "NN"]
        if nn: Z.append((float(np.mean(nn)), 5.0 if len(g) >= 2 else 2.5))
        a = b + 1
    have = [c for c, _ in Z]
    Z += [(p, 2.5) for p, s, lay in P if s == "NQ" and lay <= 5 and all(abs(p - c) > 5 for c in have)]
    mins = [m for m in range(570, 960)]
    C = [n[m][3] if m in n else np.nan for m in mins]; H = [n[m][1] if m in n else np.nan for m in mins]; L = [n[m][2] if m in n else np.nan for m in mins]
    C = list(np.array(np.where(np.isnan(C), np.nan, C))); 
    for arr in (C, H, L):
        for i in range(len(arr)):
            if np.isnan(arr[i]): arr[i] = arr[i - 1] if i else C[next(j for j in range(len(C)) if not np.isnan(C[j]))]
    days.append(dict(day=d, close=C, hi=H, lo=L, Z=Z))
print("days", len(days), days[0]["day"], days[-1]["day"], "zones/day", np.mean([len(x["Z"]) for x in days]).round(1))
from vp_test import zigzag
cs = es = None; tr = []; trs = []
for x in days:
    tt = zigzag(np.asarray(x["close"]), 15)
    sc = A.level_score(x["close"], x["Z"], tt, start=15)
    cs = sc[0] if cs is None else cs + sc[0]; es = sc[1] if es is None else es + sc[1]
    tr += A.trades(x, x["Z"], "reject", 2.0, t_entry=(16, 145))
    for off in A.SHIFTS[:10]: trs += A.trades(x, [(c + off, h) for c, h in x["Z"]], "reject", 2.0, t_entry=(16, 145))
p = cs[0] / es[0]; ps = np.mean(cs[1:] / es[1:])
out = dict(days=len(days), period=[days[0]["day"], days[-1]["day"]], level_lift_t15=round(p / ps - 1, 3), entries_day=round(es[0] / len(days), 1),
           trades=len(tr), meanR=round(np.mean([r for r, _ in tr]), 3) if tr else None, win=round(100 * np.mean([r > 0 for r, _ in tr]), 1) if tr else None,
           randomR=round(np.mean([r for r, _ in trs]), 3) if trs else None)
print(out); json.dump(out, open("live_results.json", "w"), indent=1)
