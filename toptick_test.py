"""How often does a line 'top/bottom tick' (swing high/low within 1 or 2 NQ pts of a line) - real lines vs the same lines moved."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
src = open("ndx_zone_test.py").read().split("res = []")[0]
exec(src, globals())
SHF = L.SH[:10]
out = {}
for name, fn in (("NDX-led lines", lambda d: ndx_led(d, 5, 2.5)), ("All 4 (old setup)", None)):
    for tol in (1.0, 2.0):
        r_turn, s_turn, r_day, s_day, n_turn = 0, 0, 0, 0, 0
        for d in L.D:
            k = 10 / d["u"]
            if fn: ls = np.array([c for c, h in fn(d)]) * k
            else:
                pts = sorted(float(x) for s in ALL for x, lay in d["lv"][s] if s == "NN" or lay <= 12)
                ls = np.array(pts) * k
            if not len(ls): continue
            T = np.array([p for _, p, _ in d["t15"]]) * k; n_turn += len(T)
            hl = np.array([d["px"][5:].max(), d["px"][5:].min()]) * k
            hit = lambda arr, off: int((np.abs(arr[:, None] - (ls[None, :] + off)) <= tol).any(1).sum()) if len(arr) else 0
            r_turn += hit(T, 0); s_turn += np.mean([hit(T, o * 10) for o in SHF])
            r_day += hit(hl, 0); s_day += np.mean([hit(hl, o * 10) for o in SHF])
        nd = len(L.D)
        row = dict(lines=name, within=tol, toptick_turns_per_day=round(r_turn / nd, 2), random_lines=round(s_turn / nd, 2),
                   pct_turns=round(100 * r_turn / n_turn, 1), pct_turns_random=round(100 * s_turn / n_turn, 1),
                   day_hi_lo_pct=round(100 * r_day / (2 * nd), 1), day_hi_lo_random=round(100 * s_day / (2 * nd), 1))
        print(json.dumps(row), flush=True); out[f"{name}|{tol}"] = row
json.dump(out, open("research/toptick_results.json", "w"), indent=1)
