"""Per-minute options flow series for QQQ and NDXP (0-1 DTE), 2 years, research only.
Same signing as flow_build.py (1-minute bar VWAP vs the bid/ask mid: above = customer buying, below = selling).
Saves research/flowseries/<SYM>/<day>.csv.gz with 390 rows (minute 0 = 9:30):
  vol (contracts), prem (net customer premium $, calls +, puts -), dlt (net customer delta, underlying shares),
  dgam (dealer $ gamma change per 1%), cvol / pvol (call / put contracts), signed share of volume.
Stops by itself before the live strikes build (10:45-16:30 UTC weekdays).
Usage: python flow_series.py QQQ 2024-11-18 2026-11-17"""
import sys, json, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
import engine, ivlong
from scipy.special import ndtr
ROOT = Path(__file__).resolve().parent; R = ROOT / "research"
def live_window():
    n = dt.datetime.utcnow(); return n.weekday() < 5 and (10 * 60 + 45) <= n.hour * 60 + n.minute < (16 * 60 + 30)
def one(sym, day):
    out = R / "flowseries" / sym; out.mkdir(parents=True, exist_ok=True); f = out / f"{day}.csv.gz"
    if f.exists(): return "exists"
    jq = R / "ivlong" / f"{day}.json"
    if not jq.exists(): return "no QQQ path"
    j = json.loads(jq.read_text()); path = np.array([np.nan if x is None else x for x in j["path"]], float)
    path = pd.Series(path).ffill().bfill().to_numpy()
    if sym == "NDXP":
        jn = R / "ivlong_ndx" / f"{day}.json"
        if not jn.exists(): return "no NDX day"
        n = json.loads(jn.read_text()); path = path * n["S_ndx"] / n["S_qqq"]
    sr = 25 if sym == "QQQ" else 30
    q = ivlong.call("option_history_quote", symbol=sym, expiration="*", date=day, interval="1m", max_dte=1, strike_range=sr)
    if q is None: return "no quotes"
    q = q.copy(); q["exp"] = pd.to_datetime(q.expiration).dt.date
    exps = sorted(q.exp.unique())[:2]; q = q[q.exp.isin(exps)]
    ts = pd.to_datetime(q.timestamp); q["m"] = (ts.dt.hour * 60 + ts.dt.minute) - 570
    q = q[(q.bid > 0) & (q.ask > 0) & (q.m >= 0) & (q.m <= 390)]
    q["mid"] = (q.bid + q.ask) / 2; q["spr"] = q.ask - q.bid; q["call"] = q.right.astype(str).str.upper().str.startswith("C")
    bars = [b for ex in exps for b in [ivlong.call("option_history_ohlc", symbol=sym, expiration=ex, date=day, interval="1m", strike_range=sr)] if b is not None]
    if not bars: return "no bars"
    b = pd.concat(bars); b = b[b.volume > 0].copy(); b["exp"] = pd.to_datetime(b.expiration).dt.date
    ts = pd.to_datetime(b.timestamp); b["m"] = (ts.dt.hour * 60 + ts.dt.minute) - 570
    b = b[(b.m >= 0) & (b.m < 390)]; b["call"] = b.right.astype(str).str.upper().str.startswith("C")
    key = ["exp", "strike", "call", "m"]; qa = q[key + ["mid", "spr"]]
    qb = qa.assign(m=qa.m - 1).rename(columns={"mid": "mid2", "spr": "spr2"})
    b = b.merge(qa, on=key, how="left").merge(qb, on=key, how="left")
    b["midx"] = b[["mid", "mid2"]].mean(axis=1); b["sprx"] = b[["spr", "spr2"]].mean(axis=1)
    b = b.dropna(subset=["midx", "vwap"]); b = b[b.vwap > 0]
    edge = 0.1 * b.sprx
    b["sign"] = np.where(b.vwap > b.midx + edge, 1, np.where(b.vwap < b.midx - edge, -1, 0))
    S = path[b.m.to_numpy()]
    T = np.array([(dt.datetime.combine(e, dt.time(16, 0)) - dt.datetime.combine(day, dt.time(9, 30)) - dt.timedelta(minutes=int(m))).total_seconds()
                  for e, m in zip(b.exp, b.m)]) / (365 * 86400)
    T = np.maximum(T, 1 / (365 * 24 * 12)); K = b.strike.to_numpy(float); C = b.call.to_numpy()
    iv = engine.solve_iv(b.midx.to_numpy(float), S, K, T, C); iv = np.where(np.isnan(iv), 0.2, iv)
    sq = iv * np.sqrt(T); d1 = (np.log(S / K) + (engine.R + iv * iv / 2) * T) / sq
    delta = np.where(C, ndtr(d1), ndtr(d1) - 1); gamma = np.exp(-d1 * d1 / 2) / np.sqrt(2 * np.pi) / (S * sq)
    sv = b.sign.to_numpy() * b.volume.to_numpy()
    b["prem"] = sv * b.vwap.to_numpy() * 100 * np.where(C, 1, -1); b["dlt"] = sv * delta * 100
    b["dgam"] = -sv * gamma * 100 * S * S * 0.01; b["cvol"] = np.where(C, b.volume, 0); b["pvol"] = np.where(C, 0, b.volume)
    b["svol"] = np.abs(b.sign) * b.volume
    m = np.arange(390); g = b.groupby("m")
    df = pd.DataFrame({c: g[c].sum().reindex(m, fill_value=0) for c in ("prem", "dlt", "dgam", "cvol", "pvol", "svol")})
    df.insert(0, "vol", df.cvol + df.pvol); df.insert(0, "px", path[:390]); df.index.name = "m"
    df.round(3).to_csv(f, compression="gzip")
    return f"ok bars={len(b)} signed={float((b.sign != 0).mean()):.2f}"
def main():
    syms = sys.argv[1].split(","); a, z = dt.date.fromisoformat(sys.argv[2]), dt.date.fromisoformat(sys.argv[3])
    for sym in syms:
        d = a
        while d <= z:
            if live_window(): print("stopping: live window"); return
            if d.weekday() < 5:
                try: print(sym, d, one(sym, d), flush=True)
                except Exception as e: print(sym, d, "FAILED", type(e).__name__, str(e)[:200], flush=True)
            d += dt.timedelta(days=1)
if __name__ == "__main__":
    main()
