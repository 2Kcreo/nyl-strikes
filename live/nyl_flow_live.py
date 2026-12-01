"""NYL Flow (live): QQQ 0-1 DTE options flow for the MotiveWave "Options Flow (NQ)" study.

Every minute from 9:00 to 16:05 New York time (Mon-Fri) it pulls today's 1-minute option bars and quotes
from ThetaData and writes, to <home>/MotiveWave Extensions/:
  nyl_flow.csv          t_ms,qqq,cum_delta,cum_prem   (one row per minute, t_ms = minute END, epoch ms)
  nyl_flow_strikes.txt  heavy=600,601        strikes with heavy volume in the last 15 min (QQQ)
                        gamma_down=598       strikes where dealer gamma fell over the last 30 min
                        updated=10:31:05
Same maths as the research test (flow_build.py): VWAP above the bid/ask middle = buying, below = selling.
  cum_delta = customer net delta in QQQ shares (+ = bullish), cum_prem = net premium $ (calls +, puts -).

Needs the ThetaData key in the THETADATA_API_KEY environment variable (set it yourself:
  setx THETADATA_API_KEY "your key"   then open a new window). Nothing else is stored.
ThetaData allows one login at a time. The GitHub NYL jobs use the same login, so if the session is
taken this backs off for 4 minutes and tries again.
Run:  python nyl_flow_live.py          (or START_NYL_FLOW.bat)
      python nyl_flow_live.py --date 2026-11-20   (replays one past day once, for checking)
"""
import os, sys, time, math, datetime as dt, traceback
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
from scipy.special import ndtr

ET = ZoneInfo("America/New_York")
OUT = Path.home() / "MotiveWave Extensions"
LOG = OUT / "nyl_flow.log"
R = 0.04
_client = None


def log(msg):
    line = f"{dt.datetime.now(ET):%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")
    except Exception: pass


def client(reset=False):
    global _client
    if reset: _client = None
    if _client is None:
        key = os.environ.get("THETADATA_API_KEY", "").strip()
        if not key: raise SystemExit("THETADATA_API_KEY is not set. Run:  setx THETADATA_API_KEY \"your key\"  then open a new window.")
        import inspect
        from thetadata import ThetaClient
        kw = {"dataframe_type": "pandas"}
        if "api_key" in inspect.signature(ThetaClient).parameters: kw["api_key"] = key
        _client = ThetaClient(**kw)
    return _client


class SessionTaken(Exception): pass


def call(fn, **kw):
    for i in range(3):
        try:
            df = getattr(client(), fn)(**kw)
            if hasattr(df, "to_pandas"): df = df.to_pandas()
            return df if df is not None and len(df) else None
        except Exception as e:
            msg = str(e)
            if "No data" in msg or "NoDataFound" in type(e).__name__: return None
            if "UNAUTHENTICATED" in msg or "Invalid session" in msg or "session" in msg.lower():
                client(reset=True)
                if i == 2: raise SessionTaken(msg[:120])
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{fn} kept failing")


def solve_iv(px, S, K, T, call_):
    def bs(iv):
        sq = iv * np.sqrt(T); d1 = (np.log(S / K) + (R + iv * iv / 2) * T) / sq; d2 = d1 - sq
        c = S * ndtr(d1) - K * np.exp(-R * T) * ndtr(d2)
        return np.where(call_, c, c - S + K * np.exp(-R * T))
    lo, hi = np.full_like(px, 0.01), np.full_like(px, 3.0)
    for _ in range(40):
        m = (lo + hi) / 2; up = bs(m) < px
        lo, hi = np.where(up, m, lo), np.where(up, hi, m)
    iv = (lo + hi) / 2
    return np.where((iv > 0.05) & (iv < 2.0), iv, 0.2)


