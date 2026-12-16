"""Round 2: every pairing of sources, plus stacks split by what's in them (same method as source_test.py)."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
import opt_lib as L
from source_test import load

def build(d, srcs, layer, mode, need=None):
    u = d["u"]; pts = []
    for s in srcs:
        for k, lay in d["lv"][s]:
            if s in ("NQ", "IQ", "IN") and lay > layer: continue
            pts.append((float(k), s))
    pts.sort(); out = []; a = 0; tol = 0.5 * u
    while a < len(pts):
        b = a
        while b + 1 < len(pts) and pts[b + 1][0] - pts[b][0] <= tol: b += 1
        g = pts[a:b + 1]; kinds = {x[1] for x in g}
        if len(g) >= 2 and mode in ("all", "stacks") and (need is None or need(kinds, len(g))):
            out.append((float(np.mean([x[0] for x in g])), 0.5 * u))
        if len(g) == 1 and mode in ("all", "singles") and (need is None or need(kinds, 1)):
            out.append((g[0][0], 0.25 * u))
        a = b + 1
    return out

keep = []
for d in L.D:
    lv = load(d["day"])
    if lv: d["lv"] = lv; keep.append(d)
L.D[:] = keep
print("days", len(L.D), flush=True)
ALL = ["NQ", "NN", "IQ", "IN"]
SETS = [("NYL QQQ + IV QQQ", ["NQ", "IQ"], "all", None), ("NYL QQQ + IV NDX", ["NQ", "IN"], "all", None),
        ("NYL NDX + IV QQQ", ["NN", "IQ"], "all", None), ("NYL NDX + IV NDX", ["NN", "IN"], "all", None),
        ("NYL NDX + IV walls", ["NN", "IQ", "IN"], "all", None), ("NYL QQQ + IV walls", ["NQ", "IQ", "IN"], "all", None),
        ("NYL QQQ+NDX + IV QQQ", ["NQ", "NN", "IQ"], "all", None), ("NYL QQQ+NDX + IV NDX", ["NQ", "NN", "IN"], "all", None),
        ("NYL QQQ + IV QQQ", ["NQ", "IQ"], "stacks", None), ("NYL QQQ + IV NDX", ["NQ", "IN"], "stacks", None),
        ("NYL NDX + IV QQQ", ["NN", "IQ"], "stacks", None), ("NYL NDX + IV NDX", ["NN", "IN"], "stacks", None),
        ("All 4: stacks WITH a NYL NDX strike", ALL, "stacks", lambda k, n: "NN" in k),
        ("All 4: stacks WITHOUT a NYL NDX strike", ALL, "stacks", lambda k, n: "NN" not in k),
        ("All 4: stacks with NYL QQQ AND NYL NDX", ALL, "stacks", lambda k, n: {"NQ", "NN"} <= k),
        ("All 4: stacks of only IV walls", ALL, "stacks", lambda k, n: k <= {"IQ", "IN"}),
        ("All 4: 3+ stacked", ALL, "stacks", lambda k, n: n >= 3),
        ("All 4: exactly 2 stacked", ALL, "stacks", lambda k, n: n == 2),
        ("All 4: singles that are NYL NDX", ALL, "singles", lambda k, n: k == {"NN"}),
        ("All 4: singles that are NYL QQQ", ALL, "singles", lambda k, n: k == {"NQ"}),
        ("All 4: singles that are IV walls", ALL, "singles", lambda k, n: k <= {"IQ", "IN"})]
res = []
for name, srcs, mode, need in SETS:
    for tk in ("t15", "t30"):
        r = L.evaluate(f"{name} | {mode}", lambda d, s=srcs, m=mode, nd=need: build(d, s, 12, m, nd), tk)
        r.update(src=name, mode=mode); res.append(r)
json.dump(res, open("research/source_test2_results.json", "w"), indent=1)
