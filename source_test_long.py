"""2-year confirmation of the level-source ranking (research/ivlong + ivlong_ndx + ndxnyl). Same method as source_test.py:
each set vs the same zones shifted 15-60 NQ pts. Stacks +/-5, singles +/-2.5, 12 per layer / side. Round-number control included."""
import json, sys, numpy as np
from pathlib import Path
sys.argv = [sys.argv[0]]
import opt_lib as L

keep = []
for d in L.D:
    f = Path(f"research/ndxnyl/{d['day']}.json")
    if not f.exists() or not d["wn"]: continue
    n = json.loads(f.read_text())
    d["nr"] = n["ratio"]
    d["lv"] = {"NQ": [(k, dens) for k, dens, nt in d["nyl"]],
               "NN": [(s["qqq"], 0) for s in n["strikes"]],
               "IQ": [(k, l) for k, s, sc, l in d["wq"]],
               "IN": [(k, l) for k, s, sc, l in d["wn"]]}
    keep.append(d)
L.D[:] = keep
print("days", len(L.D), L.D[0]["day"], "->", L.D[-1]["day"], flush=True)

def build(d, srcs, layer=12, mode="all", need=None):
    u = d["u"]; pts = []
    for s in srcs:
        for k, lay in d["lv"][s]:
            if s != "NN" and lay > layer: continue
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

def rounds(step):
    def fn(d):
        lo, hi = d["px"].min() * d["nr"], d["px"].max() * d["nr"]
        ks = np.arange(np.floor((lo - 800) / step) * step, hi + 800, step)
        return [(k / d["nr"], 0.25 * d["u"]) for k in ks]
    return fn

ALL = ["NQ", "NN", "IQ", "IN"]
SETS = [("NYL QQQ only", ["NQ"], "all", None), ("NYL NDX only", ["NN"], "all", None),
        ("IV walls QQQ only", ["IQ"], "all", None), ("IV walls NDX only", ["IN"], "all", None),
        ("NYL QQQ + NDX", ["NQ", "NN"], "all", None), ("NYL QQQ + NDX | stacks", ["NQ", "NN"], "stacks", None),
        ("IV walls QQQ + NDX", ["IQ", "IN"], "all", None),
        ("All 4 (current)", ALL, "all", None), ("All 4 | stacks", ALL, "stacks", None),
        ("NYL NDX + IV QQQ | stacks", ["NN", "IQ"], "stacks", None), ("NYL NDX + IV NDX | stacks", ["NN", "IN"], "stacks", None),
        ("NYL QQQ + IV QQQ | stacks", ["NQ", "IQ"], "stacks", None),
        ("All 4: stacks WITH NYL NDX", ALL, "stacks", lambda k, n: "NN" in k),
        ("All 4: stacks WITHOUT NYL NDX", ALL, "stacks", lambda k, n: "NN" not in k),
        ("All 4: stacks of only IV walls", ALL, "stacks", lambda k, n: k <= {"IQ", "IN"}),
        ("All 4: singles = IV walls", ALL, "singles", lambda k, n: k <= {"IQ", "IN"}),
        ("All 4: singles = NYL NDX", ALL, "singles", lambda k, n: k == {"NN"}),
        ("All 4 minus IV singles & IV-only stacks", ALL, "all", lambda k, n: not k <= {"IQ", "IN"})]
res = []
for name, srcs, mode, need in SETS:
    for tk in ("t15", "t30"):
        r = L.evaluate(name, lambda d, s=srcs, m=mode, nd=need: build(d, s, 12, m, nd), tk); r["src"] = name; res.append(r)
for name, step in (("Control: NDX every 100", 100), ("Control: NDX every 50", 50)):
    for tk in ("t15", "t30"):
        r = L.evaluate(name, rounds(step), tk); r["src"] = name; res.append(r)
json.dump(res, open("research/source_test_long_results.json", "w"), indent=1)
