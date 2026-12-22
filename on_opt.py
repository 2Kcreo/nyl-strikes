"""Optimise volume-profile nodes for Asia / London. Pick on the first half of days, check on the second half."""
import json, sys, itertools, numpy as np
sys.argv = ["x"]; import vp_test as V, on_test as O
D, DAYS = V.D, V.DAYS
idx = [i for i in range(8, len(DAYS)) if O.comps(i, "Asia")]
MID = DAYS[idx[len(idx) // 2]]

def nodes(i, n, src, mh, ml):
    V.MAXH, V.MAXL = mh, ml
    pr = [D[DAYS[j]][src] for j in range(i - n, i)]
    return V.analyze(V.merge(pr), False, True)

def score_variant(get_levels, half_fn=None):
    """get_levels(i, sess) -> list of (centre, half). Returns {sess: {t: (lift_h1, lift_h2, lift_all, entries/day)}}"""
    out = {}
    for sess in O.WIN:
        a, b = O.WIN[sess]; acc = {}
        for i in idx:
            d = DAYS[i]; px = D[d]["gclose"][a:b]
            if np.ptp(px) < 10: continue
            Zs = get_levels(i, sess)
            if not Zs: continue
            for t in (15, 30):
                tt = V.zigzag(px, t); c, e = V.score(px, Zs, tt, 5)
                k = (t, d < MID); acc.setdefault(k, np.zeros(3)); acc[k] += [c[0], c[1:].mean() * e[0] / max(e[1:].mean(), 1e-9), e[0]]
        res = {}
        for t in (15, 30):
            h1, h2 = acc.get((t, True), np.ones(3)), acc.get((t, False), np.ones(3))
            res[t] = (round(h1[0] / h1[1] - 1, 3), round(h2[0] / h2[1] - 1, 3), round((h1[0] + h2[0]) / (h1[1] + h2[1]) - 1, 3), round((h1[2] + h2[2]) / len(idx), 1))
        out[sess] = res
    return out

def Zw(lv, w=None):
    z = V.zones(lv)
    return [(c, w if w else h) for c, h in z]

if __name__ == "__main__":
    results = []
    for n, src, (mh, ml), kind in itertools.product([2, 3, 4, 5, 7], ["vol", "rvol"], [(1, 1), (2, 2), (3, 3), (4, 4)], ["both", "lvn", "hvn"]):
        cache = {i: nodes(i, n, src, mh, ml) for i in idx}
        pick = lambda i, s: Zw([p for t, p in cache[i] if kind == "both" or t == kind])
        r = score_variant(pick)
        name = f"{n}D {'full-day' if src == 'vol' else 'RTH-only'} vol, {mh} HVN/{ml} LVN, {kind}"
        results.append(dict(name=name, n=n, src=src, mh=mh, ml=ml, kind=kind, **{s: r[s] for s in r}))
        print(name, json.dumps(r), flush=True)
    json.dump(results, open("/home/claude/nyl-strikes/research/overnight_opt_variants.json", "w"), indent=1)
