"""Volume-profile, session and round-number levels vs random, on Creo's NQ tape (~440 days, Nov 2024 - Jul 2026).
VP levels follow his 'VP Levels - HVN / LVN' Pine script with its default settings (2-pt rows, smoothing 2, node window 6,
2 HVNs + 2 LVNs per profile, HVN >= 40% / LVN <= 30% of POC, HVNs marked at their edges where volume falls below 55%,
1D / 3D / 7D profiles, prior day high / low / POC; delta areas from 4-pt rows, 1D + 3D, 1 of each type).
Differences: volume and delta come from the real trades (the script spreads 1-minute candle volume and estimates delta).
Scoring = the same as the NYL tests: zones +/-5 (2+ levels within 5 pts) / +/-2.5 (single); 15 and 30-pt swing highs/lows
on RTH 1-minute closes; precision = turns inside zones / times price enters a zone; vs the same zones moved 15-60 pts."""
import json, pickle, os, numpy as np, pandas as pd
C = "/home/claude/tape/cache/"
DAYS = sorted(f[:10] for f in os.listdir(C))
D = {d: pickle.load(open(C + d + ".pkl", "rb")) for d in DAYS}
Z = json.load(open("/home/claude/tape/zones.json"))
rng = np.random.default_rng(5)
SH = np.array([s * (1 if rng.random() < .5 else -1) for s in rng.uniform(15, 60, 20)])

def zigzag(px, th):
    piv = []; hi = lo = px[0]; hi_i = lo_i = 0; d = 0
    for i, p in enumerate(px):
        if p > hi: hi, hi_i = p, i
        if p < lo: lo, lo_i = p, i
        if d >= 0 and hi - p >= th: piv.append((hi_i, hi)); d = -1; lo, lo_i = p, i; hi, hi_i = p, i
        elif d <= 0 and p - lo >= th: piv.append((lo_i, lo)); d = 1; hi, hi_i = p, i; lo, lo_i = p, i
    return [x for x in piv if x[0] >= 5]

# ---------- Pine VP logic ----------
BIN, SMOOTH, WIN, MAXH, MAXL, HMIN, LMAX, EDGE = 2.0, 2, 6, 2, 2, 0.40, 0.30, 0.55
def analyze(m, want_poc, want_nodes):
    out = []
    if not m: return out
    ks = sorted(m); kmin, kmax = ks[0], ks[-1]; n = kmax - kmin + 1
    raw = np.zeros(n)
    for k, v in m.items(): raw[k - kmin] = v
    sm = np.array([raw[max(0, i - SMOOTH):min(n, i + SMOOTH + 1)].mean() for i in range(n)])
    poc = sm.max()
    if want_poc: out.append(("poc", (kmin + int(np.argmax(raw))) * BIN + BIN / 2))
    if want_nodes:
        pre = np.maximum.accumulate(sm); suf = np.maximum.accumulate(sm[::-1])[::-1]
        hI, lI = [], []
        for i in range(n):
            w = sm[max(0, i - WIN):min(n, i + WIN + 1)]; idx = np.arange(max(0, i - WIN), min(n, i + WIN + 1))
            others = idx != i
            ismax = not np.any((w[others] > sm[i]) | ((w[others] == sm[i]) & (idx[others] < i)))
            ismin = not np.any((w[others] < sm[i]) | ((w[others] == sm[i]) & (idx[others] < i)))
            if ismax and sm[i] >= poc * HMIN: hI.append(i)
            inside = i - WIN >= 0 and i + WIN <= n - 1 and pre[i] >= poc * HMIN and suf[i] >= poc * HMIN
            if ismin and inside and sm[i] <= poc * LMAX: lI.append(i)
        for pk in sorted(hI, key=lambda i: -sm[i])[:MAXH]:
            thr = sm[pk] * EDGE; up = pk; dn = pk
            while up + 1 <= n - 1 and sm[up + 1] >= thr: up += 1
            while dn - 1 >= 0 and sm[dn - 1] >= thr: dn -= 1
            out.append(("hvn", (kmin + up + 1) * BIN)); out.append(("hvn", (kmin + dn) * BIN))
        for i in sorted(lI, key=lambda i: sm[i])[:MAXL]: out.append(("lvn", (kmin + i) * BIN + BIN / 2))
    return out

