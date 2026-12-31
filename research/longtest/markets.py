"""Exam part 1 (other markets, 1-minute) and part 2 (25+ years of daily bars). `python markets.py fake` runs both on random walks."""
import sys, os, json, time, datetime as dt, urllib.request, collections, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__)); from core import *
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York"); FAKE = len(sys.argv) > 1 and sys.argv[1] == "fake"; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 0
FUT = "NQ=F ES=F YM=F RTY=F GC=F SI=F HG=F PL=F PA=F BTC=F ETH=F NKD=F CL=F NG=F".split()
STK = "QQQ SPY IWM DIA SMH XLK AAPL MSFT NVDA AMZN META GOOGL TSLA AVGO AMD NFLX JPM GS MS LLY UNH V MA COST HD CAT BA MCD ADBE CRM ORCL NOW INTU QCOM TXN AMAT LRCX KLAC MU PLTR COIN MSTR CRWD PANW UBER GE DE HON IBM LIN TMO ISRG BKNG AXP".split()
DLY = "QQQ SPY DIA IWM AAPL MSFT IBM GE JPM KO WMT XOM JNJ PG HD MCD CAT BA INTC AMZN NVDA CSCO ORCL MRK PFE".split()
def yahoo(sym, q):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?{q}"
    for i in range(4):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())["chart"]["result"][0]; z = r["indicators"]["quote"][0]; time.sleep(.25)
            return [(t, z["open"][k], z["high"][k], z["low"][k], z["close"][k], z["volume"][k] or 0) for k, t in enumerate(r.get("timestamp") or []) if None not in (z["open"][k], z["high"][k], z["low"][k], z["close"][k])]
        except Exception as e: err = e; time.sleep(2 + 2 * i)
    print(sym, "failed", err); return []
def walk(rng, fut, days=30, p=20000.):
    out = []; d = dt.date(2026, 11, 16)
    while days:
        if d.weekday() < 5:
            days -= 1; n = 1380 if fut else 390; s = dt.datetime.combine(d, dt.time(9, 30), tzinfo=ET).timestamp() if not fut else dt.datetime.combine(d - dt.timedelta(days=1), dt.time(18), tzinfo=ET).timestamp()
            for i in range(n):
                vol = (11. if (not fut or 930 <= i < 1320) else 4.) * p / 20000; q = p + np.r_[0, np.cumsum(rng.normal(0, vol / 4, 4))]; out.append((s + 60 * i, q[0], q.max(), q.min(), q[-1], rng.uniform(.5, 1.5) * vol)); p = q[-1]
        d += dt.timedelta(days=1)
    return out
def minutes(sym, fut, rng):
    if FAKE: return walk(rng, fut)
    now = int(time.time()); R = {}
    for b in range(4):
        for r in yahoo(sym, f"interval=1m&includePrePost={'true' if fut else 'false'}&period1={now - (b + 1) * 7 * 86400 + 60}&period2={now - b * 7 * 86400}"): R[r[0]] = r
    return [R[k] for k in sorted(R)]
def sessions(bars, fut):
    N = 1380 if fut else 390; D = {}
    for t, o, h, l, c, v in bars:
        z = dt.datetime.fromtimestamp(t, ET)
        if fut: q = z + dt.timedelta(hours=6); d, m = q.date(), q.hour * 60 + q.minute
        else: d, m = z.date(), z.hour * 60 + z.minute - 570
        if d.weekday() >= 5 or not 0 <= m < N or (not FAKE and d >= dt.datetime.now(ET).date()): continue
        x = D.setdefault(d, dict(h=np.full(N, np.nan), l=np.full(N, np.nan), c=np.full(N, np.nan), v=np.zeros(N))); x["h"][m], x["l"][m], x["c"][m], x["v"][m] = h, l, c, v
    out = {}
    for d, x in D.items():
        ok = ~np.isnan(x["c"]); r = ok[930:1320] if fut else ok
        if r.sum() < 330 or (fut and ok[:930].sum() < 300): continue
        i = np.where(ok, np.arange(N), 0); np.maximum.accumulate(i, out=i); f = int(np.flatnonzero(ok)[0]); i[:f] = f; c = x["c"][i]
        x["h"] = np.where(ok, x["h"], c); x["l"] = np.where(ok, x["l"], c); x["c"] = c; a, z = (930, 1320) if fut else (0, 390); x["rh"], x["rl"], x["fh"], x["fl"] = x["h"][a:z].max(), x["l"][a:z].min(), x["h"].max(), x["l"].min(); out[d] = x
    return out
