"""Where exactly do turns happen around a level? For every 15-pt swing high/low within 10 NQ pts of a level:
distance past the level (+ = price went through the level then turned, - = turned before reaching it)."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
import opt_lib as L
from stack_test import stacks
SHF = L.SH[:10]
def lv(d, stack):
    return [float(np.mean([x[0] for x in g])) for g in stacks(L.items(d, 12, 12), 5.0 * d["u"] / 10) if (len(g) >= 2) == stack]
res = {}
for stack in (True, False):
    real, sh = [], []
    for d in L.D:
        k = 10 / d["u"]; ls = np.array(lv(d, stack)) * k
        if not len(ls): continue
        for _, p, s in d["t15"]:
            p *= k
            for off, bucket in [(0, real)] + [(o * 10, sh) for o in SHF]:
                dd = p - (ls + off); j = np.argmin(np.abs(dd))
                if abs(dd[j]) <= 10: bucket.append(dd[j] * s)        # s=1 high: + = above level (overshoot up)
    real, sh = np.array(real), np.array(sh)
    bins = [-10, -7.5, -5, -2.5, 0, 2.5, 5, 7.5, 10.01]
    hr = np.histogram(real, bins)[0] / len(real) * 100; hs = np.histogram(sh, bins)[0] / len(sh) * 100
    name = "stacks" if stack else "singles"
    res[name] = dict(n=len(real), bins=bins, real=hr.round(1).tolist(), shifted=hs.round(1).tolist(),
                     within_2_5=round((np.abs(real) <= 2.5).mean() * 100, 1), within_2_5_sh=round((np.abs(sh) <= 2.5).mean() * 100, 1),
                     within_5=round((np.abs(real) <= 5).mean() * 100, 1), within_5_sh=round((np.abs(sh) <= 5).mean() * 100, 1),
                     median_abs=round(float(np.median(np.abs(real))), 2), median_abs_sh=round(float(np.median(np.abs(sh))), 2))
    print(name, json.dumps(res[name]), flush=True)
json.dump(res, open("research/overshoot_results.json", "w"), indent=1)
