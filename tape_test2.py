"""When do the NDX-led zones hold? Creo's NQ tape, ~339 days. Every visit to a zone (price comes in after being 10+ pts
away, 9:35-15:45) is scored: HOLD = price bounces 15 pts off the visit's extreme before trading 10 pts past the zone's
far edge (checked second by second). Same visits at the zones moved 15-60 pts = random baseline.
Features (all known at the moment price enters the zone):
  touch_n   : 1st, 2nd, 3rd+ visit of that zone today
  speed5    : points price travelled toward the zone in the 5 minutes before (fast push vs slow grind)
  push_d5   : aggressive volume in the push direction over those 5 minutes (sellers into support / buyers into resistance)
  regime    : long gamma (9:31 price above the QQQ gamma flip) or short gamma
  tod       : time of day bucket
  near_on   : zone within 10 pts of the overnight high or low;  near_vwap: within 10 pts of RTH VWAP
  ext_em    : how far price already is from the 9:30 open, in expected moves"""
import json, numpy as np, pandas as pd
from multiprocessing import Pool
from numba import njit
TAPE = "/mnt/user-data/uploads/research/nq_tape_cache/"
Z = json.load(open("/home/claude/tape/zones.json"))
rng = np.random.default_rng(3)
SH = np.array([s * (1 if rng.random() < .5 else -1) for s in rng.uniform(15, 60, 10)])

@njit
def resolve(hi, lo, s0, side, top, bot):
    ext = lo[s0] if side == 1 else hi[s0]
    for k in range(s0, min(s0 + 5400, len(hi))):
        if side == 1:
            if lo[k] < ext: ext = lo[k]
            if lo[k] <= bot - 10: return 0, k
            if hi[k] >= ext + 15: return 1, k
        else:
            if hi[k] > ext: ext = hi[k]
            if hi[k] >= top + 10: return 0, k
            if lo[k] <= ext - 15: return 1, k
    return -1, len(hi) - 1

def one(day):
    z = Z.get(day)
    if not z: return []
    try: t = pd.read_parquet(TAPE + day + ".parquet")
    except Exception: return []
    ts = t.ts.dt.tz_convert("America/New_York")
    secall = ((ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second) - 9.5 * 3600).to_numpy().astype(int)
    P = t.price.to_numpy(); Vv = t["size"].to_numpy(); B = t.buy.to_numpy()
    on = (secall < 0) | (secall > 14 * 3600)          # overnight = before 9:30 (file starts 18:00 the day before)
    pre = secall < 0
    if pre.sum() < 100: return []
    onh, onl = P[pre].max(), P[pre].min()
    m = (secall >= 0) & (secall < 23400)
    if m.sum() < 50000: return []
    sec = secall[m]; p = P[m]; v = Vv[m]; d = np.where(B[m], v, -v)
    S = 23400
    hi = np.full(S, -np.inf); lo = np.full(S, np.inf)
    np.maximum.at(hi, sec, p); np.minimum.at(lo, sec, p)
    last = pd.Series(p).groupby(sec).last().reindex(range(S)).ffill().bfill().to_numpy()
    hi = np.where(np.isinf(hi), last, hi); lo = np.where(np.isinf(lo), last, lo)
    dsec = np.bincount(sec, weights=d, minlength=S); cd = np.cumsum(dsec)
    pv = np.cumsum(np.bincount(sec, weights=p * v, minlength=S)); vv = np.cumsum(np.bincount(sec, weights=v, minlength=S))
    vwap = pv / np.maximum(vv, 1)
    nq931 = last[60]; r = nq931 / z["S"]; op = last[0]
    j = json.load(open(f"/home/claude/nyl-strikes/research/ivlong/{day}.json"))
    flip = (j.get("flip") or [None])[0]; regime = "na" if flip is None else ("long" if z["S"] > flip else "short")
    em_nq = (j.get("em") or 0) * r
    # 1-minute high/low for arming
    H = hi.reshape(390, 60).max(1); L = lo.reshape(390, 60).min(1)
    out = []
    for c0, stack in z["zones"]:
        for k, off in enumerate(np.concatenate([[0.0], SH])):
            c = c0 * r + off; half = 5.0 if stack else 2.5; top, bot = c + half, c - half
            armed = 0; n = 0; i = 5
            while i < 375:
                if armed == 0:
                    if L[i] >= top + 10: armed = 1
                    elif H[i] <= bot - 10: armed = -1
                    i += 1; continue
                if not (L[i] <= top and H[i] >= bot): i += 1; continue
                side = armed
                seg = np.arange(i * 60, i * 60 + 60)
                hit = seg[(lo[seg] <= top)] if side == 1 else seg[(hi[seg] >= bot)]
                s0 = int(hit[0]) if len(hit) else i * 60
                n += 1
                h, kend = resolve(hi, lo, s0, side, top, bot)
                if h >= 0:
                    sp = (last[max(s0 - 300, 0)] - last[s0]) * side          # pts travelled toward the zone
                    pdl = -(cd[s0] - cd[max(s0 - 300, 0)]) * side             # aggressive volume pushing into the zone
                    out.append((day, int(k > 0), int(stack), side, n, s0 // 60, round(sp, 2), round(pdl, 1), regime,
                                int(min(abs(c - onh), abs(c - onl)) <= 10), int(abs(c - vwap[s0]) <= 10),
                                round(abs(last[s0] - op) / em_nq, 3) if em_nq > 0 else -1, h))
                armed = 0
                i = kend // 60 + 1
    return out

if __name__ == "__main__":
    days = sorted(Z)
    with Pool(2) as pool:
        res = []
        for n, o in enumerate(pool.imap_unordered(one, days, chunksize=4)):
            res += o
            if n % 50 == 0: print(n, len(res), flush=True)
    pd.DataFrame(res, columns=["day", "shifted", "stack", "side", "touch_n", "minute", "speed5", "push_d5", "regime", "near_on",
                               "near_vwap", "ext_em", "hold"]).to_csv("/home/claude/tape/visits.csv.gz", index=False)
    print("done", len(res))