rows = []; SX = []; used = []; rng = np.random.default_rng(11 + 1000 * SEED)
def add(*r): rows.append(r)
for sym, fut in ([(s, True) for s in FUT] + [(s, False) for s in STK]) if not FAKE else [(f"F{i}", True) for i in range(40)] + [(f"S{i}", False) for i in range(60)]:
    D = sessions(minutes(sym, fut, rng), fut); DAYS = sorted(D)
    if len(DAYS) < 12: print(sym, "only", len(DAYS), "full days"); continue
    px = np.concatenate([D[d]["c"] for d in DAYS]); df = np.abs(np.diff(px)); tick = np.percentile(df[df > px.mean() * 1e-7], 5); n0 = len(rows); S = SESS_F if fut else SESS_S; END = 1320 if fut else 390
    for n in range(10, len(DAYS)):
        P = [D[q] for q in DAYS[n-10:n]]; d = DAYS[n]; x = D[d]; y = P[-1]; s = float(np.mean([q["rh"] - q["rl"] for q in P])) / 330
        if 2 * s < 1.5 * tick: continue
        half, bin_ = 2.5 * s, 2 * s; C, H, L = x["c"], x["h"], x["l"]; con = lambda p: np.full(len(C), float(p)); F = {}
        lo, m = comp(P, bin_); poc, E, lv = nodes(lo, m, bin_); F["10-day POC"] = [(con(poc), 0)]; F["10-day HVN edges"] = [(con(p), 0) for p in E]; F["10-day LVNs"] = [(con(p), 0) for p in lv]
        F["Prior day high/low"] = [(con(p), 0) for p in (y["rh"], y["rl"])]; pw = (d - dt.timedelta(days=7)).isocalendar()[:2]; W = [D[q] for q in DAYS[n-10:n] if q.isocalendar()[:2] == pw]
        if len(W) >= 3: F["Prior week high/low"] = [(con(max(q["fh"] for q in W)), 0), (con(min(q["fl"] for q in W)), 0)]
        if fut: F["Overnight high/low"] = [(con(H[:930].max()), 930), (con(L[:930].min()), 930)]
        RC = C[930:1320] if fut else C; T = zz(RC, 15 * s); ti, tp = np.array([q[0] for q in T], np.int64), np.array([q[1] for q in T], float)
        for fn, items in F.items():
            for k, o in enumerate(OFF):
                e = h1 = 0
                for cen0, a0 in items:
                    cen = cen0 + o * s
                    for sn, a, z in S:
                        a = max(a, a0)
                        if a >= z: continue
                        r = react(C, H, L, cen, a, z, half, 15 * s, 10 * s)
                        if r >= 0: add(sym, d, fn, "react", k, r, 1); SX.append((sym, d, fn, sn, k, r))
                        for rule in ("reject", "reclaim"):
                            r = sim(C, H, L, cen, a, z, half, rule == "reclaim", .25 * s, 2 * s, 25 * s)
                            if not np.isnan(r): add(sym, d, fn, rule, k, r, 1)
                    if len(T): q = caught(RC, cen[930:1320] if fut else cen, 5, half, ti, tp); e += q[0]; h1 += q[1]
                add(sym, d, fn, "turn15", k, h1, e)
    if len(rows) > n0: used.append(sym)
    print(sym, "days", len(DAYS), "tick %.5g" % tick, "tests", len(rows) - n0, flush=True)
R = pd.DataFrame(rows, columns=["sym", "day", "fam", "metric", "k", "a", "b"]); R["cl"] = [f"{s}{q.isocalendar()[1]}" for s, q in zip(R.sym, R.day)]
R["grp"] = np.where(R.sym == "NQ=F", "NQ itself", np.where(R.sym.isin(FUT) | R.sym.str.fullmatch(r"F\d+"), "Other futures", "Stocks + ETFs"))
br = np.random.default_rng(3)
def edge(g, cl="cl"):
    G = g.assign(ra=np.where(g.k == 0, g.a, 0), rb=np.where(g.k == 0, g.b, 0), ca=np.where(g.k > 0, g.a, 0), cb=np.where(g.k > 0, g.b, 0)).groupby(cl)[["ra", "rb", "ca", "cb"]].sum().to_numpy(float)
    M = G.sum(0); e0 = M[0] / max(M[1], 1e-9), M[2] / max(M[3], 1e-9); S = G[br.integers(0, len(G), (1000, len(G)))].sum(1); e = S[:, 0] / np.maximum(S[:, 1], 1e-9) - S[:, 2] / np.maximum(S[:, 3], 1e-9)
    return dict(n=int(M[1]), real=round(e0[0], 4), random=round(e0[1], 4), edge=round(e0[0] - e0[1], 4), lo=round(float(np.percentile(e, 5)), 4), hi=round(float(np.percentile(e, 95)), 4))
out = {"markets": used, "first": str(R.day.min()), "last": str(R.day.max()), "minute": {}, "daily": {}}
for (f, m), g in R.groupby(["fam", "metric"]):
    o = {"ALL but NQ": edge(g[g.grp != "NQ itself"])}
    for gn, q in g.groupby("grp"): o[gn] = edge(q)
    out["minute"][f"{f} | {m}"] = o
