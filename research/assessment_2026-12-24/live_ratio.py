import numpy as np, json
from live_load import NQ, QQ, NX
locks = {}
for line in open("/mnt/user-data/uploads/MotiveWave Extensions/stacknq_locks.csv"):
    if line.startswith("#"): continue
    p = line.strip().split(","); locks[p[0]] = (float(p[2]), float(p[3]), int(p[4]))
rows = []
for d in sorted(NQ):
    if d < "2026-11-30": continue
    n, q, x = NQ[d], QQ.get(d, {}), NX.get(d, {})
    pre = [n[m][3] / q[m][3] for m in range(540, 570) if m in n and m in q]
    if len(pre) < 10 or 571 not in n or 571 not in q: continue
    pm = float(np.median(pre)); p931 = n[571][3] / q[571][3]
    # NDX: no pre-market index prints -> live uses web closes; compare 9:31 ratio only
    nd931 = n[571][3] / x[571][3] if 571 in x else None
    L = locks.get(d)
    rows.append(dict(day=d, premkt_reproduced=round(pm, 4), at_931=round(p931, 4), mw_lock=L[0] if L else None, mw_quality=L[2] if L else None,
                     pts_931_vs_premkt=round((p931 - pm) * q[571][3], 2), pts_mw_vs_reproduced=round((L[0] - pm) * q[571][3], 2) if L else None,
                     ndx_931=round(nd931, 5) if nd931 else None, mw_ndx=L[1] if L else None))
for r in rows: print(r)
a = np.array([r["pts_931_vs_premkt"] for r in rows]); print("9:31 proxy vs pre-market median, NQ pts: mean %.2f, median abs %.2f, max abs %.2f, n %d" % (a.mean(), np.median(abs(a)), abs(a).max(), len(a)))
b = np.array([r["pts_mw_vs_reproduced"] for r in rows if r["pts_mw_vs_reproduced"] is not None]); print("MW lock vs reproduced pre-market lock, NQ pts:", b.round(2).tolist())
json.dump(rows, open("live_ratio.json", "w"), indent=1)
