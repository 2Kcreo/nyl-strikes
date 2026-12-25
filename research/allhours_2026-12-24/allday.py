"""Levels preset traded at any hour the market is open (18:00-17:00 ET), not just 9:30-12:00.
1) Liquidity reclaim: 1-min swing highs/lows (12 bars each side), live from the moment they are confirmed until
   swept or pushed out by 30 newer ones on the same side (the indicator's own rules). Setup = the visit where price
   closes 2.5+ pts through the level, then closes back past the near edge within 10 bars -> fade it.
2) Prior RTH high/low rejection: from 16:00 until the next 16:00; price enters the +/-2.5 zone and closes back out
   the way it came within 10 bars, before closing through -> trade the rejection. One trade per level per day.
Fill = signal close + 2 ticks; stop = extreme of the move -/+ 1 pt (+2 ticks slip); target 2R; 30-min limit; $5 RT.
Random = the same levels moved by 10 fixed offsets of 15-60 pts. Design: before 2026; holdout: 2026."""
import numpy as np, pickle, json, sys, datetime as dt
sys.path.insert(0, "/home/claude/tape"); sys.argv = ["x"]
import vp_test as V
import assess as A
S = np.load("series.npz"); T, H, L, C = S["T"], S["H"], S["L"], S["C"]
E = pickle.load(open("engines.pkl", "rb"))
SH = A.SHIFTS[:10]; SI, SS, CM = A.SLIP_IN, A.SLIP_STOP, A.COMM
N = len(T); EP = dt.datetime(2020, 1, 1)
gap = np.concatenate([np.diff(T) > 60, [True]])        # a break (session close / weekend) after this bar
def tod(i): return int(T[i] % 1440)
def session(i):
    m = tod(i)
    return "Asia 18:00-02:00" if (m >= 1080 or m < 120) else "London 02:00-08:00" if m < 480 else "Pre-NY 08:00-09:30" if m < 570 else \
           "NY AM 09:30-12:00" if m < 720 else "NY PM 12:00-16:00" if m < 960 else "After 16:00-17:00"
def tday(i):   # trading day = the 18:00 -> 17:00 session it belongs to
    return (EP + dt.timedelta(minutes=int(T[i]) + 360)).date().isoformat()
def run_trade(ent, side, ext):
    entry = C[ent] + side * SI; stop = ext - side * 1.0; risk = (entry - stop) * side
    if not (2 <= risk <= 25): return None
    tgt = entry + side * 2 * risk; k = ent
    for k in range(ent + 1, min(ent + 31, N)):
        if (L[k] <= stop) if side == 1 else (H[k] >= stop): return ((-risk - SS - CM) / risk, -risk - SS - CM)
        if (H[k] > tgt) if side == 1 else (L[k] < tgt): return ((2 * risk - CM) / risk, 2 * risk - CM)
        if gap[k]: break
    p = (C[k] - entry) * side - CM; return (p / risk, p)
def reclaim(p, b, until, half=2.5):
    """level p born at bar b, live until bar 'until'. First visit that closes through it -> reclaim check."""
    top, bot = p + half, p - half
    j = b + 1
    while j < until:
        # next bar touching the zone
        seg = np.flatnonzero((L[j:until] <= top) & (H[j:until] >= bot))
        if not len(seg): return None
        i = j + seg[0]
        if i < 1: return None
        side = 1 if C[i - 1] > top else -1 if C[i - 1] < bot else 0
        if side == 0: j = i + 1; continue
        ext = L[i] if side == 1 else H[i]; broke = False
        for q in range(i, min(i + 10, N)):
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            if (C[q] < bot) if side == 1 else (C[q] > top): broke = True
            if broke and ((C[q] > top + 0.25) if side == 1 else (C[q] < bot - 0.25)):
                r = run_trade(q, side, ext)
                return None if r is None else (q, r)
            if gap[q]: break
        if broke: return None          # swept and not reclaimed -> level gone
        j = i + 1
    return None
def reject(p, a, z, half=2.5):
    top, bot = p + half, p - half; j = a
    while j < z:
        seg = np.flatnonzero((L[j:z] <= top) & (H[j:z] >= bot))
        if not len(seg): return None
        i = j + seg[0]
        side = 1 if C[i - 1] > top else -1 if C[i - 1] < bot else 0
        if side == 0: j = i + 1; continue
        ext = L[i] if side == 1 else H[i]
        for q in range(i, min(i + 10, z)):
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            if (C[q] < bot) if side == 1 else (C[q] > top): break
            if (C[q] > top + 0.25) if side == 1 else (C[q] < bot - 0.25):
                r = run_trade(q, side, ext); return None if r is None else (q, r)
            if gap[q]: break
        j = i + 1
    return None
trades = []        # (k shift index, setup, bar, R, pts)
# 1) liquidity levels with the indicator's live window
liqs = E["ob1"][1]
for isHigh in (True, False):
    lv = [(p, born) for h_, p, born in liqs if h_ == isHigh]
    born_idx = [int(np.searchsorted(T, born)) - 1 for _, born in lv]
    for n_, ((p, born), b) in enumerate(zip(lv, born_idx)):
        if b < 20: continue
        until = born_idx[n_ + 30] if n_ + 30 < len(lv) else N
        # swept = first bar after b where price trades through p; the indicator drops it on that bar
        for k, off in enumerate(np.concatenate([[0.0], SH])):
            r = reclaim(p + off, b, until)
            if r: trades.append((k, "Liquidity reclaim", r[0], r[1][0], r[1][1]))
print("liquidity done", flush=True)
# 2) prior RTH high/low, live from 16:00 to the next 16:00
days = [d for d in V.DAYS if V.D[d].get("rhi") is not None]
for a_, b_ in zip(days[:-1], days[1:]):
    t16 = int((dt.datetime.fromisoformat(a_).replace(hour=16) - EP).total_seconds() // 60)
    t16n = int((dt.datetime.fromisoformat(b_).replace(hour=16) - EP).total_seconds() // 60)
    i0, i1 = int(np.searchsorted(T, t16)), int(np.searchsorted(T, t16n))
    if i1 - i0 < 300: continue
    for p in (V.D[a_]["rhi"], V.D[a_]["rlo"]):
        for k, off in enumerate(np.concatenate([[0.0], SH])):
            r = reject(p + off, max(i0, 1), i1)
            if r: trades.append((k, "Prior RTH high/low", r[0], r[1][0], r[1][1]))
pickle.dump(trades, open("allday_trades.pkl", "wb")); print("trades", len(trades))
