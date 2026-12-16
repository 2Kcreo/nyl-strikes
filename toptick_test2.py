"""Which level type top/bottom ticks most? Swing highs/lows (15 NQ pts) landing within 1 / 2 NQ pts of a line,
per source, vs the same lines moved 15-60 pts. Also the day's high and low."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
exec(open("ndx_zone_test.py").read().split("res = []")[0], globals())
SHF = L.SH[:10]
def src_lines(names, layer=12, pred=None):
    def fn(d):
        out = []
        for s in names:
            for x, lay in d["lv"][s]:
                if s != "NN" and lay > layer: continue
                out.append(float(x))
        return out
    return fn
def r100(d): return [q for q, k in d["nnk"] if k % 100 == 0]
SETS = [("NYL NDX strikes", src_lines(["NN"])), ("NYL NDX round 100s", r100),
        ("NYL QQQ strikes", src_lines(["NQ"])), ("IV walls QQQ", src_lines(["IQ"])), ("IV walls NDX", src_lines(["IN"])),
        ("NDX-led (new setting)", lambda d: [c for c, h in ndx_led(d, 5, 2.5)]),
        ("All 4 (old setup)", src_lines(ALL))]
out = []
for name, fn in SETS:
    row = dict(lines=name)
    for tol in (1.0, 2.0):
        rt = st = rd = sd = nt = nl = 0
        for d in L.D:
            k = 10 / d["u"]; ls = np.array(fn(d)) * k
            lo, hi = d["px"][5:].min() * k - 20, d["px"][5:].max() * k + 20
            nl += ((ls >= lo) & (ls <= hi)).sum() if len(ls) else 0
            if not len(ls): continue
            T = np.array([p for _, p, _ in d["t15"]]) * k; nt += len(T)
            hl = np.array([d["px"][5:].max(), d["px"][5:].min()]) * k
            hit = lambda a, off: int((np.abs(a[:, None] - (ls[None, :] + off)) <= tol).any(1).sum()) if len(a) else 0
            rt += hit(T, 0); st += np.mean([hit(T, o * 10) for o in SHF]); rd += hit(hl, 0); sd += np.mean([hit(hl, o * 10) for o in SHF])
        nd = len(L.D)
        row.update({"lines_in_play": round(nl / nd, 1), f"tt{tol:g}_per_day": round(rt / nd, 2), f"tt{tol:g}_random": round(st / nd, 2),
                    f"tt{tol:g}_lift": round(rt / st, 3) if st else None, f"hilo{tol:g}_pct": round(100 * rd / (2 * nd), 1),
                    f"hilo{tol:g}_random": round(100 * sd / (2 * nd), 1)})
    print(json.dumps(row), flush=True); out.append(row)
json.dump(out, open("research/toptick2_results.json", "w"), indent=1)
