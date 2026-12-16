"""Footprint signals at the NDX-led zones, on Creo's NQ tape (trades with aggressor side), ~346 days.
Decided before looking at results:
- Zones: NDX-led centres (QQQ) x NQ/QQQ at 9:31; stacks +/-5 NQ pts, singles +/-2.5.  Baseline: same zones moved 15-60 pts (10 shifts).
- A visit: price comes into a zone after being 10+ pts away (9:35-15:45). It ends when price leaves the zone on the
  far side by 5+ pts (break), goes 15 pts back the other way, or after 20 minutes.
- 1-minute bars from the tape. Signals checked on each closed bar of the visit that made the visit's extreme (support:
  lowest low; resistance: highest high). First occurrence of each signal per visit:
    touch      : first bar in the zone (no order flow)
    rejection  : bar closes in its upper half (support) / lower half (resistance)
    delta_div  : bar made the new low but its delta is positive (support) / new high with negative delta
    exhaustion : aggressive sellers at the bar's low <= 20% of those 1-2 ticks above (10+ contracts there), closed off the low
    absorption : bar volume >= 1.5x median of the last 20 bars and it closed in its upper half
    cvd_div    : a lower low than an earlier low in the visit (2+ bars before) while cumulative delta is higher
    combo      : rejection + (delta_div or exhaustion)
- Trade: enter at the bar close; stop 1 pt past the visit extreme (top/bottom tick style); skip if risk < 1.5 or > 15 pts;
  target 2.5R; exit at 60 min / 15:58 otherwise; 0.5 pt round-trip cost. Resolved on 1-second highs/lows (same second = stop)."""
import json, sys, numpy as np, pandas as pd
from multiprocessing import Pool
TAPE = "/mnt/user-data/uploads/research/nq_tape_cache/"
Z = json.load(open("/home/claude/tape/zones.json"))
rng = np.random.default_rng(3)
SH = np.array([s * (1 if rng.random() < .5 else -1) for s in rng.uniform(15, 60, 10)])
SIGS = ["touch", "rejection", "delta_div", "exhaustion", "absorption", "cvd_div", "combo"]