def delta_areas(mv, md, DW=3, HD=0.5, LV=0.5, LR=0.10):
    out = []
    if not mv: return out
    ks = sorted(mv); kmin, kmax = ks[0], ks[-1]; n = kmax - kmin + 1
    rv = np.zeros(n); rd = np.zeros(n)
    for k, v in mv.items(): rv[k - kmin] = v
    for k, v in md.items():
        if kmin <= k <= kmax: rd[k - kmin] = v
    maxv = rv.max(); mpos = max(0, rd.max()); mneg = min(0, rd.min())
    rr = np.where((rv > 0) & (rv >= maxv * LV), np.abs(rd) / np.maximum(rv, 1e-9), 1e9)
    hp, hn, lo_ = [], [], []
    for i in range(n):
        idx = [j for j in range(max(0, i - DW), min(n, i + DW + 1)) if j != i]
        if all(not (rd[j] > rd[i] or (rd[j] == rd[i] and j < i)) for j in idx) and rd[i] > 0 and rd[i] >= mpos * HD: hp.append(i)
        if all(not (rd[j] < rd[i] or (rd[j] == rd[i] and j < i)) for j in idx) and rd[i] < 0 and rd[i] <= mneg * HD: hn.append(i)
        if all(not (rr[j] < rr[i] or (rr[j] == rr[i] and j < i)) for j in idx) and rr[i] <= LR: lo_.append(i)
    px = lambda i: (kmin + i) * 4.0 + 2.0
    if hp: out.append(("dhi", px(max(hp, key=lambda i: rd[i]))))
    if hn: out.append(("dhi", px(min(hn, key=lambda i: rd[i]))))
    pos = [i for i in sorted(lo_, key=lambda i: rr[i]) if rd[i] >= 0][:1]; neg = [i for i in sorted(lo_, key=lambda i: rr[i]) if rd[i] < 0][:1]
    out += [("dlo", px(i)) for i in pos + neg]
    return out

def merge(dicts):
    m = {}
    for x in dicts:
        for k, v in x.items(): m[k] = m.get(k, 0) + v
    return m

def zones(levels, tol=5.0):
    """Group levels within 5 pts (chained, like the indicators). Returns (centre, half)."""
    ps = sorted(levels); out = []; a = 0
    while a < len(ps):
        b = a
        while b + 1 < len(ps) and ps[b + 1] - ps[b] <= tol: b += 1
        g = ps[a:b + 1]; out.append((float(np.mean(g)), 5.0 if len(g) >= 2 else 2.5)); a = b + 1
    return out

# ---------- level sets per day ----------
def sets_for(i):
    d = DAYS[i]; x = D[d]; pr = [D[DAYS[j]] for j in range(i - 7, i)]
    if "close" not in x or i < 7: return None
    p1 = pr[-1]; L = {}
    pd_ = [("pdh", p1["hi"]), ("pdl", p1["lo"])] + analyze(p1["vol"], True, False)
    n1 = analyze(p1["vol"], False, True); n3 = analyze(merge([q["vol"] for q in pr[-3:]]), False, True); n7 = analyze(merge([q["vol"] for q in pr]), False, True)
    da = delta_areas(p1["dvol"], p1["dlt"]) + delta_areas(merge([q["dvol"] for q in pr[-3:]]), merge([q["dlt"] for q in pr[-3:]]))
    vp = pd_ + n1 + n3 + n7
    L["VP levels (no delta) - your indicator"] = [p for _, p in vp]
    L["VP levels + delta areas"] = [p for _, p in vp + da]
    L["Delta areas only"] = [p for _, p in da]
    L["Prior day high / low / POC"] = [p for _, p in pd_]
    L["Prior day POC only"] = [p for t, p in pd_ if t == "poc"]
    L["1-day HVN edges + LVNs"] = [p for _, p in n1]
    L["3-day HVN edges + LVNs"] = [p for _, p in n3]
    L["7-day HVN edges + LVNs"] = [p for _, p in n7]
    L["HVN edges only (1/3/7 day)"] = [p for t, p in n1 + n3 + n7 if t == "hvn"]
    L["LVNs only (1/3/7 day)"] = [p for t, p in n1 + n3 + n7 if t == "lvn"]
    lo, hi = x["lo1"].min() - 300, x["hi1"].max() + 300
    L["NQ round 100s"] = list(np.arange(np.ceil(lo / 100) * 100, hi, 100))
    L["NQ round 50s"] = list(np.arange(np.ceil(lo / 50) * 50, hi, 50))
    if x.get("on"): L["Overnight high / low"] = list(x["on"])
    if x.get("asia") and x.get("lon"): L["Asia + London highs / lows"] = list(x["asia"]) + list(x["lon"])
    L["IB high / low (from 10:30)"] = list(x["ib"])
    z = Z.get(d)
    if z:
        r = x["close"][1] / z["S"]
        nl = [c * r for c, st in z["zones"]]
        L["NDX-led (your Stacked setting)"] = ("raw", [(c * r, 5.0 if st else 2.5) for c, st in z["zones"]])
        L["NDX-led + VP levels"] = ("raw", [(c * r, 5.0 if st else 2.5) for c, st in z["zones"]] + zones([p for _, p in vp]))
        L["VP levels that line up with an NDX level"] = [p for _, p in vp if any(abs(p - q) <= 5 for q in nl)]
    return d, L

