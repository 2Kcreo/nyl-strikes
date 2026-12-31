"""Exam 2: two questions only (10-day LVN reaction, prior day high/low reclaim), ~100 stocks/ETFs, 2-minute bars, resampling whole dates."""
import sys, os, json; sys.path.insert(0, os.path.dirname(__file__)); ARG = sys.argv[1:]; sys.argv = ["x"]
import datetime as dt, time, urllib.request, numpy as np, pandas as pd
from zoneinfo import ZoneInfo
import core; from core import *
ET = ZoneInfo("America/New_York"); FAKE = ARG[:1] == ["fake"]; SEED = int(ARG[1]) if len(ARG) > 1 else 0
STK = "QQQ SPY IWM DIA SMH XLK XLF XLE XLV XLY XLI GLD SLV TLT AAPL MSFT NVDA AMZN META GOOGL TSLA AVGO AMD NFLX JPM GS MS LLY UNH V MA COST HD CAT BA MCD ADBE CRM ORCL NOW INTU QCOM TXN AMAT LRCX KLAC MU PLTR COIN MSTR CRWD PANW UBER GE DE HON IBM LIN TMO ISRG BKNG AXP ABBV ABT ACN ADI AMGN ANET APP BLK BX C CB CDNS CMG CVX DHR DIS ELV ETN FDX FI GD GILD ICE JNJ KKR LMT LOW LULU MCO MDT MRK MRVL NEE NKE NOC PEP PG PGR PH PM REGN ROP RTX SBUX SHW SNOW SNPS SPGI SYK TGT TJX TMUS TT UNP UPS VRTX WMT XOM ZTS DDOG NET SHOP TTD ZS FTNT ABNB DASH MELI ASML TSM ARM DELL SMCI HOOD RBLX".split()
def bars(sym, rng):
    if FAKE:
        out = []; d = dt.date(2026, 11, 2); p = 200.
        while d < dt.date(2026, 12, 30):
            if d.weekday() < 5:
                p *= np.exp(rng.normal(0, .006)); base = dt.datetime.combine(d, dt.time(9, 30), tzinfo=ET).timestamp()
                for i in range(195): q = p * np.exp(np.r_[0, np.cumsum(rng.normal(0, .0125 / 195 ** .5 / 2, 4))]); out.append((base + 120 * i, q[0], q.max(), q.min(), q[-1], rng.uniform(.5, 1.5) * (1 + 2 * ((i - 97) / 97) ** 2))); p = q[-1]
            d += dt.timedelta(days=1)
        return out
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=2m&range=60d&includePrePost=false"
    for k in range(4):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())["chart"]["result"][0]; z = r["indicators"]["quote"][0]; time.sleep(.3)
            return [(t, z["open"][i], z["high"][i], z["low"][i], z["close"][i], z["volume"][i] or 0) for i, t in enumerate(r["timestamp"]) if None not in (z["open"][i], z["high"][i], z["low"][i], z["close"][i])]
        except Exception as e: err = e; time.sleep(2 + 2 * k)
    print(sym, "failed", err); return []
@njit(cache=True)
def react2(C, H, L, p, a, z, half, go, thru):
    for i in range(max(a, 1), z):
        if L[i] <= p + half and H[i] >= p - half:
            side = 1 if C[i-1] > p + half else -1 if C[i-1] < p - half else 0
            if side == 0: continue
            for j in range(i, min(i + 30, len(C))):
                if (side == 1 and C[j] < p - half - thru) or (side == -1 and C[j] > p + half + thru): return 0
                if (side == 1 and H[j] >= p + half + go) or (side == -1 and L[j] <= p - half - go): return 1
            return 0
    return -1
@njit(cache=True)
def reclaim2(C, H, L, p, a, z, half, tick, rmin, rmax):
    i = max(a, 1)
    while i < z:
        if not (L[i] <= p + half and H[i] >= p - half): i += 1; continue
        side = 1 if C[i-1] > p + half else -1 if C[i-1] < p - half else 0
        if side == 0: i += 1; continue
        ext = L[i] if side == 1 else H[i]; broke = False
        for q in range(i, min(i + 5, len(C))):
            ext = min(ext, L[q]) if side == 1 else max(ext, H[q])
            if (C[q] < p - half) if side == 1 else (C[q] > p + half): broke = True
            if broke and ((C[q] > p + half + tick) if side == 1 else (C[q] < p - half - tick)):
                e = C[q]; risk = (e - (ext - side * 4 * tick)) * side
                if risk < rmin or risk > rmax: return np.nan
                k = q
                for k in range(q + 1, min(q + 16, len(C))):
                    if (L[k] <= e - risk) if side == 1 else (H[k] >= e + risk): return -1.0
                    if (H[k] > e + 2 * risk) if side == 1 else (L[k] < e - 2 * risk): return 2.0
                return (C[k] - e) * side / risk
        i += 1
    return np.nan
