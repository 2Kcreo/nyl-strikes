"""GEX + DEX levels for QQQ and NDX (NDX + NDXP together), in NQ points. One file per day, written once, never changed after.

Known at the time: this morning's open interest (posted ~6:30 ET), yesterday's closing option prices, and prices up to 6:25 ET.
  GEX per strike = gamma x open interest x 100 x price^2 x 1%      calls +, puts -   ($ per 1% move)
  DEX per strike = delta x open interest x 100 x price             calls +, puts -   ($ of stock)
Expiries: today to 35 days out. AM-settled monthly NDX options are dropped on their expiry day (they are gone at the open).
Strike -> NQ: QQQ uses NQ/QQQ from 6:00-6:25 ET. NDX doesn't trade then, so it uses yesterday's NQ/NDX close ratio moved by the
same change as NQ/QQQ (on a QQQ ex-dividend morning only by carry).
Usage: python gexdex.py            today (does nothing before 6:30 ET, or once today's file is final)
       python gexdex.py 2026-10-06 2026-12-29     rebuild history (stops before the live build window)"""
import os, sys, json, datetime as dt, statistics as st
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
from scipy.special import ndtr
import engine, feeds
ROOT = Path(__file__).resolve().parent; OUT = ROOT / "docs" / "data" / "gexdex"; OUT.mkdir(parents=True, exist_ok=True)
ET = ZoneInfo("America/New_York"); theta = feeds.Theta(lambda: os.environ.get("THETADATA_API_KEY", ""))
MAXD, WINDOW, TOP, CARRY = 35, 0.035, 8, 0.033
def call(fn, tries=4, **kw):
    import time
    for i in range(tries):
        try:
            d = theta._df(fn, **kw); return d if d is not None and len(d) else None
        except Exception as e:
            m = str(e)
            if "No data" in m or "NoDataFound" in type(e).__name__: return None
            print(f"  {fn} {kw.get('symbol')} try {i + 1}: {type(e).__name__}")
            if "UNAUTHENTICATED" in m or "Invalid session" in m: theta.client = None
            time.sleep(3 * (i + 1))
    return None
def live_window():
    n = dt.datetime.now(dt.timezone.utc); return n.weekday() < 5 and 10 * 60 + 45 <= n.hour * 60 + n.minute < 16 * 60 + 30
class Px:
    """Yahoo bars keyed by bar END time (ET)."""
    def __init__(self, interval, rng):
        Y = feeds.Yahoo(); w = dt.timedelta(minutes=int(interval[:-1])); self.b = {}
        for s in ("NQ=F", "QQQ", "^NDX"): self.b[s] = {x[0] + w: x[4] for x in Y.bars(s, interval, rng)}
    def between(self, s, day, a, z): return {t: v for t, v in self.b[s].items() if t.date() == day and a < t.time() <= z}
    def last_close(self, day):
        """the last cash session before `day`: (date, NQ/QQQ, NQ/NDX, QQQ close, NDX close) from its final 30 minutes"""
        for back in range(1, 7):
            d = day - dt.timedelta(days=back); n = self.between("^NDX", d, dt.time(9, 30), dt.time(16, 0))
            if len(n) < 20: continue
            z = max(n); a = z - dt.timedelta(minutes=30); q, f = self.b["QQQ"], self.b["NQ=F"]
            ts = [t for t in n if t > a and t in q and t in f]
            if len(ts) < 3: continue
            return d, st.median(f[t] / q[t] for t in ts), st.median(f[t] / n[t] for t in ts), q[max(ts)], n[max(ts)]
        return None
def chain(sym, day, P, hist):
    oi = call("option_history_open_interest", symbol=sym, expiration="*", date=day, max_dte=MAXD)
    if oi is None and not hist: oi = call("option_snapshot_open_interest", symbol=sym, expiration="*", max_dte=MAXD)
    eod = call("option_history_eod", symbol=sym, expiration="*", start_date=P, end_date=P, max_dte=MAXD + 5)
    return oi, eod
