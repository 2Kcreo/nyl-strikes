"""Which lock time converts QQQ levels to NQ best for the 9:30-12:00 window? Yahoo NQ=F / QQQ 1-minute, Nov 30 - Dec 23 2026
(+2-minute bars Nov 17-25). Error = |locked ratio - that minute's NQ/QQQ| x QQQ price, in NQ points, over every minute 9:30-12:00."""
import numpy as np, json
from live_load import NQ, QQ
def med(n, q, a, b):
    v = [n[m][3] / q[m][3] for m in range(a, b) if m in n and m in q]
    return float(np.median(v)) if len(v) >= max(3, (b - a) // 4) else None
C = {"pre-market 8:30-8:59": lambda n, q: med(n, q, 510, 540), "pre-market 9:00-9:29 (current)": lambda n, q: med(n, q, 540, 570),
     "pre-market 9:15-9:29": lambda n, q: med(n, q, 555, 570), "9:30 open (first minute)": lambda n, q: med(n, q, 570, 571),
     "9:31": lambda n, q: med(n, q, 571, 572), "median 9:30-9:34": lambda n, q: med(n, q, 570, 575), "median 9:30-9:44": lambda n, q: med(n, q, 570, 585),
     "10:00": lambda n, q: med(n, q, 600, 601), "prior day 15:30-15:59": None}
days = [d for d in sorted(NQ) if "2026-11-17" <= d <= "2026-12-23" and d not in ("2026-11-27", "2026-12-14") and sum(570 <= k < 720 for k in NQ[d]) >= 70]
res = {k: [] for k in C}; prev = None; per = {k: [] for k in C}
for d in days:
    n, q = NQ[d], QQ.get(d, {})
    mins = [m for m in range(570, 720) if m in n and m in q]
    if len(mins) < 60: continue
    for k, f in C.items():
        r = (med(NQ[prev], QQ[prev], 930, 960) if prev and prev in QQ else None) if f is None else f(n, q)
        if r is None: continue
        err = [abs(r - n[m][3] / q[m][3]) * q[m][3] for m in mins]
        # count only minutes after the lock is known
        res[k] += err; per[k].append(float(np.median(err)))
    prev = d
out = {k: dict(days=len(per[k]), median_err_pts=round(float(np.median(v)), 2), p90_err_pts=round(float(np.percentile(v, 90)), 2),
               worst_day_median=round(max(per[k]), 2)) for k, v in res.items() if v}
for k, o in sorted(out.items(), key=lambda kv: kv[1]["median_err_pts"]): print(f"{k:34} {o}")
json.dump(out, open("lock_time_results.json", "w"), indent=1)
