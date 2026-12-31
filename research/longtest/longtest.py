import glob, json, sys, datetime as dt, numpy as np
from zoneinfo import ZoneInfo
from numba import njit
ET = ZoneInfo("America/New_York"); UTC = dt.timezone.utc
A = np.concatenate([np.load(f)["a"] for f in sorted(glob.glob("data/bars_*.npz"))]); A = A[np.argsort(A[:, 0])]
t = A[:, 0].astype(np.int64)
# seconds east of UTC per bar (looked up per UTC day-hour block; DST changes happen on Sundays 07:00 UTC)
hrs = t // 3600; uh, inv = np.unique(hrs, return_inverse=True)
off = np.array([dt.datetime.fromtimestamp(int(h) * 3600, UTC).astimezone(ET).utcoffset().total_seconds() for h in uh])[inv].astype(np.int64)
loc = t + off + 6 * 3600                          # 18:00 ET -> midnight of the session day
sday = loc // 86400; smin = (loc % 86400) // 60   # minutes since 18:00
D = {}
cut = np.flatnonzero(np.diff(sday)) + 1
for seg in np.split(np.arange(len(t)), cut):
    d = dt.date(1970, 1, 1) + dt.timedelta(days=int(sday[seg[0]]))
    if d.weekday() >= 5: continue
    m = smin[seg]; r = (m >= 930) & (m < 1320)
    if r.sum() < 370 or ((m < 930).sum() < 400): continue          # full regular session + a real overnight
    o, h, l, c = (np.full(1380, np.nan) for _ in range(4)); v = np.zeros(1380); ok = m < 1380; k = m[ok]; s = seg[ok]
    o[k], h[k], l[k], c[k], v[k] = A[s, 1], A[s, 2], A[s, 3], A[s, 4], A[s, 5]
    last = np.nan
    for i in range(1380):                                          # missing minutes: flat at the last price, no volume
        if np.isnan(c[i]):
            if not np.isnan(last): o[i] = h[i] = l[i] = c[i] = last
        else: last = c[i]
    f = np.flatnonzero(~np.isnan(c))[0]; o[:f] = h[:f] = l[:f] = c[:f] = o[f]
    D[d] = dict(o=o, h=h, l=l, c=c, v=v, rh=h[930:1320].max(), rl=l[930:1320].min(), fh=h.max(), fl=l.min())
DAYS = sorted(D); print("days", len(DAYS), DAYS[0], DAYS[-1], "mean RTH range by year", {y: round(float(np.mean([D[d]["rh"] - D[d]["rl"] for d in DAYS if d.year == y]))) for y in sorted({d.year for d in DAYS})}, flush=True)
RNG = np.random.default_rng(5); SH = np.array([s * (1 if RNG.random() < .5 else -1) for s in RNG.uniform(15, 60, 20)]); OFF = np.concatenate([[0.0], SH])
SESS = [("Asia", 0, 480), ("London", 480, 840), ("Pre", 840, 930), ("AM", 930, 1080), ("PM", 1080, 1320)]
@njit(cache=True)
def react(C, H, L, cen, a, z, half, go, thru):
    for i in range(max(a, 1), z):
        if L[i] <= cen[i] + half and H[i] >= cen[i] - half:
            side = 1 if C[i-1] > cen[i-1] + half else -1 if C[i-1] < cen[i-1] - half else 0
            if side == 0: continue
            p = cen[i]
            for j in range(i, min(i + 60, len(C))):
                if (side == 1 and C[j] < p - half - thru) or (side == -1 and C[j] > p + half + thru): return 0
                if (side == 1 and H[j] >= p + half + go) or (side == -1 and L[j] <= p - half - go): return 1
            return 0
    return -1
