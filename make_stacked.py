"""One file per trading day for MotiveWave replay: docs/data/stacked/<day>.json = {"day", "nyl", "iv"}.
nyl = Box 1 text (QQQ "k Ldens" + NDX strikes + "EM 1.23%"), iv = Box 2 text (QQQ + NDX IV walls). Only 9:30-locked days.
Served at https://2kcreo.github.io/nyl-strikes/data/stacked/<day>.json"""
import json, os, glob
from pathlib import Path
D = Path("docs/data"); OUT = D / "stacked"; OUT.mkdir(exist_ok=True)
fmt = lambda k: str(int(float(k))) if float(k).is_integer() else str(round(float(k), 2))
n = 0
for f in sorted(glob.glob(str(D / "20*.json"))):
    day = os.path.basename(f)[:10]
    d = json.load(open(f))
    if "locked" not in (d.get("spot_src") or ""): continue
    ivf = next((p for p in (D / "ivwalls" / f"{day}.json", Path("research/ivwalls") / f"{day}.json") if p.exists()), None)
    if ivf is None: continue
    iv = json.load(open(ivf))
    nyl = [f"{fmt(s['k'])} L{s['dens']}" for s in sorted(d["strikes"], key=lambda s: -s["k"])] + \
          [fmt(s["k"]) for s in (d.get("ndx") or {}).get("strikes", [])]
    emp = round(100 * d["em"] / d["spot"], 2) if d.get("em") and d.get("spot") else None
    if emp: nyl.append(f"EM {emp}%")          # expected move (% of price) for the indicators' EM filter
    ivl = [f"{fmt(l['k'])} IVW {l['side']} {l['score']} L{l.get('layer', 20)}" for l in iv.get("levels", []) + iv.get("ndx_levels", [])]
    out = json.dumps({"day": day, "qqq_open": d.get("spot"), "em_pct": emp, "nyl": "\n".join(nyl), "iv": "\n".join(ivl)})
    p = OUT / f"{day}.json"
    if not p.exists() or p.read_text() != out: p.write_text(out); n += 1
print("stacked day files written:", n, "total:", len(list(OUT.glob("20*.json"))))