def rows(sym, oi, eod, day, P, S, prevC):
    """one row per contract with delta and gamma at price S this morning"""
    oi, eod = engine._prep(oi), engine._prep(eod)
    eod["mid"] = np.where((eod.bid > 0) & (eod.ask > 0), (eod.bid + eod.ask) / 2, eod.close); tP = dt.datetime.combine(P, dt.time(16, 0))
    e = eod[(eod.exp > P) & (eod.mid > 0) & ((eod.call & (eod.strike >= prevC)) | (~eod.call & (eod.strike <= prevC))) & ((eod.strike / prevC - 1).abs() < 0.12)].copy()
    e["T"] = [(dt.datetime.combine(x, dt.time(16, 0)) - tP).total_seconds() / (365 * 86400) for x in e.exp]
    e["iv"] = engine.solve_iv(e.mid.to_numpy(float), prevC, e.strike.to_numpy(float), e["T"].to_numpy(float), e.call.to_numpy())
    iv = e.dropna(subset=["iv"])[["exp", "strike", "iv"]].sort_values("strike")
    o = oi[oi.open_interest > 0].copy(); o["dte"] = [(x - day).days for x in o.exp]
    o = o[(o.dte >= 0) & (o.dte <= MAXD) & ((o.strike / S - 1).abs() <= 0.08)]
    if sym == "NDX": o = o[o.exp != day]                                   # AM-settled: gone at today's open
    parts = [pd.merge_asof(g.sort_values("strike"), iv[iv.exp == x][["strike", "iv"]], on="strike", direction="nearest") for x, g in o.groupby("exp") if (iv.exp == x).sum() >= 3]
    if not parts: return None
    o = pd.concat(parts).dropna(subset=["iv"]); T0 = dt.datetime.combine(day, dt.time(9, 30))
    o["T"] = [max((dt.datetime.combine(x, dt.time(16, 0)) - T0).total_seconds(), 1800) / (365 * 86400) for x in o.exp]
    return o[["strike", "exp", "call", "open_interest", "iv", "T"]]
def exposure(o, S):
    K, T, iv, OI, C = o.strike.to_numpy(float), o["T"].to_numpy(float), o.iv.to_numpy(float), o.open_interest.to_numpy(float), o.call.to_numpy(bool)
    g = engine.greeks(S, K, T, iv)[0]; d = ndtr((np.log(S / K) + (engine.R + iv * iv / 2) * T) / (iv * np.sqrt(T))); d = np.where(C, d, d - 1)
    return np.where(C, 1, -1) * g * OI * 100 * S * S * 0.01, d * OI * 100 * S
def flip(o, S):
    grid = S * np.linspace(0.96, 1.04, 161); net = np.array([exposure(o, s)[0].sum() for s in grid]); x = np.nonzero(np.diff(np.sign(net)))[0]
    if not len(x): return None
    i = x[np.argmin(np.abs(grid[x] - S))]; return float(grid[i] - net[i] * (grid[i + 1] - grid[i]) / (net[i + 1] - net[i]))
def product(name, o, S, ratio):
    gex, dex = exposure(o, S); o = o.assign(g=gex, d=dex)
    b = pd.DataFrame({"g": o.groupby("strike").g.sum(), "d": o.groupby("strike").d.sum(), "gc": o[o.call].groupby("strike").g.sum(), "gp": o[~o.call].groupby("strike").g.sum(),
                      "dc": o[o.call].groupby("strike").d.sum(), "dp": o[~o.call].groupby("strike").d.sum()}).fillna(0)
    b = b[(b.index / S - 1).to_series(index=b.index).abs() <= WINDOW]
    lv = {}
    def add(k, **kw): lv.setdefault(float(k), {}).update(kw)
    for col, key in (("g", "gex"), ("d", "dex")):
        r = b[col].abs().sort_values(ascending=False)[:TOP]
        for i, k in enumerate(r.index): add(k, **{key + "_rank": i + 1})
    for side in (b.g[b.g > 0].nlargest(TOP), b.g[b.g < 0].nsmallest(TOP)):    # also the biggest + and the biggest - GEX strikes (no rank, so older studies ignore them)
        for k in side.index: add(k)
    walls = {"call_wall": b.gc.idxmax(), "put_wall": b.gp.idxmin(), "call_dex": b.dc.idxmax(), "put_dex": b.dp.idxmin()}
    for w, k in walls.items(): add(k); lv[float(k)].setdefault("walls", []).append(w)
    levels = [dict(src=name, k=k, nq=round(k * ratio * 4) / 4, gex=round(float(b.g[k]) / 1e6, 1), dex=round(float(b.d[k]) / 1e6, 1), **v) for k, v in sorted(lv.items(), reverse=True)]
    f = flip(o, S)
    return {"spot": round(S, 2), "ratio": round(ratio, 6), "net_gex": round(float(gex.sum()) / 1e6, 1), "net_dex": round(float(dex.sum()) / 1e6, 1),
            "flip": None if f is None else {"k": round(f, 2), "nq": round(f * ratio * 4) / 4}, "contracts": int(len(o)), "levels": levels}
