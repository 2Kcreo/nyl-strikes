"""Lines vs zones as a bounce trader would trade them (501 days, QQQ minute path in NQ points).
Every time price comes back to a level (after being 10+ pts away) we fade it: long from above, short from below.
Each style = where you enter + where the stop goes; target = 2.5R. Real levels vs the same levels shifted 15-60 pts."""
import json, sys, numpy as np
sys.argv = [sys.argv[0]]
import opt_lib as L
from stack_test import stacks
SHF = L.SH[:10]

def levels(d):
    out = []
    for g in stacks(L.items(d, 12, 12), 5.0 * d["u"] / 10):
        out.append((float(np.mean([x[0] for x in g])), len(g) >= 2))
    return out

# style: (name, entry offset from level toward price, stop distance beyond level, half used for singles scale)
# all in NQ points; for singles the zone numbers are halved (2.5 zone)
STYLES = [("Line, stop 5", 0, 5), ("Line, stop 10", 0, 10), ("Line, stop 15", 0, 15),
          ("Zone ±5: enter at edge, stop 2.5 past far edge", 5, 7.5),
          ("Zone ±5: enter at middle, stop 2.5 past far edge", 0, 7.5),
          ("Zone ±5: enter at edge, stop at middle", 5, 0.001)]

def sim(px, lvl, frm_edge, stop_beyond, R_mult=2.5, reset=10.0):
    """px in NQ pts. Returns list of R results for every fade of this level."""
    res = []; armed_dir = 0; n = len(px); i = 1
    while i < n:
        p0, p = px[i - 1], px[i]
        if armed_dir == 0:
            if p0 >= lvl + frm_edge + reset: armed_dir = 1        # far above -> next touch = long
            elif p0 <= lvl - frm_edge - reset: armed_dir = -1
            i += 1; continue
        ent = lvl + armed_dir * frm_edge
        if (armed_dir == 1 and p <= ent) or (armed_dir == -1 and p >= ent):
            stop = lvl - armed_dir * stop_beyond; risk = abs(ent - stop)
            if risk < 0.5: risk = 0.5; stop = ent - armed_dir * risk
            tgt = ent + armed_dir * R_mult * risk; r = None; j = i
            while j < n:
                q = px[j]
                if (armed_dir == 1 and q <= stop) or (armed_dir == -1 and q >= stop): r = -1.0; break
                if (armed_dir == 1 and q >= tgt) or (armed_dir == -1 and q <= tgt): r = R_mult; break
                j += 1
            if r is None: r = armed_dir * (px[-1] - ent) / risk               # flat at the close
            res.append(r); armed_dir = 0; i = j + 1
        else: i += 1
    return res

out = {}
for name, edge, stop in STYLES:
    for kind in ("stacks", "singles"):
        sc = 1.0 if kind == "stacks" else 0.5
        R, Rs = [], []
        for d in L.D:
            k = 10 / d["u"]; px = d["px"][5:] * k
            for c, st in levels(d):
                if st != (kind == "stacks"): continue
                cc = c * k
                if cc < px.min() - 60 or cc > px.max() + 60: continue
                R += sim(px, cc, edge * sc, stop * sc)
                for off in SHF: Rs += sim(px, cc + off * 10, edge * sc, stop * sc)
        R, Rs = np.array(R), np.array(Rs)
        row = dict(style=name, kind=kind, trades_per_day=round(len(R) / len(L.D), 1),
                   win=round(100 * (R >= 2.4).mean(), 1), win_shifted=round(100 * (Rs >= 2.4).mean(), 1),
                   avgR=round(R.mean(), 3), avgR_shifted=round(Rs.mean(), 3))
        print(json.dumps(row), flush=True); out[f"{name}|{kind}"] = row
json.dump(out, open("research/line_zone_results.json", "w"), indent=1)