@njit(cache=True)
def sim(C, H, L, cen, a, z, half, reclaim, tick, rmin, rmax):
    i = max(a, 1)
    while i < z:
        top, bot = cen[i] + half, cen[i] - half
        if not (L[i] <= top and H[i] >= bot): i += 1; continue
        side = 1 if C[i-1] > cen[i-1] + half else -1 if C[i-1] < cen[i-1] - half else 0
        if side == 0: i += 1; continue
        ext = L[i] if side == 1 else H[i]; broke = False
        for q in range(i, min(i + 10, len(C))):
            t_, b_ = cen[q] + half, cen[q] - half
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            through = C[q] < b_ if side == 1 else C[q] > t_; back = C[q] > t_ + tick if side == 1 else C[q] < b_ - tick
            if through:
                if not reclaim: break
                broke = True
            if back and (broke or not reclaim):
                e = C[q]; risk = (e - (ext - side * 4 * tick)) * side
                if risk < rmin or risk > rmax: return np.nan
                k = q
                for k in range(q + 1, min(q + 31, len(C))):
                    if (L[k] <= e - risk) if side == 1 else (H[k] >= e + risk): return -1.0
                    if (H[k] > e + 2 * risk) if side == 1 else (L[k] < e - 2 * risk): return 2.0
                return (C[k] - e) * side / risk
        i += 1
    return np.nan
@njit(cache=True)
def zz(px, th):
    out = []; hi = lo = px[0]; hi_i = lo_i = 0; d = 0
    for i in range(len(px)):
        p = px[i]
        if p > hi: hi, hi_i = p, i
        if p < lo: lo, lo_i = p, i
        if d >= 0 and hi - p >= th: out.append((hi_i, hi)); d = -1; lo, lo_i = p, i; hi, hi_i = p, i
        elif d <= 0 and p - lo >= th: out.append((lo_i, lo)); d = 1; hi, hi_i = p, i; lo, lo_i = p, i
    return out
@njit(cache=True)
def caught(C, cen, s0, half, ti, tp):
    """times price enters the zone, turns inside the zone"""
    ent = 0; hit = 0; prev = False
    for i in range(s0, len(C)):
        z = abs(C[i] - cen[i]) <= half
        if z and not prev and i > s0: ent += 1
        prev = z
    for k in range(len(ti)):
        if ti[k] >= s0 and abs(tp[k] - cen[ti[k]]) <= half: hit += 1
    return ent, hit
def prof(x, bin_, a=0, z=1380):
    h, l, v = x["h"][a:z], x["l"][a:z], x["v"][a:z]; k0 = np.floor(l / bin_).astype(int); k1 = np.floor(h / bin_).astype(int); lo = k0.min(); d = np.zeros(k1.max() - lo + 2); sh = v / (k1 - k0 + 1)
    np.add.at(d, k0 - lo, sh); np.add.at(d, k1 - lo + 1, -sh); return lo, np.cumsum(d)[:-1]
def comp(xs, bin_, a=0, z=1380):
    P = [prof(x, bin_, a, z) for x in xs]; lo = min(p[0] for p in P); hi = max(p[0] + len(p[1]) for p in P); m = np.zeros(hi - lo)
    for k, p in P: m[k - lo:k - lo + len(p)] += p
    return lo, m
def nodes(lo, raw, bin_):                         # vp_test.analyze: smoothing 2, window 6, HVN >= 40%, LVN <= 30%, edge 55%, 2 + 2
    n = len(raw); cs = np.concatenate([[0], np.cumsum(raw)]); i = np.arange(n); a = np.maximum(i - 2, 0); b = np.minimum(i + 3, n); sm = (cs[b] - cs[a]) / (b - a); poc = sm.max()
    pre = np.maximum.accumulate(sm); suf = np.maximum.accumulate(sm[::-1])[::-1]; hI, lI = [], []
    for j in range(n):
        if sm[j] < poc * .4 and sm[j] > poc * .3: continue
        x0, x1 = max(0, j - 6), min(n, j + 7); w = sm[x0:x1]; lft = sm[x0:j]
        if sm[j] >= poc * .4 and sm[j] == w.max() and not (lft == sm[j]).any(): hI.append(j)
        if sm[j] <= poc * .3 and j >= 6 and j + 6 <= n - 1 and pre[j] >= poc * .4 and suf[j] >= poc * .4 and sm[j] == w.min() and not (lft == sm[j]).any(): lI.append(j)
    E = []
    for pk in sorted(hI, key=lambda q: -sm[q])[:2]:
        thr = sm[pk] * .55; u = d = pk
        while u + 1 < n and sm[u + 1] >= thr: u += 1
        while d - 1 >= 0 and sm[d - 1] >= thr: d -= 1
        E += [(lo + u + 1) * bin_, (lo + d) * bin_]
    return (lo + int(np.argmax(raw))) * bin_ + bin_ / 2, E, [(lo + q) * bin_ + bin_ / 2 for q in sorted(lI, key=lambda q: sm[q])[:2]]
