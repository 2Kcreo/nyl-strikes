"""(1) Best zone size for the NDX-led levels, (2) where exactly turns happen around NDX strikes,
(3) more QQQ ideas not tested before. 2 years, same method (vs the same zones shifted 15-60 pts)."""
import json, sys, numpy as np
from pathlib import Path
sys.argv = [sys.argv[0]]
import opt_lib as L

keep = []
prev = None
for d in L.D:
    f = Path(f"research/ndxnyl/{d['day']}.json")
    d["prevcand"] = prev; prev = d["cand"]
    if not f.exists() or not d["wn"]: continue
    n = json.loads(f.read_text()); d["nr"] = n["ratio"]
    d["nnk"] = [(s["qqq"], s["k"]) for s in n["strikes"]]
    d["lv"] = {"NQ": [(k, dens) for k, dens, nt in d["nyl"]], "NN": [(q, 0) for q, k in d["nnk"]],
               "IQ": [(k, l) for k, s, sc, l in d["wq"]], "IN": [(k, l) for k, s, sc, l in d["wn"]]}
    j = json.loads(Path(f"research/ivlong/{d['day']}.json").read_text()); d["flip"] = j.get("flip") or []
    keep.append(d)
L.D[:] = keep
print("days", len(L.D), flush=True)
ALL = ["NQ", "NN", "IQ", "IN"]

def ndx_led(d, st, sg, only_round=False):
    """NDX-led zones centred on the NDX strike. st / sg = half width in NQ pts for stacks / singles."""
    u = d["u"]; pts = []
    for s in ALL:
        for k, lay in d["lv"][s]:
            if s != "NN" and lay > 12: continue
            pts.append((float(k), s))
    pts.sort(); out = []; a = 0
    rset = {q for q, k in d["nnk"] if k % 100 == 0}
    while a < len(pts):
        b = a
        while b + 1 < len(pts) and pts[b + 1][0] - pts[b][0] <= 0.5 * u: b += 1
        g = pts[a:b + 1]; nn = [x[0] for x in g if x[1] == "NN"]
        if nn and (not only_round or any(x in rset for x in nn)):
            out.append((float(np.mean(nn)), (st if len(g) >= 2 else sg) * u / 10))
        a = b + 1
    return out

res = []
# (1) zone sizes
for st, sg in ((1, 1), (2.5, 1.25), (2.5, 2.5), (5, 2.5), (5, 5), (7.5, 3.75), (10, 5)):
    for tk in ("t15", "t30"):
        r = L.evaluate(f"NDX-led zones stacks +/-{st} singles +/-{sg}", lambda d, a=st, b=sg: ndx_led(d, a, b), tk); r["part"] = "size"; res.append(r)

# (2) where do turns happen around NDX-led centres (and round 100s)
SHF = L.SH[:10]
for name, fn in (("all NDX-led", lambda d: ndx_led(d, 5, 2.5)), ("NDX round 100s", lambda d: ndx_led(d, 5, 2.5, True))):
    real, sh = [], []
    for d in L.D:
        k = 10 / d["u"]; ls = np.array([c for c, h in fn(d)]) * k
        if not len(ls): continue
        for _, p, s in d["t15"]:
            p *= k
            for off, bk in [(0, real)] + [(o * 10, sh) for o in SHF]:
                dd = p - (ls + off); j = np.argmin(np.abs(dd))
                if abs(dd[j]) <= 10: bk.append(dd[j] * s)
    real, sh = np.array(real), np.array(sh)
    bins = [-10, -7.5, -5, -2.5, 0, 2.5, 5, 7.5, 10.01]
    row = dict(set="turn spread around " + name, part="spread", n=len(real),
               real=(np.histogram(real, bins)[0] / len(real) * 100).round(1).tolist(),
               shifted=(np.histogram(sh, bins)[0] / len(sh) * 100).round(1).tolist(),
               within_2_5=round(100 * (np.abs(real) <= 2.5).mean(), 1), within_2_5_sh=round(100 * (np.abs(sh) <= 2.5).mean(), 1))
    print(json.dumps(row), flush=True); res.append(row)

# (3) new QQQ ideas
Z = lambda d, ks, h=2.5: [(float(k), h * d["u"] / 10) for k in ks]
def cand(d): return d["cand"]
def pin(d, n=3):
    c = cand(d); v = np.minimum(c.oi_call, c.oi_put); return Z(d, c.k[np.argsort(-v.to_numpy())[:n]])
def maxpain(d):
    c = cand(d); ks = c.k.to_numpy(); oc, op = c.oi_call.to_numpy(), c.oi_put.to_numpy()
    pain = [np.sum(oc * np.maximum(x - ks, 0)) + np.sum(op * np.maximum(ks - x, 0)) for x in ks]
    return Z(d, [ks[int(np.argmin(pain))]])
def fresh(d, n=3):
    if d["prevcand"] is None: return []
    c = cand(d).set_index("k"); p = d["prevcand"].set_index("k")
    ch = (c.oi_call + c.oi_put) - (p.oi_call + p.oi_put).reindex(c.index).fillna(0)
    return Z(d, ch.sort_values(ascending=False).index[:n])
def first_nyl(d):
    ks = sorted(k for k, de, nt in d["nyl"] if de <= 12); S = d["S"]
    up = [k for k in ks if k > S]; dn = [k for k in ks if k < S]
    return Z(d, ([min(up)] if up else []) + ([max(dn)] if dn else []))
def big_oi_side(d, n=2):
    c = cand(d); S = d["S"]; up = c[c.k > S].sort_values("oi_call", ascending=False).k[:n]; dn = c[c.k < S].sort_values("oi_put", ascending=False).k[:n]
    return Z(d, list(up) + list(dn))
def put_above_call_below(d, n=2):          # the "wrong side" OI (often hedges) as a contrast
    c = cand(d); S = d["S"]; up = c[c.k > S].sort_values("oi_put", ascending=False).k[:n]; dn = c[c.k < S].sort_values("oi_call", ascending=False).k[:n]
    return Z(d, list(up) + list(dn))
QS = [("QQQ gamma flip", lambda d: Z(d, d["flip"][:1])),
      ("QQQ pin strikes (top 3 balanced call+put OI)", pin),
      ("QQQ max pain", maxpain),
      ("QQQ biggest new OI since yesterday (top 3)", fresh),
      ("First NYL QQQ strike above + below the open", first_nyl),
      ("QQQ call-OI wall above + put-OI wall below (top 2)", big_oi_side),
      ("QQQ put-OI above + call-OI below (top 2)", put_above_call_below),
      ("QQQ gamma flip + NDX-led", lambda d: ndx_led(d, 5, 2.5) + Z(d, d["flip"][:1], 5))]
for name, fn in QS:
    for tk in ("t15", "t30"):
        r = L.evaluate(name, fn, tk); r["part"] = "qqq"; res.append(r)
json.dump(res, open("research/ndx_zone_results.json", "w"), indent=1)
