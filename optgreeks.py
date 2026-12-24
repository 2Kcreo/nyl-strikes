"""Per-strike dealer greeks for testing 'Ticked'-style levels (research only).

For each day that has research/ivlong/<day>.json (QQQ minute path + 9:31 price), saves research/optgreeks/<day>.json:
  for 0DTE (today's expiry) and ADTE (all expiries <= 35 days): per strike net GEX (calls +, puts -), VEX, CEX,
  call OI, put OI; plus today's-expiry IV per strike (out-of-the-money side), max pain and the gamma flip.
Prior close option prices + that morning's open interest only (no look-ahead).
Stops by itself before the live strikes build (10:45-16:30 UTC on weekdays) so it never blocks ThetaData.
"""
import os, sys, json, math, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd
import engine, feeds, ivwalls

ROOT = Path(__file__).resolve().parent; OUT = ROOT / "research" / "optgreeks"; OUT.mkdir(parents=True, exist_ok=True)
theta = feeds.Theta(lambda: os.environ.get("THETADATA_API_KEY", ""))
MAXD = 35

def call(fn, tries=6, **kw):
    import time
    for i in range(tries):
        try:
            df = theta._df(fn, **kw); return df if df is not None and len(df) else None
        except Exception as e:
            msg = str(e)
            if "No data" in msg or "NoDataFound" in type(e).__name__: return None
            print(f"  {fn} try {i + 1}: {type(e).__name__}: {msg[msg.find('details'):][:90]}")
            if "UNAUTHENTICATED" in msg or "Invalid session" in msg: theta.client = None
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{fn} kept failing")

def live_window():
    n = dt.datetime.utcnow()
    return n.weekday() < 5 and (10 * 60 + 45) <= n.hour * 60 + n.minute < (16 * 60 + 30)

def one(day):
    f = OUT / f"{day}.json"
    if f.exists(): return "exists"
    src = ROOT / "research" / "ivlong" / f"{day}.json"
    if not src.exists(): return "no ivlong day"
    j = json.loads(src.read_text()); S = j["S"]; prevC = j["prevC"]
    oi = call("option_history_open_interest", symbol="QQQ", expiration="*", date=day, max_dte=MAXD)
    if oi is None: return "no OI"
    P = dt.date.fromisoformat(j["P"])
    eod = call("option_history_eod", symbol="QQQ", expiration="*", start_date=P, end_date=P, max_dte=MAXD + 1)
    if eod is None: return "no EOD"
    oi, eod = engine._prep(oi), engine._prep(eod)
    eod["mid"] = np.where((eod.bid > 0) & (eod.ask > 0), (eod.bid + eod.ask) / 2, eod.close)
    tP = dt.datetime.combine(P, dt.time(16, 0))
    e = eod[(eod.exp > P) & (eod.mid > 0) & ((eod.call & (eod.strike >= prevC)) | (~eod.call & (eod.strike <= prevC)))].copy()
    e["T"] = [(dt.datetime.combine(x, dt.time(16, 0)) - tP).total_seconds() / (365 * 86400) for x in e.exp]
    e["iv"] = engine.solve_iv(e.mid.to_numpy(float), prevC, e.strike.to_numpy(float), e["T"].to_numpy(float), e.call.to_numpy())
    ivt = e.dropna(subset=["iv"])[["exp", "strike", "iv"]].sort_values("strike")
    ivt = ivt[(ivt.iv > 0.03) & (ivt.iv < 3)]
    if not len(ivt): return "no IV"
    o = oi[oi.open_interest > 0].copy()
    o["dte"] = [(x - day).days for x in o.exp]
    o = o[(o.dte >= 0) & (o.dte <= MAXD) & ((o.strike / S - 1).abs() <= 0.08)]
    parts = []
    for ex, g in o.groupby("exp"):
        iv_e = ivt[ivt.exp == ex]
        if len(iv_e) < 3: continue
        parts.append(pd.merge_asof(g.sort_values("strike"), iv_e[["strike", "iv"]], on="strike", direction="nearest"))
    if not parts: return "no matched rows"
    o = pd.concat(parts).dropna(subset=["iv"])
    T0 = dt.datetime.combine(day, dt.time(9, 30))
    o["T"] = [max((dt.datetime.combine(x, dt.time(16, 0)) - T0).total_seconds(), 1800) / (365 * 86400) for x in o.exp]
    K, T, iv, OI = o.strike.to_numpy(float), o["T"].to_numpy(float), o.iv.to_numpy(float), o.open_interest.to_numpy(float)
    sgn = np.where(o.call, 1.0, -1.0)
    gam, van, cha = engine.greeks(S, K, T, iv)
    o["g"] = gam * OI * 100 * S * S * 0.01 * sgn
    o["v"] = van * OI * 100 * S * 0.01 * sgn
    o["c"] = cha * OI * 100 * S / 365 * sgn
    o["oc"] = np.where(o.call, OI, 0); o["op"] = np.where(o.call, 0, OI)
    out = {"day": str(day), "S": S, "prevC": prevC}
    first = min(o.exp)
    for tag, sub in (("0dte", o[o.exp == first]), ("adte", o)):
        b = sub.groupby("strike")[["g", "v", "c", "oc", "op"]].sum()
        out[tag] = [[float(k), round(r.g / 1e6, 3), round(r.v / 1e6, 3), round(r.c / 1e6, 3), int(r.oc), int(r.op)] for k, r in b.iterrows()]
    out["first_exp_is_today"] = first == day
    # gamma flip: spot where total net GEX (all expiries) changes sign, searched +/-4%
    grid = S * np.linspace(0.96, 1.04, 161); tot = []
    for s2 in grid:
        g2, _, _ = engine.greeks(s2, K, T, iv); tot.append(float((g2 * OI * sgn).sum()))
    tot = np.array(tot); fl = [float(grid[i] - tot[i] * (grid[i + 1] - grid[i]) / (tot[i + 1] - tot[i])) for i in range(len(tot) - 1) if tot[i] * tot[i + 1] < 0]
    out["flip"] = [round(x, 3) for x in fl]
    # max pain for the first expiry
    fe = o[o.exp == first]; ks = np.sort(fe.strike.unique())
    if len(ks):
        pain = [float((np.maximum(0, x - fe.strike[fe.call]) * fe.open_interest[fe.call]).sum() + (np.maximum(0, fe.strike[~fe.call] - x) * fe.open_interest[~fe.call]).sum()) for x in ks]
        out["maxpain"] = float(ks[int(np.argmin(pain))])
    # first-expiry IV smile (OTM side), for IV peaks / IV edge
    sm = ivt[ivt.exp == first]
    out["smile"] = [[float(k), round(float(v), 4)] for k, v in zip(sm.strike, sm.iv) if abs(k / S - 1) <= 0.05]
    atm = sm.iloc[(sm.strike - prevC).abs().argmin()]
    out["atm_iv"] = round(float(atm.iv), 4)
    f.write_text(json.dumps(out))
    return f"ok S={S:.2f} 0dte={len(out['0dte'])} adte={len(out['adte'])} flip={out['flip'][:2]} mp={out.get('maxpain')}"

def main():
    a, b = dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2])
    d = a
    while d <= b:
        if live_window(): print("stopping: live strikes window", flush=True); return
        if d.weekday() < 5:
            try: print(d, one(d), flush=True)
            except Exception as e: print(d, "FAILED", type(e).__name__, str(e)[:200], flush=True)
        d += dt.timedelta(days=1)

if __name__ == "__main__":
    main()
