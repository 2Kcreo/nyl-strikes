"""Python ports of Creo's ObEngine (OrderBlocksLiquidity.jar) and MsnrLevels (MsnrLevels.jar), run on the NQ tape."""
import numpy as np, pickle, sys
S = np.load("series.npz"); T, O, H, L, C = S["T"], S["O"], S["H"], S["L"], S["C"]
ANCHOR = 1080          # 18:00 in minutes of the day

def agg(k):
    b = (T - ANCHOR) // k
    idx = np.flatnonzero(np.diff(b)) + 1; starts = np.concatenate([[0], idx]); ends = np.concatenate([idx, [len(T)]])
    o = O[starts]; c = C[ends - 1]
    h = np.maximum.reduceat(H, starts); l = np.minimum.reduceat(L, starts)
    tend = (b[starts] + 1) * k + ANCHOR        # time the candle closes
    tst = b[starts] * k + ANCHOR
    return o, h, l, c, tst, tend

def ob_engine(k, obLen=4, liqLen=12, minMove=1.5, fullCandle=True, maxLook=500):
    o, h, l, cl, tst, tend = agg(k); n = len(cl)
    atr = 0.0; trs = 0.0; sh, sl = [], []; blocks = []; liqs = []; have = set()
    def pivot(v, t, ln, d):
        p = t - ln
        if p - ln < 0: return False
        x = v[p] * d
        for q in range(1, ln + 1):
            if v[p - q] * d > x or v[p + q] * d >= x: return False
        return True
    for t in range(n):
        tr = h[t] - l[t] if t == 0 else max(h[t] - l[t], abs(h[t] - cl[t - 1]), abs(l[t] - cl[t - 1]))
        if t < 14:
            trs += tr
            if t == 13: atr = trs / 14
        else: atr = (atr * 13 + tr) / 14
        if pivot(h, t, obLen, 1): sh.append((h[t - obLen], t - obLen))
        if pivot(l, t, obLen, -1): sl.append((l[t - obLen], t - obLen))
        for sw, bear in ((sl, True), (sh, False)):
            for i in range(len(sw) - 1, -1, -1):
                price, sb = sw[i]
                broke = cl[t] < price if bear else cl[t] > price
                if broke:
                    ext = t; best = h[t] if bear else l[t]
                    for j in range(t, max(sb, t - maxLook) - 1, -1):
                        if (h[j] > best) if bear else (l[j] < best): best = h[j] if bear else l[j]; ext = j
                    ob = ext
                    for j in range(ext, max(0, ext - 4) - 1, -1):
                        if (cl[j] > o[j]) if bear else (cl[j] < o[j]): ob = j; break
                    for j in range(ext, ob - 1, -1): best = max(best, h[j]) if bear else min(best, l[j])
                    top = best if bear else (h[ob] if fullCandle else max(o[ob], cl[ob]))
                    bot = (l[ob] if fullCandle else min(o[ob], cl[ob])) if bear else best
                    need = minMove * atr; away = bot - cl[t] if bear else cl[t] - top
                    ok = away > 0 and away >= need and (bear, ob) not in have
                    if ok:
                        gone = False
                        for j in range(ext + 1, t + 1):
                            if gone and ((h[j] >= bot) if bear else (l[j] <= top)): ok = False; break
                            if (h[j] < bot - need) if bear else (l[j] > top + need): gone = True
                    if ok:
                        have.add((bear, ob)); blocks.append((bear, float(top), float(bot), int(tend[t]), int(tst[ob])))
                if broke or t - sb > maxLook: sw.pop(i)
        if pivot(h, t, liqLen, 1): liqs.append((True, float(h[t - liqLen]), int(tend[t])))
        if pivot(l, t, liqLen, -1): liqs.append((False, float(l[t - liqLen]), int(tend[t])))
    return blocks, liqs

def msnr_engine(k):
    """A/V on the close line, SBR/RBS flips, QM. Returns levels: (price, is_resistance, kind, origin_T, active_T)."""
    o, h, l, cl, tst, tend = agg(k); levels = []; pivots = []; bearArm = bullArm = None
    c1 = c2 = None; st1 = None; av = []          # av: indices into levels of kind 0 not yet flipped
    for t in range(len(cl)):
        c = cl[t]; act = int(tend[t])
        keep = []
        for li in av:
            p, a, kind, org, a_t = levels[li]
            if a_t >= act: keep.append(li); continue
            if a and c > p: levels.append((p, False, 1, int(tst[t]), act))
            elif (not a) and c < p: levels.append((p, True, 1, int(tst[t]), act))
            else: keep.append(li)
        av = keep
        if bearArm and c < bearArm[1][0]: levels.append((bearArm[0][0], True, 2, bearArm[0][2], act)); bearArm = None
        if bullArm and c > bullArm[1][0]: levels.append((bullArm[0][0], False, 2, bullArm[0][2], act)); bullArm = None
        if c1 is not None and c2 is not None:
            peak = c1 > c and c1 >= c2; valley = c1 < c and c1 <= c2
            if peak or valley:
                levels.append((float(c1), peak, 0, st1, act)); av.append(len(levels) - 1)
                pv = (float(c1), peak, st1)
                if pivots and pivots[-1][1] == peak:
                    if (pv[0] >= pivots[-1][0]) if peak else (pv[0] <= pivots[-1][0]): pivots[-1] = pv
                    else: pv = None
                else: pivots.append(pv)
                if pv is not None:
                    pivots = pivots[-4:]
                    if (not peak) and bearArm and pv[0] > bearArm[1][0]: bearArm = None
                    if peak and bullArm and pv[0] < bullArm[1][0]: bullArm = None
                    if len(pivots) >= 3:
                        a_, b_, d_ = pivots[-3], pivots[-2], pivots[-1]
                        if d_[1] and a_[1] and not b_[1] and d_[0] > a_[0]: bearArm = (a_, b_)
                        if (not d_[1]) and (not a_[1]) and b_[1] and d_[0] < a_[0]: bullArm = (a_, b_)
        c2, c1, st1 = c1, c, int(tst[t])
    return levels

if __name__ == "__main__":
    out = {}
    for k in (1, 3, 5, 15):
        b, q = ob_engine(k); out[f"ob{k}"] = (b, q); print("OB tf", k, "blocks", len(b), "liq", len(q), flush=True)
    for k in (5, 15, 60, 240):
        lv = msnr_engine(k); out[f"msnr{k}"] = lv; print("MSNR tf", k, "levels", len(lv), flush=True)
    pickle.dump(out, open("engines.pkl", "wb"))
