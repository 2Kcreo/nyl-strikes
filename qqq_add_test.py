"""Adding QQQ to the NDX-led levels for more zones: which QQQ add-on keeps the edge? 2 years, same method."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
exec(open("ndx_zone_test.py").read().split("res = []")[0], globals())
def add_qqq(d, pred):
    base = ndx_led(d, 5, 2.5); have = [c for c, h in base]; u = d["u"]
    extra = [(float(k), 0.25 * u) for k, de, nt in d["nyl"] if de <= 12 and pred(d, k, de, nt) and all(abs(k - c) > 0.5 * u for c in have)]
    return base + extra
r100 = lambda d: [q for q, k in d["nnk"] if k % 100 == 0]
SETS = [("NDX-led only (current)", lambda d: ndx_led(d, 5, 2.5)),
        ("+ all NYL QQQ strikes", lambda d: add_qqq(d, lambda d, k, de, nt: True)),
        ("+ NYL QQQ layer 5 strikes", lambda d: add_qqq(d, lambda d, k, de, nt: de <= 5)),
        ("+ NYL QQQ layer 5 + 8", lambda d: add_qqq(d, lambda d, k, de, nt: de <= 8)),
        ("+ NYL QQQ in 3+ families", lambda d: add_qqq(d, lambda d, k, de, nt: nt >= 3)),
        ("+ NYL QQQ within 10 pts of an NDX round 100", lambda d: add_qqq(d, lambda d, k, de, nt: any(abs(k - x) <= d["u"] for x in r100(d))))]
res = []
for name, fn in SETS:
    for tk in ("t15", "t30"):
        res.append(L.evaluate(name, fn, tk))
json.dump(res, open("research/qqq_add_results.json", "w"), indent=1)
