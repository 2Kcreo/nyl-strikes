"""Options-flow entry triggers at the Stacked levels, 2 years (research only).

ThetaData VALUE plan has no trade-by-trade data, so flow is built from 1-minute option bars:
  per contract per minute: volume + VWAP (option_history_ohlc) vs the bid/ask mid around that minute
  (option_history_quote, 1m). VWAP above mid -> buyer-initiated (+1), below -> seller-initiated (-1).
  Only the two nearest expiries (0 and 1 DTE), strikes within +/-40 of spot.
Per minute (customer side, bullish = +):
  net premium  = sum sign * vol * vwap * 100, calls +, puts -
  net delta    = sum sign * vol * delta * 100 (put deltas are negative), in QQQ shares
  dealer gamma change per strike = - sum sign * vol * gamma * 100   (customers buy -> dealers short gamma)
Levels, touches and holds are the same as stack_test.py (QQQ minute path in research/ivlong, u = 0.037%).
At each touch (minute i) only flow up to minute i-1 is used. Features:
  prem_div / delta_div : price makes a new low (support) / high (resistance) into the level over the last
                         15 min vs the 15 before, but cumulative flow does NOT (higher low / lower high)
  delta_turn           : flow went against the bounce for 10 min, then turned with it in the last 5 min
  delta_with           : flow over the last 15 min points the bounce way
  gamma_hold           : dealer gamma at the level's strike didn't fall over the last 30 min
  gamma_pos            : dealer gamma at the strike (morning OI + intraday change) is positive
  wall_shift           : the put wall (support) / call wall (resistance) moved onto this strike in the last 30 min
  strike_big           : volume at the level's strike in the last 15 min > 2x the average strike within $3 of price
  strike_with          : premium at the level's strike in the last 15 min points the bounce way
Output: research/flow/touches_<first day>.csv.gz
Usage: python flow_build.py 2024-11-18 2025-03-31
"""
import sys, json, datetime as dt, time
from pathlib import Path
import numpy as np, pandas as pd
import engine, ivlong
from stack_test import walls, stacks

ROOT = Path(__file__).resolve().parent
R = ROOT / "research"
OUT = R / "flow"; OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(7)


def day_flow(day, path):
    """Returns per-minute arrays (390) and per-strike matrices, or None."""
    q = ivlong.call("option_history_quote", symbol="QQQ", expiration="*", date=day, interval="1m", max_dte=1, strike_range=40)
    if q is None: return None
    q = q.copy()
    q["exp"] = pd.to_datetime(q.expiration).dt.date
    exps = sorted(q.exp.unique())[:2]
    q = q[q.exp.isin(exps)]
    ts = pd.to_datetime(q.timestamp); q["m"] = (ts.dt.hour * 60 + ts.dt.minute) - (9 * 60 + 30)
    q = q[(q.bid > 0) & (q.ask > 0) & (q.m >= 0) & (q.m <= 390)]
    q["mid"] = (q.bid + q.ask) / 2; q["spr"] = q.ask - q.bid
    q["call"] = q.right.astype(str).str.upper().str.startswith("C")
    bars = []
    for ex in exps:
        b = ivlong.call("option_history_ohlc", symbol="QQQ", expiration=ex, date=day, interval="1m", strike_range=40)
        if b is not None: bars.append(b)
    if not bars: return None
    b = pd.concat(bars)
    b = b[b.volume > 0].copy()
    b["exp"] = pd.to_datetime(b.expiration).dt.date
    ts = pd.to_datetime(b.timestamp); b["m"] = (ts.dt.hour * 60 + ts.dt.minute) - (9 * 60 + 30)
    b = b[(b.m >= 0) & (b.m < 390)]
    b["call"] = b.right.astype(str).str.upper().str.startswith("C")
    key = ["exp", "strike", "call", "m"]
    qa = q[key + ["mid", "spr"]]
    qb = qa.assign(m=qa.m - 1).rename(columns={"mid": "mid2", "spr": "spr2"})   # quote at the end of the minute
    b = b.merge(qa, on=key, how="left").merge(qb, on=key, how="left")
    b["midx"] = b[["mid", "mid2"]].mean(axis=1); b["sprx"] = b[["spr", "spr2"]].mean(axis=1)
    b = b.dropna(subset=["midx", "vwap"])
    b = b[b.vwap > 0]
    edge = 0.1 * b.sprx
    b["sign"] = np.where(b.vwap > b.midx + edge, 1, np.where(b.vwap < b.midx - edge, -1, 0))
    # greeks at that minute (spot from the QQQ minute path)
    px = np.array([np.nan if x is None else x for x in path], float)
    px = pd.Series(px).ffill().bfill().to_numpy()
    S = px[b.m.to_numpy()]
    T = np.array([(dt.datetime.combine(e, dt.time(16, 0)) - dt.datetime.combine(day, dt.time(9, 30)) - dt.timedelta(minutes=int(m))).total_seconds()
                  for e, m in zip(b.exp, b.m)]) / (365 * 86400)
    T = np.maximum(T, 1 / (365 * 24 * 12))
    K = b.strike.to_numpy(float); C = b.call.to_numpy()
    iv = engine.solve_iv(b.midx.to_numpy(float), S, K, T, C)
    iv = np.where(np.isnan(iv), 0.2, iv)
    sq = iv * np.sqrt(T); d1 = (np.log(S / K) + (engine.R + iv * iv / 2) * T) / sq
    from scipy.special import ndtr
    delta = np.where(C, ndtr(d1), ndtr(d1) - 1)
    gamma = np.exp(-d1 * d1 / 2) / np.sqrt(2 * np.pi) / (S * sq)
    sv = b.sign.to_numpy() * b.volume.to_numpy()
    b["prem"] = sv * b.vwap.to_numpy() * 100 * np.where(C, 1, -1)
    b["dlt"] = sv * delta * 100
    b["dgam"] = -sv * gamma * 100 * S * S * 0.01            # dealer $ gamma per 1% move
    b["vol"] = b.volume
    b["cbuy"] = np.where(C, 0, sv)                           # net customer puts bought (for put wall)
    b["ccall"] = np.where(C, sv, 0)
    m = np.arange(390)
    prem = b.groupby("m").prem.sum().reindex(m, fill_value=0).to_numpy()
    dlt = b.groupby("m").dlt.sum().reindex(m, fill_value=0).to_numpy()
    strikes = np.sort(b.strike.unique())
    piv = lambda col: b.pivot_table(index="m", columns="strike", values=col, aggfunc="sum").reindex(index=m, columns=strikes, fill_value=0).fillna(0).to_numpy()
    return dict(px=px, prem=np.cumsum(prem), dlt=np.cumsum(dlt), strikes=strikes,
                dgam=np.cumsum(piv("dgam"), axis=0), vol=piv("vol"), sprem=piv("prem"),
                cput=np.cumsum(piv("cbuy"), axis=0), ccall=np.cumsum(piv("ccall"), axis=0),
                nbars=len(b), signed=float((b.sign != 0).mean()))


