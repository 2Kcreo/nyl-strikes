"""Shared pieces of the level exam (reaction, trades, turns, volume profile)."""
import numpy as np
from numba import njit
SESS_F = [("Asia", 0, 480), ("London", 480, 840), ("Pre", 840, 930), ("AM", 930, 1080), ("PM", 1080, 1320)]; SESS_S = [("AM", 5, 150), ("PM", 150, 390)]
RNG = np.random.default_rng(5); SH = np.array([s * (1 if RNG.random() < .5 else -1) for s in RNG.uniform(15, 60, 20)]); OFF = np.concatenate([[0.0], SH])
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
def prof(x, bin_, a=0, z=99999):
    h, l, v = x["h"][a:z], x["l"][a:z], x["v"][a:z]; k0 = np.floor(l / bin_).astype(int); k1 = np.floor(h / bin_).astype(int); lo = k0.min(); d = np.zeros(k1.max() - lo + 2); sh = v / (k1 - k0 + 1)
    np.add.at(d, k0 - lo, sh); np.add.at(d, k1 - lo + 1, -sh); return lo, np.cumsum(d)[:-1]
def comp(xs, bin_, a=0, z=99999):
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