def build(day):
    q = call("option_history_quote", symbol="QQQ", expiration="*", date=day, interval="1m", max_dte=1, strike_range=40)
    if q is None: return None
    q = q.copy()
    q["exp"] = pd.to_datetime(q.expiration).dt.date
    exps = sorted(q.exp.unique())[:2]
    q = q[q.exp.isin(exps)]
    ts = pd.to_datetime(q.timestamp); q["m"] = (ts.dt.hour * 60 + ts.dt.minute) - (9 * 60 + 30)
    q = q[(q.bid > 0) & (q.ask > 0) & (q.m >= -30) & (q.m <= 390)]
    q["mid"] = (q.bid + q.ask) / 2; q["spr"] = q.ask - q.bid
    q["call"] = q.right.astype(str).str.upper().str.startswith("C")
    # QQQ price each minute from put-call parity (0 DTE, 3 strikes nearest the money)
    q0 = q[q.exp == exps[0]]
    c = q0[q0.call].pivot_table(index="m", columns="strike", values="mid")
    p = q0[~q0.call].pivot_table(index="m", columns="strike", values="mid")
    ks = sorted(set(c.columns) & set(p.columns))
    if not ks: return None
    diff = c[ks] - p[ks]
    spot = {}
    for m in diff.index:
        row = diff.loc[m].dropna()
        if len(row): spot[int(m)] = float(np.median([k + row[k] for k in row.abs().nsmallest(3).index]))
    bars = []
    for ex in exps:
        b = call("option_history_ohlc", symbol="QQQ", expiration=ex, date=day, interval="1m", strike_range=40)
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
    qb = qa.assign(m=qa.m - 1).rename(columns={"mid": "mid2", "spr": "spr2"})
    b = b.merge(qa, on=key, how="left").merge(qb, on=key, how="left")
    b["midx"] = b[["mid", "mid2"]].mean(axis=1); b["sprx"] = b[["spr", "spr2"]].mean(axis=1)
    b = b.dropna(subset=["midx", "vwap"]); b = b[b.vwap > 0]
    b = b[b.m.isin(list(spot))]
    if not len(b): return None
    b["sign"] = np.where(b.vwap > b.midx + 0.1 * b.sprx, 1, np.where(b.vwap < b.midx - 0.1 * b.sprx, -1, 0))
    S = b.m.map(spot).to_numpy(float)
    T = np.array([(dt.datetime.combine(e, dt.time(16)) - dt.datetime.combine(day, dt.time(9, 30)) - dt.timedelta(minutes=int(m))).total_seconds()
                  for e, m in zip(b.exp, b.m)]) / (365 * 86400)
    T = np.maximum(T, 1 / (365 * 24 * 12))
    K = b.strike.to_numpy(float); C = b.call.to_numpy()
    iv = solve_iv(b.midx.to_numpy(float), S, K, T, C)
    sq = iv * np.sqrt(T); d1 = (np.log(S / K) + (R + iv * iv / 2) * T) / sq
    delta = np.where(C, ndtr(d1), ndtr(d1) - 1)
    gamma = np.exp(-d1 * d1 / 2) / np.sqrt(2 * np.pi) / (S * sq)
    sv = b.sign.to_numpy() * b.volume.to_numpy()
    b["prem"] = sv * b.vwap.to_numpy() * 100 * np.where(C, 1, -1)
    b["dlt"] = sv * delta * 100
    b["dgam"] = -sv * gamma * 100 * S * S * 0.01
    last = int(b.m.max())
    mm = np.arange(last + 1)
    dl = np.cumsum(b.groupby("m").dlt.sum().reindex(mm, fill_value=0).to_numpy())
    pr = np.cumsum(b.groupby("m").prem.sum().reindex(mm, fill_value=0).to_numpy())
    strikes = np.sort(b.strike.unique())
    vol = b.pivot_table(index="m", columns="strike", values="volume", aggfunc="sum").reindex(index=mm, columns=strikes, fill_value=0).fillna(0).to_numpy()
    dg = np.cumsum(b.pivot_table(index="m", columns="strike", values="dgam", aggfunc="sum").reindex(index=mm, columns=strikes, fill_value=0).fillna(0).to_numpy(), axis=0)
    px = pd.Series([spot.get(int(m), np.nan) for m in mm]).ffill().bfill().to_numpy()
    # strikes with heavy volume in the last 15 min (vs the average strike within $3 of price), gamma falling over 30 min
    i = last + 1
    heavy, gdown = [], []
    if i >= 16:
        nb = np.abs(strikes - px[-1]) <= 3
        avg = vol[:i, nb].sum() / i * 15 / max(1, nb.sum())
        v15 = vol[i - 15:i].sum(axis=0)
        heavy = [float(k) for k, v in zip(strikes, v15) if v > 2 * avg and abs(k - px[-1]) <= 15]
    if i >= 31:
        gdown = [float(k) for k, a, z in zip(strikes, dg[i - 1], dg[i - 31]) if a < z and abs(k - px[-1]) <= 15]
    base = dt.datetime.combine(day, dt.time(9, 30), ET)
    rows = [(int((base + dt.timedelta(minutes=int(m) + 1)).timestamp() * 1000), round(px[m], 3), round(dl[m]), round(pr[m])) for m in mm]
    return rows, heavy, gdown


def write(rows, heavy, gdown):
    OUT.mkdir(exist_ok=True)
    tmp = OUT / "nyl_flow.csv.tmp"
    tmp.write_text("t_ms,qqq,cum_delta,cum_prem\n" + "\n".join(f"{a},{b},{c},{d}" for a, b, c, d in rows) + "\n", encoding="utf-8")
    os.replace(tmp, OUT / "nyl_flow.csv")
    fmt = lambda ks: ",".join(f"{k:g}" for k in ks)
    tmp2 = OUT / "nyl_flow_strikes.txt.tmp"
    tmp2.write_text(f"heavy={fmt(heavy)}\ngamma_down={fmt(gdown)}\nupdated={dt.datetime.now(ET):%H:%M:%S}\n", encoding="utf-8")
    os.replace(tmp2, OUT / "nyl_flow_strikes.txt")


def main():
    if "--date" in sys.argv:
        day = dt.date.fromisoformat(sys.argv[sys.argv.index("--date") + 1])
        r = build(day)
        if r is None: log(f"{day}: no data"); return
        write(*r); log(f"{day}: wrote {len(r[0])} minutes, heavy {r[1]}, gamma down {r[2]}")
        txt = (OUT / "nyl_flow.csv").read_text().splitlines()
        print("\n".join(txt[:4] + ["..."] + txt[-4:])); print((OUT / "nyl_flow_strikes.txt").read_text()); return
    log("NYL Flow started")
    pause_until = 0
    while True:
        now = dt.datetime.now(ET)
        hm = now.hour * 60 + now.minute
        if now.weekday() > 4 or hm < 9 * 60 + 31 or hm > 16 * 60 + 5 or time.time() < pause_until:
            time.sleep(20); continue
        t0 = time.time()
        try:
            r = build(now.date())
            if r is None: log("no data yet")
            else:
                write(*r)
                log(f"updated {len(r[0])} min · delta {r[0][-1][2]:+,} · heavy {r[1] or '-'}")
        except SessionTaken as e:
            log(f"ThetaData login is in use (GitHub NYL job?) · waiting 4 min · {e}")
            pause_until = time.time() + 240
        except SystemExit: raise
        except Exception as e:
            log(f"error: {type(e).__name__}: {str(e)[:200]}")
            log(traceback.format_exc().splitlines()[-1])
        # next run 5 s after the next minute starts
        nxt = (math.floor(time.time() / 60) + 1) * 60 + 5
        time.sleep(max(5, nxt - time.time()))


if __name__ == "__main__":
    main()