def levels(j, n):
    S = j["S"]; u = S * 0.00037; conv = S / n["S_ndx"]
    items = []
    for k, dens, nt in j["nyl"]:
        if dens <= 12: items.append((float(k), "NYL", 0, dens, 9))
    for k, side, sc, layer in walls(j["cand"], j["cand_cols"], S, j["pc_all"]):
        if layer <= 12: items.append((k, "IVQ", sc, layer, side))
    for k, side, sc, layer in walls(n["cand"], n["cand_cols"], n["S_ndx"], n["pc_all"]):
        if layer <= 12: items.append((round(k * conv, 3), "IVN", sc, layer, side))
    G = {}
    for st in stacks(items, 0.5 * u):
        if len(st) >= 2:
            nyl = [x for x in st if x[1] == "NYL"]; iv = [x for x in st if x[1] != "NYL"]
            G.setdefault("Stack 2+", []).append(nyl[0][0] if nyl else max(iv, key=lambda x: x[2])[0])
        else:
            G.setdefault("Single", []).append(st[0][0])
    return G


def features(F, i, L, side, oi_gex):
    px, P, D = F["px"], F["prem"], F["dlt"]
    f = {}
    if i < 31: return None
    a, b0, c0 = i - 30, i - 15, i            # windows [a, b0) and [b0, c0), flow up to i-1
    def div(flow):
        if side == 1:
            return px[b0:c0 + 1].min() < px[a:b0].min() and flow[b0 - 1:c0].min() > flow[a - 1:b0 - 1].min()
        return px[b0:c0 + 1].max() > px[a:b0].max() and flow[b0 - 1:c0].max() < flow[a - 1:b0 - 1].max()
    f["prem_div"] = div(P); f["delta_div"] = div(D)
    f["price_newext"] = (px[b0:c0 + 1].min() < px[a:b0].min()) if side == 1 else (px[b0:c0 + 1].max() > px[a:b0].max())
    f["delta_turn"] = side * (D[i - 1] - D[i - 6]) > 0 and side * (D[i - 6] - D[i - 16]) < 0
    f["delta_with"] = side * (D[i - 1] - D[i - 16]) > 0
    f["prem_with"] = side * (P[i - 1] - P[i - 16]) > 0
    ks = F["strikes"]
    if not len(ks): return f
    j = int(np.abs(ks - L).argmin())
    near = abs(ks[j] - L) <= 0.5
    if near:
        g_now, g_30 = F["dgam"][i - 1, j], F["dgam"][i - 31, j]
        f["gamma_hold"] = g_now >= g_30
        f["gamma_pos"] = (oi_gex.get(float(ks[j]), 0.0) + g_now) > 0
        v15 = F["vol"][i - 15:i, j].sum()
        nb = np.abs(ks - px[i - 1]) <= 3                      # strikes within $3 of price: the busy ones
        avg = F["vol"][:i, nb].sum() / max(1, i) * 15 / max(1, nb.sum())
        f["strike_big"] = v15 > 2 * avg
        f["strike_with"] = side * F["sprem"][i - 15:i, j].sum() > 0
        S = px[i - 1]
        def wall(row, below):
            mask = ks < S if below else ks > S
            if not mask.any(): return None
            return float(ks[mask][np.argmax(row[mask])])
        if side == 1:
            w_now, w_30 = wall(F["cput"][i - 1] + F["oip"], True), wall(F["cput"][i - 31] + F["oip"], True)
        else:
            w_now, w_30 = wall(F["ccall"][i - 1] + F["oic"], False), wall(F["ccall"][i - 31] + F["oic"], False)
        f["wall_shift"] = w_now is not None and abs(w_now - ks[j]) < 0.01 and w_now != w_30
    return f


