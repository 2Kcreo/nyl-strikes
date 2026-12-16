"""2-year split: is the NYL NDX lift just round NDX numbers?"""
import json, sys, numpy as np
from pathlib import Path
sys.argv = [sys.argv[0]]
import opt_lib as L
keep = []
for d in L.D:
    f = Path(f"research/ndxnyl/{d['day']}.json")
    if not f.exists() or not d["wn"]: continue
    n = json.loads(f.read_text()); d["nr"] = n["ratio"]; d["nnk"] = [s["k"] for s in n["strikes"]]; keep.append(d)
L.D[:] = keep
def nn(pred):
    return lambda d: [(k / d["nr"], 0.25 * d["u"]) for k in d["nnk"] if pred(k, d)]
def r100_not_nyl(d):
    lo, hi = d["px"].min() * d["nr"], d["px"].max() * d["nr"]
    ks = [k for k in np.arange(np.floor((lo - 800) / 100) * 100, hi + 800, 100) if k not in set(d["nnk"])]
    return [(k / d["nr"], 0.25 * d["u"]) for k in ks]
res = []
for name, fn in [("NYL NDX strikes on round 100s", nn(lambda k, d: k % 100 == 0)),
                 ("NYL NDX strikes NOT on round 100s", nn(lambda k, d: k % 100 != 0)),
                 ("NYL NDX strikes NOT on round 50s", nn(lambda k, d: k % 50 != 0)),
                 ("Round 100s that are NOT NYL strikes", r100_not_nyl)]:
    for tk in ("t15", "t30"):
        r = L.evaluate(name, fn, tk); res.append(r)
json.dump(res, open("research/source_test_long2_results.json", "w"), indent=1)
