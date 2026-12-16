"""Which level source is best? Live NYL site levels (Aug 3 - Nov 17 2026, the days with a minute path).
Each source is scored vs the SAME zones shifted 15-60 NQ pts (lift 1.00 = location doesn't matter).
Zones: stacks +/-5 NQ pts, singles +/-2.5 (stacks = 2+ levels within 5 pts)."""
import json, os, sys
import numpy as np
sys.argv = [sys.argv[0]]
import opt_lib as L

def load(day):
    f = f"docs/data/{day}.json"
    if not os.path.exists(f): return None
    d = json.load(open(f))
    ivf = next((p for p in (f"docs/data/ivwalls/{day}.json", f"research/ivwalls/{day}.json") if os.path.exists(p)), None)
    if not ivf: return None
    v = json.load(open(ivf)); nr = (d.get("ndx") or {}).get("ratio")
    it = {"NQ": [(s["k"], s["dens"]) for s in d["strikes"]],
          "NN": [(s["qqq"], 0) for s in (d.get("ndx") or {}).get("strikes", []) if s.get("qqq")],
          "IQ": [(l["k"], l.get("layer", 20)) for l in v.get("levels", [])],
          "IN": [(l.get("qqq") or (l["k"] / nr if nr else None), l.get("layer", 20)) for l in v.get("ndx_levels", [])]}
    it["IN"] = [x for x in it["IN"] if x[0]]
    return it

def build(d, srcs, layer, mode):
    """mode: 'all' = stacks + singles, 'stacks' = stacks only, 'singles' = singles only."""
    u = d["u"]; pts = []
    for s in srcs:
        for k, lay in d["lv"][s]:
            if s in ("NQ", "IQ", "IN") and lay > layer: continue
            pts.append(float(k))
    pts.sort(); out = []; a = 0; tol = 0.5 * u
    while a < len(pts):
        b = a
        while b + 1 < len(pts) and pts[b + 1] - pts[b] <= tol: b += 1
        g = pts[a:b + 1]
        if len(g) >= 2 and mode in ("all", "stacks"): out.append((float(np.mean(g)), 0.5 * u))
        if len(g) == 1 and mode in ("all", "singles"): out.append((g[0], 0.25 * u))
        a = b + 1
    return out

def main():
    keep = []
    for d in L.D:
        lv = load(d["day"])
        if lv: d["lv"] = lv; keep.append(d)
    L.D[:] = keep
    print("days", len(L.D), L.D[0]["day"], "->", L.D[-1]["day"], flush=True)

    SETS = [("NYL QQQ only", ["NQ"]), ("NYL NDX only", ["NN"]), ("IV walls QQQ only", ["IQ"]), ("IV walls NDX only", ["IN"]),
            ("NYL QQQ + NDX", ["NQ", "NN"]), ("IV walls QQQ + NDX", ["IQ", "IN"]),
            ("NYL QQQ+NDX + IV walls (all 4)", ["NQ", "NN", "IQ", "IN"])]
    res = []
    for layer in (12, 20):
        for name, srcs in SETS:
            for mode in ("all", "stacks"):
                if mode == "stacks" and len(srcs) == 1 and False: pass
                for tk in ("t15", "t30"):
                    r = L.evaluate(f"{name} | {mode} | L{layer}", lambda d, s=srcs, m=mode, la=layer: build(d, s, la, m), tk)
                    r.update(src=name, mode=mode, layer=layer); res.append(r)
    json.dump(res, open("research/source_test_results.json", "w"), indent=1)


if __name__ == "__main__":
    main()