rows = []                                          # (day, family, metric, session, offset index, a, b)
for n in range(12, len(DAYS)):
    d = DAYS[n]; P = [D[q] for q in DAYS[n-10:n]]
    if (d - DAYS[n-10]).days > 21: continue
    x = D[d]; y = P[-1]; s = float(np.mean([q["rh"] - q["rl"] for q in P])) / 330; half = 2.5 * s; bin_ = 2 * s; C, H, L = x["c"][:1351], x["h"][:1351], x["l"][:1351]
    con = lambda p: np.full(1351, float(p)); F = {}
    lo, m = comp(P, bin_); poc, edges, lv = nodes(lo, m, bin_); F["10-day POC"] = [(con(poc), 0, 1320)]; F["10-day HVN edges"] = [(con(p), 0, 1320) for p in edges]; F["10-day LVNs"] = [(con(p), 0, 1320) for p in lv]
    lo, m = comp([y], bin_, 930, 1320); F["Prior day POC"] = [(con((lo + int(np.argmax(m))) * bin_ + bin_ / 2), 0, 1320)]
    F["Prior day high/low"] = [(con(p), 0, 1320) for p in (y["rh"], y["rl"])]
    pw = (d - dt.timedelta(days=7)).isocalendar()[:2]; W = [D[q] for q in DAYS[n-10:n] if q.isocalendar()[:2] == pw]
    if len(W) >= 3: F["Prior week high/low"] = [(con(max(q["fh"] for q in W)), 0, 1320), (con(min(q["fl"] for q in W)), 0, 1320)]
    F["Overnight high/low"] = [(con(x["h"][:930].max()), 930, 1320), (con(x["l"][:930].min()), 930, 1320)]
    w = np.maximum(x["v"][:1351], 1e-9); tp = (H + L + C) / 3; cw = np.cumsum(w); vw = np.cumsum(w * tp) / cw; sd = np.sqrt(np.maximum(np.cumsum(w * (tp - tp[0]) ** 2) / cw - (vw - tp[0]) ** 2, 0)); vw = np.r_[vw[0], vw[:-1]]; sd = np.r_[sd[0], sd[:-1]]
    F["VWAP +/-2 sd (18:00)"] = [(vw + 2 * sd, 60, 1320), (vw - 2 * sd, 60, 1320)]
    rw, rt = w[930:1320], tp[930:1320]; cw = np.cumsum(rw); rv = np.cumsum(rw * rt) / cw; rs = np.sqrt(np.maximum(np.cumsum(rw * (rt - rt[0]) ** 2) / cw - (rv - rt[0]) ** 2, 0)); rv = np.r_[rv[0], rv[:-1]]; rs = np.r_[rs[0], rs[:-1]]
    f2 = lambda q: np.r_[np.full(930, np.nan), q, np.full(31, q[-1])]
    F["VWAP +/-2 sd (9:30)"] = [(f2(rv + 2 * rs), 935, 1320), (f2(rv - 2 * rs), 935, 1320)]
    pc = y["c"][1319]; F["Math grid (0.08% of close)"] = [(con(pc * (1 + k * .0008)), 0, 1320) for k in range(-25, 26) if x["fl"] - 80 * s < pc * (1 + k * .0008) < x["fh"] + 80 * s]
    RC = C[930:1320]; T15 = zz(RC, 15 * s); T30 = zz(RC, 30 * s); ar = lambda T: (np.array([q[0] for q in T], np.int64), np.array([q[1] for q in T], float)); t15, t30 = ar(T15), ar(T30)
    hi_i = 930 + int(np.argmax(H[930:1320])); lo_i = 930 + int(np.argmin(L[930:1320]))
    for fn, items in F.items():
        for k, o in enumerate(OFF):
            ent = c15 = c30 = 0; hl = 0
            for cen0, a0, z0 in items:
                cen = cen0 + o * s
                for sn, sa, sz in SESS:
                    a, z = max(sa, a0), min(sz, z0)
                    if a >= z: continue
                    r = react(C, H, L, cen, a, z, half, 15 * s, 10 * s)
                    if r >= 0: rows.append((n, fn, "react", sn, k, r, 1))
                    if fn != "Math grid (0.08% of close)":
                        for rule in ("reject", "reclaim"):
                            r = sim(C, H, L, cen, a, z, half, rule == "reclaim", .25 * s, 2 * s, 25 * s)
                            if not np.isnan(r): rows.append((n, fn, rule, sn, k, r, 1))
                s0 = max(a0 - 930, 5); rc = cen[930:1320]; e, h1 = caught(RC, rc, s0, half, *t15) if len(T15) else (0, 0); _, h3 = caught(RC, rc, s0, half, *t30) if len(T30) else (0, 0)
                ent += e; c15 += h1; c30 += h3
                hl |= int((hi_i >= s0 + 930 and abs(H[hi_i] - cen[hi_i]) <= half) or (lo_i >= s0 + 930 and abs(L[lo_i] - cen[lo_i]) <= half))
            rows.append((n, fn, "turn15", "RTH", k, c15, ent)); rows.append((n, fn, "turn30", "RTH", k, c30, ent)); rows.append((n, fn, "day hi/lo", "RTH", k, hl, 1))
    if n % 500 == 0: print(n, d, len(rows), flush=True)