rng = np.random.default_rng(77 + SEED); rows = []; used = 0; N = 195
for sym in ([f"S{i}" for i in range(140)] if FAKE else STK):
    D = {}
    for t, o, h, l, c, v in bars(sym, rng):
        z = dt.datetime.fromtimestamp(t, ET); m = z.hour * 60 + z.minute - 570
        if 0 <= m < 390 and m % 2 == 0 and (FAKE or z.date() < dt.datetime.now(ET).date()): x = D.setdefault(z.date(), [np.full(N, np.nan), np.full(N, np.nan), np.full(N, np.nan), np.zeros(N)]); m //= 2; x[0][m], x[1][m], x[2][m], x[3][m] = h, l, c, v
    E = {}
    for d, x in D.items():
        ok = ~np.isnan(x[2])
        if ok.sum() < 170: continue
        i = np.where(ok, np.arange(N), 0); np.maximum.accumulate(i, out=i); i[:int(np.flatnonzero(ok)[0])] = int(np.flatnonzero(ok)[0]); c = x[2][i]; h = np.where(ok, x[0], c); l = np.where(ok, x[1], c); E[d] = dict(h=h, l=l, c=c, v=x[3], rh=h.max(), rl=l.min())
    DAYS = sorted(E); n0 = len(rows)
    if len(DAYS) < 14: print(sym, "days", len(DAYS)); continue
    for n in range(10, len(DAYS)):
        P = [E[q] for q in DAYS[n-10:n]]; x = E[DAYS[n]]; y = P[-1]; s = float(np.mean([q["rh"] - q["rl"] for q in P])) / 330
        if 2 * s < .015: continue
        lo, m = comp(P, 2 * s); _, _, lv = nodes(lo, m, 2 * s); C, H, L = x["c"], x["h"], x["l"]
        for k, o in enumerate(OFF):
            for a, z in ((3, 75), (75, 195)):
                for p in lv:
                    r = react2(C, H, L, p + o * s, a, z, 2.5 * s, 15 * s, 10 * s)
                    if r >= 0: rows.append((sym, DAYS[n], "10-day LVN bounce", k, a, r))
                for p in (y["rh"], y["rl"]):
                    r = reclaim2(C, H, L, p + o * s, a, z, 2.5 * s, .25 * s, 2 * s, 25 * s)
                    if not np.isnan(r): rows.append((sym, DAYS[n], "Prior day high/low reclaim (R)", k, a, r))
    used += len(rows) > n0
R = pd.DataFrame(rows, columns=["sym", "day", "q", "k", "sess", "r"]); br = np.random.default_rng(3); cut = dt.date(2026, 12, 17); out = {"stocks": used, "first": str(R.day.min()), "last": str(R.day.max())}
def edge(g):
    G = g.assign(ra=np.where(g.k == 0, g.r, 0), rb=(g.k == 0) * 1., ca=np.where(g.k > 0, g.r, 0), cb=(g.k > 0) * 1.).groupby("day")[["ra", "rb", "ca", "cb"]].sum().to_numpy(float); M = G.sum(0)
    S = G[br.integers(0, len(G), (2000, len(G)))].sum(1); e = S[:, 0] / np.maximum(S[:, 1], 1) - S[:, 2] / np.maximum(S[:, 3], 1); r, c = M[0] / max(M[1], 1), M[2] / max(M[3], 1)
    sh = g[g.k > 0].groupby("k").r.mean(); return dict(dates=len(G), n=int(M[1]), real=round(r, 4), random=round(c, 4), edge=round(r - c, 4), lo=round(float(np.percentile(e, 5)), 4), hi=round(float(np.percentile(e, 95)), 4), beats=f"{int((sh < r).sum())}/{len(sh)}")
for q, g in R.groupby("q"):
    out[q] = {"FRESH (before Dec 17)": edge(g[g.day < cut]), "Dec 17 on": edge(g[g.day >= cut]), "all": edge(g), "morning": edge(g[g.sess == 3]), "afternoon": edge(g[g.sess == 75]), "ETFs": edge(g[g.sym.isin(STK[:14])]) if not FAKE else {}}
    for a, e in out[q].items():
        if e: print("RESULT %-32s %-22s dates %3d n %5d real %+.3f moved %+.3f edge %+.3f [%+.3f,%+.3f] beats %s of the slid copies%s" % (q, a, e["dates"], e["n"], e["real"], e["random"], e["edge"], e["lo"], e["hi"], e["beats"], " PASS" if e["lo"] > 0 else ""))
print("RESULT stocks", used, out["first"], out["last"]); json.dump(out, open(f"rep{SEED}.json" if FAKE else "research/longtest/repeat_results.json", "w"), indent=1)
