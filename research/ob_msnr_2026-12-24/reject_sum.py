import numpy as np, pickle, json, itertools
R, meta, FAMS = pickle.load(open("reject_rows.pkl", "rb"))
day = np.array([m[0] for m in meta]); fam = np.array([m[1] for m in meta])
k, tn, mi, sp, cf, w, o10, o20 = R.T
days = np.unique(day); MID = days[len(days) // 2]; first = day < MID
dayi = np.searchsorted(days, day)
b = np.random.default_rng(3)
def rate(mask, o):
    m = mask & (o != 0)
    return (o[m] == 1).mean() if m.any() else np.nan, int(m.sum())
def compare(mask, o, boot=300):
    real = mask & (k == 0); rnd = mask & (k > 0)
    rr, nr = rate(real, o); rs, ns = rate(rnd, o)
    # day bootstrap of the difference
    dr = np.bincount(dayi[real & (o == 1)], minlength=len(days)); nr_ = np.bincount(dayi[real & (o != 0)], minlength=len(days))
    ds = np.bincount(dayi[rnd & (o == 1)], minlength=len(days)); ns_ = np.bincount(dayi[rnd & (o != 0)], minlength=len(days))
    diffs = []
    for _ in range(boot):
        ix = b.integers(0, len(days), len(days))
        a1, a2, s1, s2 = dr[ix].sum(), nr_[ix].sum(), ds[ix].sum(), ns_[ix].sum()
        if a2 and s2: diffs.append(a1 / a2 - s1 / s2)
    return dict(n=nr, reject=round(100 * rr, 1), random=round(100 * rs, 1), diff=round(100 * (rr - rs), 1),
                ci=[round(100 * np.percentile(diffs, 5), 1), round(100 * np.percentile(diffs, 95), 1)] if diffs else None)
out = {"period": [days[0], days[-1]], "days": len(days), "split": MID}
buckets = {"touch": [("1st touch", tn == 1), ("2nd touch", tn == 2), ("3rd+ touch", tn >= 3)],
           "time": [("9:35-10:00", mi < 30), ("10:00-10:30", (mi >= 30) & (mi < 60)), ("10:30-11:00", (mi >= 60) & (mi < 90)), ("11:00-11:55", mi >= 90)],
           "speed": [("slow approach (<10 pts in 10 min)", sp < 10), ("medium (10-30)", (sp >= 10) & (sp < 30)), ("fast (30+)", sp >= 30)],
           "confluence": [("no other family", cf == 0), ("1 other family", cf == 1), ("2+ other families", cf >= 2)]}
print("== overall rejection rate by family (X = 10 pts / 20 pts)")
out["by_family"] = {}
for f in FAMS:
    m = fam == f
    a, c = compare(m, o10), compare(m, o20); out["by_family"][f] = {"x10": a, "x20": c}
    print(f"  {f:30} 10pt: {a['reject']}% vs random {a['random']}%  ({a['diff']:+} {a['ci']}) n {a['n']} | 20pt: {c['reject']}% vs {c['random']}% ({c['diff']:+} {c['ci']})")
print("\n== all families pooled, by condition (X = 10)")
out["by_condition"] = {}
for g, L in buckets.items():
    for nm, m in L:
        a = compare(m, o10); out["by_condition"][nm] = a
        print(f"  {nm:38} {a['reject']}% vs random {a['random']}% ({a['diff']:+} {a['ci']}) n {a['n']}")
# --- optimisation: every family x up to two conditions; pick on the first half, check on the second
cands = []
conds = [(g, nm, m) for g, L in buckets.items() for nm, m in L]
for f in FAMS:
    fm = fam == f
    cands.append((f, "all touches", fm))
    for g, nm, m in conds: cands.append((f, nm, fm & m))
    for (g1, n1, m1), (g2, n2, m2) in itertools.combinations(conds, 2):
        if g1 != g2: cands.append((f, f"{n1} + {n2}", fm & m1 & m2))
print("\ncandidates tried:", len(cands))
def quick(mask, o, half):
    hm = first if half == 1 else ~first
    r, n = rate(mask & (k == 0) & hm, o); s, _ = rate(mask & (k > 0) & hm, o); return r - s, r, n
res = []
for f, nm, m in cands:
    d1, r1, n1 = quick(m, o10, 1)
    if n1 < 150 or np.isnan(d1): continue
    d2, r2, n2 = quick(m, o10, 2)
    res.append((d1, d2, r1, r2, n1, n2, f, nm))
res.sort(key=lambda x: -x[0])
print("\n== top 15 by FIRST-half edge in rejection rate (10 pt), then their SECOND-half result")
for d1, d2, r1, r2, n1, n2, f, nm in res[:15]:
    print(f"  {f[:24]:24} | {nm[:60]:60} 1st half {100*r1:.1f}% ({100*d1:+.1f} vs random, n {n1})  -> 2nd half {100*r2:.1f}% ({100*d2:+.1f}, n {n2})")
a = np.array([[x[0], x[1]] for x in res])
print("\ncorrelation first-half vs second-half edge across", len(res), "candidates:", round(np.corrcoef(a.T)[0, 1], 2))
print("mean 2nd-half edge of top 15:", round(100 * a[:15, 1].mean(), 1), " of all:", round(100 * a[:, 1].mean(), 1))
out["optimisation"] = dict(tried=len(cands), kept=len(res), corr=float(np.corrcoef(a.T)[0, 1]),
                           top15=[dict(family=x[6], filter=x[7], first_half_reject=round(100 * x[2], 1), first_edge=round(100 * x[0], 1), n1=x[4],
                                       second_half_reject=round(100 * x[3], 1), second_edge=round(100 * x[1], 1), n2=x[5]) for x in res[:15]])
# the most consistent candidates: positive edge in both halves, ranked by the smaller of the two
cons = sorted([x for x in res if x[1] > 0 and x[0] > 0 and x[5] >= 150], key=lambda x: -min(x[0], x[1]))[:10]
print("\n== most consistent (edge in BOTH halves, ranked by the weaker half)")
for d1, d2, r1, r2, n1, n2, f, nm in cons:
    print(f"  {f[:24]:24} | {nm[:60]:60} {100*r1:.1f}% / {100*r2:.1f}%  edge {100*d1:+.1f} / {100*d2:+.1f}  n {n1}/{n2}")
out["consistent"] = [dict(family=x[6], filter=x[7], reject=[round(100 * x[2], 1), round(100 * x[3], 1)], edge=[round(100 * x[0], 1), round(100 * x[1], 1)], n=[x[4], x[5]]) for x in cons]
json.dump(out, open("reject_results.json", "w"), indent=1, default=float)