def run(d0, d1):
    out = OUT / f"touches_{d0}.csv.gz"
    rows, done = [], 0
    for fpath in sorted((R / "ivlong").glob("20*.json")):
        j = json.loads(fpath.read_text()); day = dt.date.fromisoformat(j["day"])
        if not (d0 <= day <= d1): continue
        nf = R / "ivlong_ndx" / f"{day}.json"
        if not nf.exists(): continue
        n = json.loads(nf.read_text())
        t0 = time.time()
        try: F = day_flow(day, j["path"])
        except Exception as e: print(day, "flow failed", type(e).__name__, str(e)[:120]); continue
        if F is None: print(day, "no flow data"); continue
        # morning OI dealer gamma (calls +, puts -) per strike from the IV-walls candidates
        cand = pd.DataFrame(j["cand"], columns=j["cand_cols"]).set_index("k")
        S = j["S"]; u = S * 0.00037
        oi_gex = {}
        ks = F["strikes"]
        F["oip"] = np.array([float(cand.oi_put.get(k, 0)) for k in ks]); F["oic"] = np.array([float(cand.oi_call.get(k, 0)) for k in ks])
        # gamma per contract at the open for OI-based dealer gamma (calls long, puts short convention)
        T = (16 - 9.5) / (24 * 365); iv0 = j.get("atm_iv") or 0.2
        g0 = engine.greeks(S, ks.astype(float), T, iv0)[0] if len(ks) else []
        for k, g, oc, op in zip(ks, g0, F["oic"], F["oip"]): oi_gex[float(k)] = (oc - op) * g * 100 * S * S * 0.01
        px = F["px"]
        G = levels(j, n)
        lo, hi = px.min(), px.max()
        G["Random"] = list(rng.uniform(lo - 0.002 * S, hi + 0.002 * S, 40))
        for g, Ls in G.items():
            for L in set(round(x, 3) for x in Ls):
                start = 1
                for rep in range(2):
                    i = None
                    for m in range(start, 390):
                        nearp = abs(px[m] - L) <= 0.25 * u or (px[m - 1] - L) * (px[m] - L) < 0
                        if nearp and not abs(px[m - 1] - L) <= 0.25 * u: i = m; break
                    if i is None: break
                    side = 1 if px[i - 1] > L else -1
                    hold = None
                    for k in range(i + 1, min(i + 31, 390)):
                        if (px[k] - L) * side >= 1.5 * u: hold = True; break
                        if (px[k] - L) * side <= -1.5 * u: hold = False; break
                    f = features(F, i, L, side, oi_gex)
                    if f is not None:
                        rows.append(dict(day=str(day), g=g, rep=rep + 1, side=side, i=i, hold=hold, **f))
                    start = i + 1
                    while start < 390 and abs(px[start] - L) <= 1.0 * u: start += 1
        done += 1
        print(day, f"bars {F['nbars']} signed {F['signed']:.0%} touches {len(rows)} {time.time() - t0:.0f}s", flush=True)
        if done % 20 == 0: pd.DataFrame(rows).to_csv(out, index=False)
    pd.DataFrame(rows).to_csv(out, index=False)
    print("days", done, "touches", len(rows))


if __name__ == "__main__":
    run(dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2]))