import pandas as pd
R = pd.DataFrame(rows, columns=["n", "fam", "metric", "sess", "k", "a", "b"]); R["day"] = [DAYS[i] for i in R.n]; R["wk"] = [q.isocalendar()[0] * 100 + q.isocalendar()[1] for q in R.day]
per = lambda q: "UNSEEN old" if q < dt.date(2024, 11, 1) else "SEEN" if q <= dt.date(2026, 7, 31) else "UNSEEN new"
R["per"] = [per(q) for q in R.day]; rng = np.random.default_rng(3); out = {}
def edge(g):
    G = g.assign(ra=np.where(g.k == 0, g.a, 0), rb=np.where(g.k == 0, g.b, 0), ca=np.where(g.k > 0, g.a, 0), cb=np.where(g.k > 0, g.b, 0)).groupby("wk")[["ra", "rb", "ca", "cb"]].sum().to_numpy(float)
    f = lambda M: (M[0] / max(M[1], 1e-9), M[2] / max(M[3], 1e-9)); r, c = f(G.sum(0)); W = rng.integers(0, len(G), (1000, len(G))); S = G[W].sum(1); e = S[:, 0] / np.maximum(S[:, 1], 1e-9) - S[:, 2] / np.maximum(S[:, 3], 1e-9)
    return dict(n=int(G[:, 1].sum()), real=round(r, 4), random=round(c, 4), edge=round(r - c, 4), lo=round(float(np.percentile(e, 5)), 4), hi=round(float(np.percentile(e, 95)), 4))
for (fn, mt), g in R.groupby(["fam", "metric"]):
    o = {p: edge(q) for p, q in g.groupby("per")}; un = g[g.per != "SEEN"]; o["UNSEEN all"] = edge(un); o["years"] = {int(yy): edge(q)["edge"] for yy, q in un.groupby([z.year for z in un.day])}
    o["sess"] = {sn: edge(q) for sn, q in un.groupby("sess")} if mt in ("react", "reject", "reclaim") else {}
    out[f"{fn} | {mt}"] = o
json.dump(dict(days=len(DAYS), first=str(DAYS[0]), last=str(DAYS[-1]), res=out), open("research/longtest/results.json", "w"), indent=1)
for k, o in sorted(out.items(), key=lambda q: (q[0].split(" | ")[1], -q[1]["UNSEEN all"]["edge"])):
    u, z = o["UNSEEN all"], o.get("SEEN", {}); yr = o["years"].values(); print(f"{k:46s} UNSEEN n{u['n']:6d} real {u['real']:+.3f} rnd {u['random']:+.3f} edge {u['edge']:+.4f} [{u['lo']:+.4f},{u['hi']:+.4f}] years+ {sum(v > 0 for v in yr)}/{len(yr)} | SEEN edge {z.get('edge', 0):+.4f} [{z.get('lo', 0):+.4f},{z.get('hi', 0):+.4f}] {'PASS' if u['lo'] > 0 else ''}")