def build(day, px, hist):
    f = OUT / f"{day}.json"
    if f.exists() and json.loads(f.read_text()).get("final") and not hist: return "already final"
    if day.weekday() >= 5: return "weekend"
    lc = px.last_close(day)
    if lc is None: return "no prior close prices"
    P, rq0, rn0, qC, nC = lc; q, n = px.between("QQQ", day, dt.time(6, 0), dt.time(6, 25)), px.between("NQ=F", day, dt.time(6, 0), dt.time(6, 25))
    ts = sorted(t for t in q if t in n); days = (day - P).days; carry = 1 - CARRY * days / 365
    if len(ts) >= 3:
        rq = st.median(n[t] / q[t] for t in ts); ch = rq / rq0; exdiv = 1.0008 < ch < 1.004   # bigger = Yahoo switched NQ contract overnight
        rn = rn0 * (carry if exdiv else ch); nq0 = n[ts[-1]]; how = "6:00-6:25 lock" + (" (QQQ ex-dividend)" if exdiv else "")
    else:
        z = dt.datetime.combine(day, dt.time(6, 25)); m = [v for t, v in sorted(px.b["NQ=F"].items()) if z - dt.timedelta(days=4) < t <= z]
        if not m: return "no NQ price"
        rq, rn, nq0, how = rq0 * carry, rn0 * carry, m[-1], "yesterday's close + carry"
    out = {"day": str(day), "built": dt.datetime.now(ET).strftime("%Y-%m-%d %H:%M ET"), "prior_day": str(P), "ratio_from": how, "nq_ref": round(nq0, 2),
           "nqf": [[int(t.replace(tzinfo=ET).timestamp()), round(v, 2)] for t, v in sorted(n.items()) if t.minute % 5 == 0], "final": True}
    oi, eod = chain("QQQ", day, P, hist)
    if oi is None: return "today's open interest isn't out yet (or market holiday)"
    if eod is None: return "no prior-day QQQ option prices"
    o = rows("QQQ", oi, eod, day, P, nq0 / rq, qC)
    if o is None: return "QQQ rows didn't match"
    out["QQQ"] = product("QQQ", o, nq0 / rq, rq); parts = []
    for s in ("NDXP", "NDX"):
        oi, eod = chain(s, day, P, hist)
        r = None if oi is None or eod is None else rows(s, oi, eod, day, P, nq0 / rn, nC)
        if r is not None and len(r): parts.append(r)
    if not parts: return "no NDX rows"
    out["NDX"] = product("NDX", pd.concat(parts), nq0 / rn, rn); out["ndx_roots"] = len(parts)
    f.write_text(json.dumps(out, separators=(",", ":")))
    return f"ok NQ {nq0} QQQx{rq:.4f} NDXx{rn:.6f} {how} | net GEX {out['QQQ']['net_gex']}M / {out['NDX']['net_gex']}M"
def main():
    if not os.environ.get("THETADATA_API_KEY"): sys.exit("THETADATA_API_KEY is not set.")
    a = sys.argv[1:]
    if len(a) == 2:
        px = Px("5m", "60d"); d, z = dt.date.fromisoformat(a[0]), dt.date.fromisoformat(a[1])
        while d <= z:
            if live_window(): print("stopping: live build window"); break
            if d.weekday() < 5:
                try: print(d, build(d, px, True), flush=True)
                except Exception as e: print(d, "FAILED", type(e).__name__, str(e)[:200], flush=True)
            d += dt.timedelta(days=1)
    else:
        now = dt.datetime.now(ET)
        if now.weekday() >= 5 or now.time() < dt.time(6, 30): print("nothing to do yet"); return
        f = OUT / f"{now.date()}.json"
        if f.exists() and json.loads(f.read_text()).get("final"): print("already final"); return
        import time
        for i, (iv, rng) in enumerate((("5m", "60d"), ("5m", "60d"), ("5m", "1mo"), ("1m", "5d"))):      # 5m first: the same bars the history was built and checked with
            try:
                px = Px(iv, rng); r = build(now.date(), px, False)
                print(now.date(), iv, rng, "bars", {k: len(v) for k, v in px.b.items()}, "newest", {k: str(max(v))[5:16] if v else None for k, v in px.b.items()}, "->", r, flush=True)
            except Exception as e: r = "error"; print(now.date(), iv, rng, "FAILED", type(e).__name__, str(e)[:200], flush=True)
            if r.startswith(("ok", "already", "today's open interest")): break
            time.sleep(15)
    (OUT / "index.json").write_text(json.dumps(sorted((p.stem for p in OUT.glob("20*.json")), reverse=True)))
if __name__ == "__main__": main()