def score(px, Zs, turns, start=5):
    px = px[start:]; T = np.array([p for i, p in turns if i >= start]) if turns else np.zeros(0)
    if not Zs: return np.zeros(1 + len(SH)), np.zeros(1 + len(SH))
    Zc = np.array(Zs); cs, es = [], []
    for off in np.concatenate([[0.0], SH]):
        c = Zc[:, 0] + off; h = Zc[:, 1]
        inz = np.abs(px[:, None] - c[None, :]) <= h[None, :]
        es.append(int((inz[1:] & ~inz[:-1]).sum() + inz[0].sum()))
        cs.append(int((np.abs(T[:, None] - c[None, :]) <= h[None, :]).any(1).sum()) if len(T) else 0)
    return np.array(cs, float), np.array(es, float)

if __name__ == "__main__":
    rows = {}
    for i in range(len(DAYS)):
        r = sets_for(i)
        if not r: continue
        d, L = r; x = D[d]; px = x["close"]
        tt = {"t15": zigzag(px, 15), "t30": zigzag(px, 30)}
        for name, lv in L.items():
            Zs = lv[1] if isinstance(lv, tuple) else zones(lv)
            st = 60 if name.startswith("IB") else 5
            inplay = sum(1 for c, h in Zs if px.min() - 20 <= c <= px.max() + 20)
            for tk in ("t15", "t30"):
                c, e = score(px, Zs, tt[tk], st)
                rows.setdefault((name, tk), []).append((d, len([1 for j, p in tt[tk] if j >= st]), c[0], c[1:].mean(), e[0], e[1:].mean(), inplay))
    out = []; b = np.random.default_rng(9)
    for (name, tk), R in rows.items():
        A = np.array([r[1:] for r in R], float); days = [r[0] for r in R]; half = len(A) // 2
        def st_(A):
            cap, caps = A[:, 1].sum() / max(1, A[:, 0].sum()), A[:, 2].sum() / max(1, A[:, 0].sum())
            pr, prs = A[:, 1].sum() / max(1, A[:, 3].sum()), A[:, 2].sum() / max(1, A[:, 4].sum())
            return cap, caps, pr, prs
        cap, caps, pr, prs = st_(A); bl = []
        for _ in range(400):
            s = st_(A[b.integers(0, len(A), len(A))]); bl.append(s[2] / s[3] if s[3] else np.nan)
        h1, h2 = st_(A[:half]), st_(A[half:])
        o = dict(set=name, turns=tk, days=len(A), zones_in_play=round(A[:, 5].mean(), 1), capture=round(100 * cap, 1), capture_shifted=round(100 * caps, 1),
                 precision=round(100 * pr, 2), precision_shifted=round(100 * prs, 2), prec_lift=round(pr / prs, 3) if prs else None,
                 prec_lift_ci=[round(np.nanpercentile(bl, 5), 3), round(np.nanpercentile(bl, 95), 3)],
                 halves=[round(h1[2] / h1[3], 3) if h1[3] else None, round(h2[2] / h2[3], 3) if h2[3] else None])
        out.append(o); print(json.dumps(o), flush=True)
    json.dump(out, open("/home/claude/nyl-strikes/research/vp_session_results.json", "w"), indent=1)
