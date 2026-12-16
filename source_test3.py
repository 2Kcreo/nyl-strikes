"""Control: are NYL NDX strikes just round NDX numbers? Score plain NDX round numbers (every 100 / 50) the same way."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
import opt_lib as L
from source_test import load
keep = []
for d in L.D:
    lv = load(d["day"])
    if not lv: continue
    f = json.load(open(f"docs/data/{d['day']}.json"))
    r = (f.get("ndx") or {}).get("ratio")
    if lv and r: d["lv"] = lv; d["nr"] = r; d["nnk"] = [s["k"] for s in f["ndx"]["strikes"]]; keep.append(d)
L.D[:] = keep
print("days", len(L.D), flush=True)
def rounds(step):
    def fn(d):
        lo, hi = d["px"].min() * d["nr"], d["px"].max() * d["nr"]
        ks = np.arange(np.floor((lo - 800) / step) * step, hi + 800, step)
        return [(k / d["nr"], 0.25 * d["u"]) for k in ks]
    return fn
def nn_split(rnd):
    def fn(d):
        return [(k / d["nr"], 0.25 * d["u"]) for k in d["nnk"] if (k % 100 == 0) == rnd]
    return fn
res = []
for name, fn in [("NDX every 100", rounds(100)), ("NDX every 50", rounds(50)),
                 ("NYL NDX strikes that are round 100s", nn_split(True)), ("NYL NDX strikes NOT round 100s", nn_split(False))]:
    for tk in ("t15", "t30"):
        r = L.evaluate(name, fn, tk); res.append(r)
json.dump(res, open("research/source_test3_results.json", "w"), indent=1)
