"""Point-in-time level sets per tape day (NQ points). Everything uses data known by 9:31 ET of that day:
options levels = that morning's OI + prior-close prices (rebuilt, matches the live builder on overlap);
NQ/QQQ ratio = NQ 9:31 close / QQQ 9:31 price (proxy for the live 9:00-9:29 pre-market median lock);
VP levels = prior complete Globex days; overnight H/L = 18:00 -> 9:30."""
import json, sys, pickle, numpy as np
from pathlib import Path
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
NS = Path("/home/claude/nyl-strikes/research")
Z = V.Z; D = V.D; DAYS = V.DAYS
out = {}; miss = {"no zones (options levels missing)": 0, "no ivlong": 0, "no prior VP days": 0, "short tape day": 0}
for i, day in enumerate(DAYS):
    x = D[day]
    if "close" not in x or len(x["close"]) < 390 or x.get("n_rth", 0) < 20000: miss["short tape day"] += 1; continue
    z = Z.get(day)
    if not z: miss["no zones (options levels missing)"] += 1; continue
    f = NS / "ivlong" / f"{day}.json"
    if not f.exists(): miss["no ivlong"] += 1; continue
    j = json.loads(f.read_text())
    r = x["close"][1] / z["S"]; u = z["S"] * 0.00037
    ndx = [(c * r, 5.0 if st else 2.5, bool(st)) for c, st in z["zones"]]
    have = [c for c, _, _ in ndx]
    q5 = [(k * r, 2.5, False) for k, lay, nt in j["nyl"] if lay <= 5 and all(abs(k * r - c) > 5.0 for c in have)]
    em_pts = j["em"] * r if j.get("em") else None
    if i < 8: miss["no prior VP days"] += 1; continue
    pr = [D[DAYS[k]] for k in range(i - 7, i)]
    if any("vol" not in q for q in pr): miss["no prior VP days"] += 1; continue
    n3 = [p for _, p in V.analyze(V.merge([q["vol"] for q in pr[-3:]]), False, True)]
    n7 = [p for _, p in V.analyze(V.merge([q["vol"] for q in pr]), False, True)]
    y = D[DAYS[i - 1]]
    out[day] = dict(r=r, open=float(x["open"]), em_pts=em_pts, ndx=ndx, q5=q5, on=list(x["on"]), n3=n3, n7=n7,
                    prth=[float(y["rhi"]), float(y["rlo"])] if y.get("rhi") is not None else [],
                    close=x["close"].tolist(), hi=x["hi1"].tolist(), lo=x["lo1"].tolist())
pickle.dump(out, open("days.pkl", "wb"))
ks = sorted(out); print("days", len(out), ks[0], ks[-1]); print("excluded", miss, "of", len(DAYS))