X = pd.DataFrame(SX, columns=["sym", "day", "fam", "sn", "k", "r"]); X["fut"] = X.sym.isin(FUT) | X.sym.str.fullmatch(r"F\d+"); X["nq"] = X.sym == "NQ=F"
def matched(g):
    """edge with the control re-weighted to the real level's mix of sessions"""
    e = n = 0
    for _, q in g.groupby(["fut", "sn"]):
        a, b = q[q.k == 0].r, q[q.k > 0].r
        if len(a) and len(b): e += len(a) * (a.mean() - b.mean()); n += len(a)
    return round(e / max(n, 1), 4), n
out["matched"] = {f: {"ALL but NQ": matched(g[~g.nq]), "futures": matched(g[g.fut & ~g.nq]), "stocks": matched(g[~g.fut]), "NQ": matched(g[g.nq])} for f, g in X.groupby("fam")}
# ---- part 2: daily bars ----
dr = []; r2 = np.random.default_rng(21)
for sym in ([] if SEED else DLY):
    if FAKE:
        p = 100.; B = []
        for i in range(6500):
            st = np.cumsum(r2.normal(0, .0125 / 390 ** .5, 390)) + r2.normal(0, .006); q = p * np.exp(st); B.append((dt.date(2000, 1, 3) + dt.timedelta(days=i * 7 // 5), q[0], q.max(), q.min(), q[-1])); p = q[-1]
    else: B = [(dt.datetime.fromtimestamp(b[0], ET).date(), *b[1:5]) for b in yahoo(sym, "interval=1d&period1=0&period2=%d" % time.time()) if b[2] > b[3]]
    B = [b for b in B if b[0] >= dt.date(1998, 1, 1)]; H = np.array([b[2] for b in B]); L = np.array([b[3] for b in B]); wk = [b[0].isocalendar()[:2] for b in B]; mo = [(b[0].year, b[0].month) for b in B]
    WH, WL, MH, ML = ({} for _ in range(4))
    for i in range(len(B)):
        for K, X, key, f in ((WH, H, wk[i], max), (WL, L, wk[i], min), (MH, H, mo[i], max), (ML, L, mo[i], min)): K[key] = f(K.get(key, X[i]), X[i])
    pk = lambda seq: {b: a for a, b in zip(sorted(set(seq)), sorted(set(seq))[1:])}; pw, pm = pk(wk), pk(mo)
    for i in range(30, len(B)):
        A = float(np.mean(H[i-10:i] - L[i-10:i])); w = .02 * A
        if w < .01: continue
        V = {"Prior day high/low": (H[i-1], L[i-1]), "2 days ago high/low": (H[i-2], L[i-2])}
        if wk[i] in pw: V["Prior week high/low"] = (WH[pw[wk[i]]], WL[pw[wk[i]]])
        if mo[i] in pm: V["Prior month high/low"] = (MH[pm[mo[i]]], ML[pm[mo[i]]])
        for fn, lv in V.items():
            for k, o in enumerate(OFF):
                q = [p + o / 330 * A for p in lv]; t = [L[i] - w <= p <= H[i] + w for p in q]; dr.append((sym, B[i][0], fn, k, int(any(z and min(abs(H[i] - p), abs(L[i] - p)) <= w for z, p in zip(t, q))), int(any(t))))
Q = pd.DataFrame(dr, columns=["sym", "day", "fam", "k", "a", "b"]); Q["cl"] = [q.isocalendar()[0] * 100 + q.isocalendar()[1] for q in Q.day]
for f, g in ([] if not len(Q) else Q.groupby("fam")):
    o = {"all": edge(g), "ETFs only": edge(g[g.sym.isin(["QQQ", "SPY", "DIA", "IWM"])]), "QQQ": edge(g[g.sym == "QQQ"])}
    for a, b in ((1998, 2008), (2009, 2018), (2019, 2030)): o[f"{a}-{min(b, 2026)}"] = edge(g[(g.cl >= a * 100) & (g.cl < (b + 1) * 100)])
    out["daily"][f] = o
json.dump(out, open(f"fake{SEED}.json" if FAKE else "research/longtest/results.json", "w"), indent=1)
fm = lambda e: f"n{e['n']:6d} {100*e['real']:6.1f} vs {100*e['random']:6.1f} edge {100*e['edge']:+5.1f} [{100*e['lo']:+5.1f},{100*e['hi']:+5.1f}]{' PASS' if e['lo'] > 0 else ''}"
print("RESULT markets", len(used), out["first"], out["last"])
for k, o in sorted(out["minute"].items(), key=lambda q: (q[0].split(" | ")[1], -q[1]["ALL but NQ"]["edge"])): print("RESULT %-32s" % k, fm(o["ALL but NQ"]), "| fut", fm(o.get("Other futures", o["ALL but NQ"])), "| stk", fm(o.get("Stocks + ETFs", o["ALL but NQ"])), "| NQ", fm(o["NQ itself"]) if "NQ itself" in o else "")
for k, o in out["matched"].items(): print("RESULT matched-by-session %-24s" % k, {a: (round(100 * v[0], 1), v[1]) for a, v in o.items()})
for k, o in out["daily"].items(): print("RESULT daily %-24s" % k, " || ".join(f"{a}: {fm(e)}" for a, e in o.items()))
