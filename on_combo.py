import json, sys, numpy as np
sys.argv = ["x"]; import vp_test as V, on_test as O, on_opt as P
D, DAYS = V.D, V.DAYS
n3 = {i: P.nodes(i, 3, "vol", 2, 2) for i in P.idx}
n7 = {i: P.nodes(i, 7, "vol", 2, 2) for i in P.idx}
def base(i): return [p for _, p in n3[i]]
def extra(i, sess, what):
    d, y = DAYS[i], D[DAYS[i - 1]]; x = D[d]
    if what == "7D": return [p for _, p in n7[i]]
    if what == "POC": return [p for _, p in V.analyze(y["vol"], True, False)]
    if what == "AsiaMid": return [(x["ghi"][:480].max() + x["glo"][:480].min()) / 2] if sess == "London" else []
    if what == "AsiaHL": return [x["ghi"][:480].max(), x["glo"][:480].min()] if sess == "London" else []
    if what == "100s":
        a, b = O.WIN[sess]; px = x["gclose"][a:b]; return list(np.arange(np.ceil((px.min() - 300) / 100) * 100, px.max() + 300, 100))
    if what == "RTHHL": return [y["rhi"], y["rlo"]]
    return []
tests = {"3D nodes (baseline)": [], "3D + 7D nodes": ["7D"], "3D + prior day POC": ["POC"], "3D + Asia midpoint (London)": ["AsiaMid"],
         "3D + Asia high/low (London)": ["AsiaHL"], "3D + round 100s": ["100s"], "3D + prior RTH high/low": ["RTHHL"],
         "3D + 7D + prior day POC": ["7D", "POC"]}
out = {}
for name, ex in tests.items():
    r = P.score_variant(lambda i, s: P.Zw(base(i) + sum((extra(i, s, e) for e in ex), [])))
    out[name] = r; print(name, json.dumps(r), flush=True)
for w in (2.5, 5.0, 7.5, 10.0):
    name = f"3D nodes, every zone +/-{w}"
    r = P.score_variant(lambda i, s: P.Zw(base(i), w)); out[name] = r; print(name, json.dumps(r), flush=True)
# time of night, 3D baseline
for lab, win in {"Asia 18-21": (0, 180), "Asia 21-24": (180, 360), "Asia 0-2": (360, 480), "London 2-5": (480, 660), "London 5-8": (660, 840), "Pre-mkt 8-9:30": (840, 930), "RTH 9:30-16 (for comparison)": (930, 1320)}.items():
    O.WIN = {"S": win}
    r = P.score_variant(lambda i, s: P.Zw(base(i))); out["time " + lab] = r; print("time", lab, json.dumps(r), flush=True)
json.dump(out, open("/home/claude/nyl-strikes/research/overnight_combo_results.json", "w"), indent=1)
