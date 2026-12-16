"""2-year check of the new 'NDX-led only' Stacked setting, with and without the expected-move filter."""
import json, sys
import numpy as np
from pathlib import Path
sys.argv = [sys.argv[0]]
import opt_lib as L
src = open("source_test_long.py").read().split("def rounds")[0].split("import opt_lib as L")[1]
exec(src, globals())
def em(fn):
    return lambda d: [z for z in fn(d) if abs(z[0] - d["S"]) <= (d["em"] or 1e9)]
ALL = ["NQ", "NN", "IQ", "IN"]
focus = lambda d: build(d, ALL, 12, "all", lambda k, n: "NN" in k)
cur = lambda d: build(d, ALL, 12, "all", None)
res = []
for name, fn in [("Current (all 4)", cur), ("Current + EM filter", em(cur)), ("NDX-led only", focus), ("NDX-led only + EM filter", em(focus))]:
    for tk in ("t15", "t30"):
        r = L.evaluate(name, fn, tk); res.append(r)
json.dump(res, open("research/focus_test_results.json", "w"), indent=1)

def build_ndxc(d, layer=12):
    """NDX-led only, zone centred on the NDX strike (not the QQQ one)."""
    u = d["u"]; pts = []
    for s in ALL:
        for k, lay in d["lv"][s]:
            if s != "NN" and lay > layer: continue
            pts.append((float(k), s))
    pts.sort(); out = []; a = 0; tol = 0.5 * u
    while a < len(pts):
        b = a
        while b + 1 < len(pts) and pts[b + 1][0] - pts[b][0] <= tol: b += 1
        g = pts[a:b + 1]; nn = [x[0] for x in g if x[1] == "NN"]
        if nn: out.append((float(np.mean(nn)), (0.5 if len(g) >= 2 else 0.25) * u))
        a = b + 1
    return out
res2 = []
for name, fn in [("NDX-led, centred on NDX strike", build_ndxc), ("NDX-led, centred on NDX + EM", em(build_ndxc))]:
    for tk in ("t15", "t30"):
        res2.append(L.evaluate(name, fn, tk))
json.dump(res + res2, open("research/focus_test_results.json", "w"), indent=1)
