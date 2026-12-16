"""Can the VP levels get better? ~45 variants on Creo's NQ tape. Picked on the first half of the days (Nov 2024 - Sep 2025),
then checked on the second half (Sep 2025 - Jul 2026) so a lucky setting can't fool us. Same scoring as vp_test.py."""
import json, sys, numpy as np
sys.argv = ['x']
exec(open('/home/claude/tape/vp_test.py').read().split('if __name__')[0])

def analyze2(m, win=6, maxh=2, maxl=2, hmin=0.40, lmax=0.30, edge=0.55, smooth=2, kinds=("edge", "lvn")):
    out = []
    if not m: return out
    ks = sorted(m); kmin, kmax = ks[0], ks[-1]; n = kmax - kmin + 1
    raw = np.zeros(n)
    for k, v in m.items(): raw[k - kmin] = v
    cs = np.concatenate([[0], np.cumsum(raw)])
    lo_i = np.maximum(0, np.arange(n) - smooth); hi_i = np.minimum(n, np.arange(n) + smooth + 1)
    sm = (cs[hi_i] - cs[lo_i]) / (hi_i - lo_i)
    poc = sm.max(); pi = int(np.argmax(raw))
    if "poc" in kinds: out.append((kmin + pi) * 2.0 + 1.0)
    if "va" in kinds:   # 70% value area around the POC
        tot = raw.sum(); a = b = pi; acc = raw[pi]
        while acc < 0.7 * tot and (a > 0 or b < n - 1):
            up = raw[b + 1] if b < n - 1 else -1; dn = raw[a - 1] if a > 0 else -1
            if up >= dn: b += 1; acc += raw[b]
            else: a -= 1; acc += raw[a]
        out += [(kmin + b + 1) * 2.0, (kmin + a) * 2.0]
    if not ({"edge", "peak", "lvn"} & set(kinds)): return out
    from numpy.lib.stride_tricks import sliding_window_view
    pad = np.concatenate([np.full(win, -np.inf), sm, np.full(win, -np.inf)])
    padn = np.concatenate([np.full(win, np.inf), sm, np.full(win, np.inf)])
    wmax = sliding_window_view(pad, 2 * win + 1).max(1); wmin = sliding_window_view(padn, 2 * win + 1).min(1)
    pre = np.maximum.accumulate(sm); suf = np.maximum.accumulate(sm[::-1])[::-1]
    hI = [i for i in range(n) if sm[i] >= wmax[i] and sm[i] >= poc * hmin and not any(sm[j] == sm[i] for j in range(max(0, i - win), i))]
    lI = [i for i in range(n) if sm[i] <= wmin[i] and i - win >= 0 and i + win <= n - 1 and pre[i] >= poc * hmin and suf[i] >= poc * hmin
          and sm[i] <= poc * lmax and not any(sm[j] == sm[i] for j in range(max(0, i - win), i))]
    for pk in sorted(hI, key=lambda i: -sm[i])[:maxh]:
        if "peak" in kinds: out.append((kmin + pk) * 2.0 + 1.0)
        if "edge" in kinds:
            thr = sm[pk] * edge; up = pk; dn = pk
            while up + 1 <= n - 1 and sm[up + 1] >= thr: up += 1
            while dn - 1 >= 0 and sm[dn - 1] >= thr: dn -= 1
            out += [(kmin + up + 1) * 2.0, (kmin + dn) * 2.0]
    if "lvn" in kinds: out += [(kmin + i) * 2.0 + 1.0 for i in sorted(lI, key=lambda i: sm[i])[:maxl]]
    return out

def comp(i, L, rth=False):
    return merge([D[DAYS[j]]["rvol" if rth else "vol"] for j in range(i - L, i)])

