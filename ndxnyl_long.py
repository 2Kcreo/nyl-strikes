"""NYL NDX strikes for the long-history test (research only) - the exact NDX/NDXP layer strikes.py builds live.

For each day in research/ivlong: prior-day EOD (NDX root up to 35 DTE, NDXP up to 9 DTE) + that morning's OI
-> engine.compute(top_n=8, window 3%) -> every family's strikes. NDX spot = put-call parity of the prior close.
QQQ equivalent = k / (NDX spot / QQQ prior close), same as the site. Saves research/ndxnyl/<day>.json.
Usage: python ndxnyl_long.py 2024-11-18 2026-11-17
"""
import sys, json, datetime as dt
from pathlib import Path
import engine, ivlong, ivwalls

ROOT = Path(__file__).resolve().parent
QQQ = ROOT / "research" / "ivlong"
OUT = ROOT / "research" / "ndxnyl"; OUT.mkdir(parents=True, exist_ok=True)
CFG = json.load(open(ROOT / "config.json"))


def one(day):
    f = OUT / f"{day}.json"
    if f.exists(): return "exists"
    j = json.loads((QQQ / f"{day}.json").read_text())
    P = dt.date.fromisoformat(j["P"])
    rows, st = {}, {}
    for sym in ("NDX", "NDXP"):
        mdte = 35 if sym == "NDX" else 9
        e2, P2 = None, P
        for _ in range(4):
            e2 = ivlong.call("option_history_eod", symbol=sym, expiration="*", start_date=P2, end_date=P2, max_dte=mdte)
            if e2 is not None: break
            P2 = ivwalls.prev_wd(P2)
        o2 = ivlong.call("option_history_open_interest", symbol=sym, expiration="*", date=day, max_dte=mdte)
        if o2 is None: o2 = ivlong.call("option_history_open_interest", symbol=sym, expiration="*", date=P2, max_dte=mdte)
        if e2 is None or o2 is None: st[sym] = "missing"; continue
        s2 = ivlong.parity(e2); st[sym] = round(s2, 2)
        r = engine.compute(day, P2, o2, e2, o2, s2, s2, dict(CFG, top_n=8, window_pct=.03, dte_max=mdte))
        for fam, xs in r["fam"].items():
            if fam == "gamma_flip": continue
            for x in xs:
                k = round(float(x["k"])); e = rows.setdefault(k, {"fams": set(), "src": set()})
                e["fams"].add(fam); e["src"].add(sym)
    spot = next((v for v in st.values() if isinstance(v, float)), None)
    if not rows or not spot: return f"no NDX data {st}"
    ratio = spot / j["prevC"]
    out = [{"k": k, "qqq": round(k / ratio, 3), "fams": sorted(v["fams"]), "src": sorted(v["src"])} for k, v in sorted(rows.items())]
    f.write_text(json.dumps({"day": str(day), "ndx_spot": spot, "ratio": round(ratio, 4), "status": st, "strikes": out}))
    return f"ok spot={spot} strikes={len(out)}"


def main():
    a, b = dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2])
    d = a
    while d <= b:
        if d.weekday() < 5 and (QQQ / f"{d}.json").exists():
            try: print(d, one(d), flush=True)
            except Exception as e: print(d, "FAILED", type(e).__name__, str(e)[:200], flush=True)
        d += dt.timedelta(days=1)


if __name__ == "__main__":
    main()