def one(day):
    try:
        t = pd.read_parquet(TAPE + day + ".parquet")
    except Exception: return []
    ts = t.ts.dt.tz_convert("America/New_York")
    sec = ((ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second) - 9.5 * 3600).to_numpy()
    m = (sec >= 0) & (sec < 23400)
    if m.sum() < 50000: return []
    sec = sec[m].astype(int); p = t.price.to_numpy()[m]; v = t["size"].to_numpy()[m]; b = t.buy.to_numpy()[m]
    pre = t.price.to_numpy()[(sec_all := ((ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second) - 9.5 * 3600).to_numpy()) < 60]
    nq931 = pre[-1] if len(pre) else p[0]
    z = Z.get(day)
    if not z: return []
    r = nq931 / z["S"]
    # 1-second high/low/last
    S = 23400
    hi = np.full(S, -np.inf); lo = np.full(S, np.inf)
    np.maximum.at(hi, sec, p); np.minimum.at(lo, sec, p)
    last = pd.Series(p).groupby(sec).last().reindex(range(S)).ffill().bfill().to_numpy()
    hi = np.where(np.isinf(hi), last, hi); lo = np.where(np.isinf(lo), last, lo)
    # 1-minute bars
    mi = sec // 60
    df = pd.DataFrame(dict(mi=mi, p=p, v=v, d=np.where(b, v, -v)))
    g = df.groupby("mi")
    bars = pd.DataFrame(dict(o=g.p.first(), h=g.p.max(), l=g.p.min(), c=g.p.last(), vol=g.v.sum(), dl=g.d.sum())).reindex(range(390))
    bars[["o", "h", "l", "c"]] = bars[["o", "h", "l", "c"]].ffill().bfill(); bars[["vol", "dl"]] = bars[["vol", "dl"]].fillna(0)
    # exhaustion: aggressive volume AT the extreme vs the 2 ticks just inside it (sellers at the low / buyers at the high)
    sv = df[df.d < 0].groupby(["mi", "p"]).v.sum().to_dict(); bv = df[df.d > 0].groupby(["mi", "p"]).v.sum().to_dict()
    lw, hg = bars.l.to_numpy(), bars.h.to_numpy()
    ex_lo = np.array([(sv.get((i, lw[i]), 0), sv.get((i, lw[i] + .25), 0) + sv.get((i, lw[i] + .5), 0)) for i in range(390)])
    ex_hi = np.array([(bv.get((i, hg[i]), 0), bv.get((i, hg[i] - .25), 0) + bv.get((i, hg[i] - .5), 0)) for i in range(390)])
    O, H, Lo, C, V, D = (bars[c].to_numpy() for c in ("o", "h", "l", "c", "vol", "dl"))
    cvd = np.cumsum(D)
    medv = pd.Series(V).rolling(20, min_periods=5).median().shift(1).to_numpy()

    def resolve(entry_s, entry, stop, tgt, side):
        end = min(entry_s + 3600, 23280)
        if entry_s + 1 >= end: return None
        H1, L1 = hi[entry_s + 1:end], lo[entry_s + 1:end]
        if side == 1: st = np.argmax(L1 <= stop) if (L1 <= stop).any() else 10**9; tg = np.argmax(H1 >= tgt) if (H1 >= tgt).any() else 10**9
        else: st = np.argmax(H1 >= stop) if (H1 >= stop).any() else 10**9; tg = np.argmax(L1 <= tgt) if (L1 <= tgt).any() else 10**9
        risk = abs(entry - stop)
        if st == 10**9 and tg == 10**9: ex = last[end - 1]; return ((ex - entry) * side - 0.5) / risk
        if st <= tg: return (-risk - 0.5) / risk
        return (2.5 * risk - 0.5) / risk

    out = []
    for c0, stack in z["zones"]:
        for k, off in enumerate(np.concatenate([[0.0], SH])):
            c = c0 * r + off; half = 5.0 if stack else 2.5
            top, bot = c + half, c - half
            i = 5; armed = 0
            while i < 375:
                if armed == 0:
                    if Lo[i] >= top + 10: armed = 1
                    elif H[i] <= bot - 10: armed = -1
                    i += 1; continue
                inz = (Lo[i] <= top and H[i] >= bot)
                if not inz:
                    if armed == 1 and Lo[i] < top + 10 and Lo[i] > top: pass
                    i += 1
                    if (armed == 1 and Lo[i - 1] < top) or (armed == -1 and H[i - 1] > bot): pass
                    continue
                side = armed; armed = 0
                ext = Lo[i] if side == 1 else H[i]; ext_cvd = cvd[i]; ext_i = i; done = set(); j = i; prev_ext = None
                while j < min(i + 20, 389):
                    newx = (Lo[j] <= ext) if side == 1 else (H[j] >= ext)
                    if newx:
                        if j - ext_i >= 2: prev_ext = (ext, ext_cvd)
                        ext = Lo[j] if side == 1 else H[j]; ext_cvd = cvd[j]; ext_i = j
                    rng_ = H[j] - Lo[j]
                    upper = rng_ > 0 and ((C[j] - Lo[j]) / rng_ >= 0.5 if side == 1 else (H[j] - C[j]) / rng_ >= 0.5)
                    sig = {"touch": j == i}
                    if newx or abs((Lo[j] if side == 1 else H[j]) - ext) <= 1:
                        sig["rejection"] = upper
                        sig["delta_div"] = (D[j] > 0) if side == 1 else (D[j] < 0)
                        at, ins = ex_lo[j] if side == 1 else ex_hi[j]
                        sig["exhaustion"] = ins >= 10 and at <= 0.2 * ins and ((C[j] > Lo[j]) if side == 1 else (C[j] < H[j]))
                        sig["absorption"] = not np.isnan(medv[j]) and V[j] >= 1.5 * medv[j] and upper
                        sig["cvd_div"] = newx and prev_ext is not None and ((cvd[j] > prev_ext[1]) if side == 1 else (cvd[j] < prev_ext[1]))
                        sig["combo"] = upper and (sig["delta_div"] or sig["exhaustion"])
                    for s, on in sig.items():
                        if on and s not in done:
                            done.add(s)
                            entry = C[j]; stop = ext - side * 1.0; risk = (entry - stop) * side
                            if 1.5 <= risk <= 15:
                                R = resolve((j + 1) * 60 - 1, entry, stop, entry + side * 2.5 * risk, side)
                                if R is not None: out.append((day, int(k > 0), int(stack), s, side, round(R, 3), round(risk, 2), j))
                    # visit ends
                    if side == 1 and (Lo[j] < bot - 5 or H[j] >= ext + 15): break
                    if side == -1 and (H[j] > top + 5 or Lo[j] <= ext - 15): break
                    j += 1
                i = j + 1
    return out

if __name__ == "__main__":
    days = sorted(Z)
    if len(sys.argv) > 1: days = days[:int(sys.argv[1])]
    with Pool(2) as pool:
        res = []
        for n, o in enumerate(pool.imap_unordered(one, days, chunksize=4)):
            res += o
            if n % 25 == 0: print(n, len(res), flush=True)
    pd.DataFrame(res, columns=["day", "shifted", "stack", "sig", "side", "R", "risk", "bar"]).to_csv("/home/claude/tape/trades.csv.gz", index=False)
    print("done", len(res))