def variants(i):
    x = D[DAYS[i]]; on = list(x["on"]) if x.get("on") else []
    V = {}
    c = {L: comp(i, L) for L in (2, 3, 5, 7, 10, 14, 20)}
    base = lambda **kw: analyze2(c[3], **kw) + analyze2(c[7], **kw)
    V["CURRENT BEST: ON + 3D + 7D nodes"] = on + base()
    for L in (2, 3, 5, 7, 10, 14, 20): V[f"{L}-day nodes only"] = analyze2(c[L])
    for L in (3, 7, 14):
        V[f"{L}-day HVN edges only"] = analyze2(c[L], kinds=("edge",))
        V[f"{L}-day HVN peaks only"] = analyze2(c[L], kinds=("peak",))
        V[f"{L}-day LVNs only"] = analyze2(c[L], kinds=("lvn",))
        V[f"{L}-day POC"] = analyze2(c[L], kinds=("poc",))
        V[f"{L}-day value area high/low"] = analyze2(c[L], kinds=("va",))
    for e in (0.40, 0.70): V[f"ON + 3D + 7D, edge at {int(e*100)}%"] = on + base(edge=e)
    for w in (4, 10): V[f"ON + 3D + 7D, node window {w}"] = on + base(win=w)
    for mh in (1, 3): V[f"ON + 3D + 7D, {mh} HVN + {mh} LVN per profile"] = on + base(maxh=mh, maxl=mh)
    V["ON + 3D + 7D, RTH-only profiles"] = on + analyze2(comp(i, 3, True)) + analyze2(comp(i, 7, True))
    V["ON + 3D + 7D + 14D"] = on + base() + analyze2(c[14])
    V["ON + 3D + 7D + 20D"] = on + base() + analyze2(c[20])
    V["ON + 5D + 10D"] = on + analyze2(c[5]) + analyze2(c[10])
    V["ON + 3D + 14D"] = on + analyze2(c[3]) + analyze2(c[14])
    V["Overnight high/low only"] = on
    if on: V["Overnight midpoint"] = [(on[0] + on[1]) / 2]
    # naked POCs: daily POCs of the last 10 days not traded through since (up to today's 9:30)
    nk = []
    for j in range(i - 10, i):
        m = D[DAYS[j]]["vol"]
        if not m: continue
        pk = max(m, key=m.get) * 2.0 + 1.0
        later = [D[DAYS[q]] for q in range(j + 1, i)]
        hit = any(q["lo"] <= pk <= q["hi"] for q in later) or (x.get("on") and x["on"][1] <= pk <= x["on"][0])
        if not hit: nk.append(pk)
    V["Naked POCs (last 10 days)"] = nk
    p1 = D[DAYS[i - 1]]
    if p1.get("rhi"): V["Prior RTH high/low"] = [p1["rhi"], p1["rlo"]]
    wk = [D[DAYS[j]] for j in range(i - 5, i)]; V["Prior 5-day high/low"] = [max(q["hi"] for q in wk), min(q["lo"] for q in wk)]
    V["ON + 3D + 7D + naked POCs"] = on + base() + nk
    return V

rows = {}
for i in range(20, len(DAYS)):
    d = DAYS[i]; x = D[d]
    if "close" not in x: continue
    px = x["close"]; tt = {"t15": zigzag(px, 15), "t30": zigzag(px, 30)}
    for name, lv in variants(i).items():
        Zs = zones(lv); inplay = sum(1 for c_, h in Zs if px.min() - 20 <= c_ <= px.max() + 20)
        for tk in tt:
            c_, e = score(px, Zs, tt[tk]); rows.setdefault(name, {}).setdefault(tk, []).append((d, len(tt[tk]), c_[0], c_[1:].mean(), e[0], e[1:].mean(), inplay))
    if i % 100 == 0: print(i, flush=True)
SPLIT = "2025-09-15"
def lift(R):
    A = np.array([r[1:] for r in R], float)
    if A[:, 3].sum() == 0 or A[:, 4].sum() == 0: return None
    return (A[:, 1].sum() / A[:, 3].sum()) / (A[:, 2].sum() / A[:, 4].sum())
out = []
for name, tks in rows.items():
    o = dict(set=name, zones=round(np.mean([r[6] for r in tks["t15"]]), 1))
    for part, f in (("in", lambda r: r[0] < SPLIT), ("out", lambda r: r[0] >= SPLIT)):
        ls = [lift([r for r in tks[tk] if f(r)]) for tk in ("t15", "t30")]
        o[part] = round(np.mean([l for l in ls if l]), 3) if all(ls) else None
    o["all"] = round(np.mean([lift(tks[tk]) for tk in ("t15", "t30")]), 3)
    out.append(o)
out.sort(key=lambda o: -(o["in"] or 0))
for o in out: print(f"{o['set']:<48} zones {o['zones']:>5}  first half {o['in']}  second half {o['out']}  all {o['all']}")
json.dump(out, open("/home/claude/nyl-strikes/research/vp_opt_results.json", "w"), indent=1)
