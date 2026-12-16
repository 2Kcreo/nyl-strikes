"""Can the QQQ levels be improved? 2 years (422 days with NDX data). Singles +/-2.5 NQ pts, same method as before."""
import json, sys, numpy as np
from pathlib import Path
sys.argv = [sys.argv[0]]
import opt_lib as L
keep = []
for d in L.D:
    f = Path(f"research/ndxnyl/{d['day']}.json")
    if not f.exists(): continue
    n = json.loads(f.read_text()); d["nn"] = [s["qqq"] for s in n["strikes"]]; d["nr"] = n["ratio"]; keep.append(d)
L.D[:] = keep
print("days", len(L.D), flush=True)
Z = lambda d, ks: [(float(k), 0.25 * d["u"]) for k in ks]
def near(d, k, lst, pts=5): return any(abs(k - x) <= pts * d["u"] / 10 for x in lst)
def r100(d):
    lo, hi = (d["px"].min() - 30 * d["u"]) * d["nr"], (d["px"].max() + 30 * d["u"]) * d["nr"]
    return [k / d["nr"] for k in np.arange(np.ceil(lo / 100) * 100, hi, 100)]
def qround(step):
    return lambda d: Z(d, np.arange(np.ceil((d["px"].min() - 10) / step) * step, d["px"].max() + 10, step))
nyl = lambda d, f: Z(d, [k for k, dens, nt in d["nyl"] if dens <= 12 and f(d, k, dens, nt)])
iv = lambda d, f: Z(d, [k for k, s, sc, l in d["wq"] if l <= 12 and f(sc)])
SETS = [("NYL QQQ L12 (baseline)", lambda d: nyl(d, lambda d, k, de, nt: True)),
        ("NYL QQQ layer 5 only", lambda d: nyl(d, lambda d, k, de, nt: de <= 5)),
        ("NYL QQQ layer 8", lambda d: nyl(d, lambda d, k, de, nt: de == 8)),
        ("NYL QQQ layer 12", lambda d: nyl(d, lambda d, k, de, nt: de == 12)),
        ("NYL QQQ in 1 family", lambda d: nyl(d, lambda d, k, de, nt: nt <= 1)),
        ("NYL QQQ in 2 families", lambda d: nyl(d, lambda d, k, de, nt: nt == 2)),
        ("NYL QQQ in 3+ families", lambda d: nyl(d, lambda d, k, de, nt: nt >= 3)),
        ("NYL QQQ on $5 strikes", lambda d: nyl(d, lambda d, k, de, nt: k % 5 == 0)),
        ("NYL QQQ not on $5", lambda d: nyl(d, lambda d, k, de, nt: k % 5 != 0)),
        ("NYL QQQ near a NYL NDX strike", lambda d: nyl(d, lambda d, k, de, nt: near(d, k, d["nn"]))),
        ("NYL QQQ NOT near a NYL NDX strike", lambda d: nyl(d, lambda d, k, de, nt: not near(d, k, d["nn"]))),
        ("NYL QQQ near an NDX round 100", lambda d: nyl(d, lambda d, k, de, nt: near(d, k, r100(d), 10))),
        ("QQQ $5 strikes (no options data)", qround(5)),
        ("QQQ $10 strikes (no options data)", qround(10)),
        ("QQQ IV walls strength 40+", lambda d: iv(d, lambda sc: sc >= 40)),
        ("QQQ IV walls strength 60+", lambda d: iv(d, lambda sc: sc >= 60)),
        ("QQQ IV walls strength < 40", lambda d: iv(d, lambda sc: sc < 40))]
res = []
for name, fn in SETS:
    for tk in ("t15", "t30"):
        res.append(L.evaluate(name, fn, tk))
json.dump(res, open("research/qqq_test_results.json", "w"), indent=1)
