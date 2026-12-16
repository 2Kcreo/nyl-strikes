"""Wide-zone test: 10 / 20 / 40-pt zones (singles half). Where inside the zone does price turn?
Approach = price walks into a zone from outside. Turn = price comes back 15 NQ pts off its deepest point
before crossing the far edge. Depth = where the deepest point sat: 0 = near edge, 0.5 = middle, 1 = far edge.
Compared to the same zones shifted 15-60 pts (10 shifts)."""
import sys, json, numpy as np
sys.argv = [sys.argv[0]]
from opt_lib import D, groups, SH
SHF = SH[:10]

def zones(d, half_st):
    out = []
    for g in groups(d):
        c = float(np.mean([x[0] for x in g])); h = (half_st if len(g) >= 2 else half_st / 2) * d["u"] / 10
        out.append((c - h, c + h))
    out.sort(); m = []
    for a, b in out:                       # merge overlaps = what you see on the chart
        if m and a <= m[-1][1]: m[-1] = (m[-1][0], max(m[-1][1], b))
        else: m.append((a, b))
    return m

def run(d, Z, off):
    px = d["px"][5:]; u = d["u"]; rev = 1.5 * u
    res = []; inside_min = 0
    for a, b in Z:
        a += off; b += off
        if b < px.min() - 3 * u or a > px.max() + 3 * u: continue
        inz = (px >= a) & (px <= b); inside_min += inz.sum()
        i = 1
        while i < len(px):
            if inz[i] and not inz[i - 1]:
                frm = 1 if px[i - 1] > b else -1          # 1 = came from above (support test)
                ext = px[i]; out = None; j = i
                while j < len(px):
                    p = px[j]
                    if frm == 1:
                        ext = min(ext, p)
                        if p < a: out = ("break", 1.0); break
                        if p - ext >= rev: out = ("turn", (b - ext) / (b - a)); break
                    else:
                        ext = max(ext, p)
                        if p > b: out = ("break", 1.0); break
                        if ext - p >= rev: out = ("turn", (ext - a) / (b - a)); break
                    j += 1
                if out: res.append(out)
                while j < len(px) and inz[j]: j += 1      # wait to leave before next approach
                i = j + 1
            else: i += 1
    return res, inside_min

def summ(R):
    n = len(R)
    if not n: return dict(n=0)
    t = [x[1] for x in R if x[0] == "turn"]
    return dict(n=n, near=sum(x < 1/3 for x in t) / n, mid=sum(1/3 <= x < 2/3 for x in t) / n,
                far=sum(x >= 2/3 for x in t) / n, brk=sum(x[0] == "break" for x in R) / n)

out = {}
for full in (5, 10, 20, 40):
    A, S, cov, covS, nz = [], [], 0, 0, []
    for d in D:
        Z = zones(d, full / 2); nz.append(len(Z))
        r, m = run(d, Z, 0.0); A += r; cov += m / (len(d["px"]) - 5)
        for off in SHF:
            r2, m2 = run(d, Z, off * d["u"]); S += r2; covS += m2 / (len(d["px"]) - 5) / len(SHF)
    a, s = summ(A), summ(S)
    row = dict(stack_width=full, single_width=full / 2, zones_after_merge=round(np.mean(nz), 1),
               approaches_per_day=round(a["n"] / len(D), 1), time_inside_pct=round(100 * cov / len(D), 1),
               real={k: round(100 * v, 1) if k != "n" else v for k, v in a.items()},
               shifted={k: round(100 * v, 1) if k != "n" else v for k, v in s.items()})
    out[full] = row; print(json.dumps(row), flush=True)
json.dump(out, open("research/zone_width_results.json", "w"), indent=1)
