"""Do the levels work in the Asia (18:00-02:00 ET) and London (02:00-08:00 ET) sessions? Same scoring as vp_test
(turns inside zones / zone entries, vs the same zones moved 15-60 pts), on 1-minute closes of each session."""
import json, sys, numpy as np, datetime as dt
sys.argv = ["x"]; import vp_test as V
D, DAYS, Z = V.D, V.DAYS, V.Z
WIN = {"Asia": (0, 480), "London": (480, 840)}

def comps(i, sess):
    d, p = DAYS[i], DAYS[i - 1]; x, y = D[d], D[p]
    if i < 8 or "close" not in y: return None
    if (dt.date.fromisoformat(d) - dt.date.fromisoformat(p)).days > 4: return None
    pr = [D[DAYS[j]] for j in range(i - 7, i)]
    C = {}
    C["Prior RTH high / low"] = [y["rhi"], y["rlo"]]
    C["Prior 4pm close"] = [y["close"][-1]]
    C["Prior full-day high / low"] = [y["hi"], y["lo"]]
    C["Prior day POC"] = [p_ for _, p_ in V.analyze(y["vol"], True, False)]
    C["Prior RTH POC"] = [p_ for _, p_ in V.analyze(y["rvol"], True, False)]
    n1 = V.analyze(y["vol"], False, True); n3 = V.analyze(V.merge([q["vol"] for q in pr[-3:]]), False, True)
    n7 = V.analyze(V.merge([q["vol"] for q in pr]), False, True)
    C["1-day nodes"] = [q for _, q in n1]; C["3-day nodes"] = [q for _, q in n3]; C["7-day nodes"] = [q for _, q in n7]
    C["3+7-day LVNs only"] = [q for t, q in n3 + n7 if t == "lvn"]
    C["3+7-day HVN edges only"] = [q for t, q in n3 + n7 if t == "hvn"]
    a, b = WIN[sess]; px = x["gclose"][a:b]
    lo, hi = px.min() - 300, px.max() + 300
    C["Round 100s"] = list(np.arange(np.ceil(lo / 100) * 100, hi, 100))
    C["Round 50s"] = list(np.arange(np.ceil(lo / 50) * 50, hi, 50))
    if sess == "London":
        ah, al = x["ghi"][:480].max(), x["glo"][:480].min()
        C["Asia high / low"] = [ah, al]; C["Asia midpoint"] = [(ah + al) / 2]
    zp, zd = Z.get(p), Z.get(d)
    if zp and zd:
        r_prev = y["close"][1] / zp["S"]              # the ratio that was locked on yesterday's chart
        C["NDX-led (yesterday's levels)"] = ("raw", [(c * r_prev, 5.0 if s else 2.5) for c, s in zp["zones"]])
        C["NDX-led (today's - NOT available overnight)"] = ("raw", [(c * r_prev, 5.0 if s else 2.5) for c, s in zd["zones"]])
    return d, px, C

def as_zones(lv):
    return lv[1] if isinstance(lv, tuple) else V.zones(lv)

def run(sess, sets_fn, th=(10, 15, 30)):
    rows = {}
    for i in range(len(DAYS)):
        r = comps(i, sess)
        if not r: continue
        d, px, C = r
        if np.ptp(px) < 10: continue
        tt = {t: V.zigzag(px, t) for t in th}
        for name, Zs in sets_fn(C).items():
            if not Zs: continue
            inplay = sum(1 for c, h in Zs if px.min() - 20 <= c <= px.max() + 20)
            for t in th:
                c, e = V.score(px, Zs, tt[t], 5)
                rows.setdefault((name, t), []).append((d, len([1 for j, _ in tt[t] if j >= 5]), c[0], c[1:].mean(), e[0], e[1:].mean(), inplay))
    return rows

def summarise(rows, seed=9):
    out = []; b = np.random.default_rng(seed)
    for (name, t), R in rows.items():
        A = np.array([r[1:] for r in R], float); half = len(A) // 2
        def st(A):
            pr, prs = A[:, 1].sum() / max(1, A[:, 3].sum()), A[:, 2].sum() / max(1, A[:, 4].sum())
            return pr, prs
        pr, prs = st(A); bl = []
        for _ in range(300):
            s = st(A[b.integers(0, len(A), len(A))]); bl.append(s[0] / s[1] if s[1] else np.nan)
        h1, h2 = st(A[:half]), st(A[half:])
        out.append(dict(set=name, turns=t, days=len(A), zones_in_play=round(A[:, 5].mean(), 1), entries_per_day=round(A[:, 3].mean(), 1),
                        hold=round(100 * pr, 1), hold_random=round(100 * prs, 1), lift=round(pr / prs - 1, 3) if prs else None,
                        ci=[round(np.nanpercentile(bl, 5) - 1, 3), round(np.nanpercentile(bl, 95) - 1, 3)],
                        halves=[round(h1[0] / h1[1] - 1, 3) if h1[1] else None, round(h2[0] / h2[1] - 1, 3) if h2[1] else None]))
    return out

if __name__ == "__main__":
    res = {}
    for sess in WIN:
        rows = run(sess, lambda C: {k: as_zones(v) for k, v in C.items()})
        res[sess] = summarise(rows)
        for o in sorted(res[sess], key=lambda o: (o["turns"], -(o["lift"] or -9))):
            print(sess, json.dumps(o), flush=True)
    json.dump(res, open("/home/claude/nyl-strikes/research/overnight_results.json", "w"), indent=1)
