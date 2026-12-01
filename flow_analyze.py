"""Summarise research/flow/touches_*.csv.gz: does each flow trigger make touches hold more?"""
import glob, json
import numpy as np, pandas as pd

E = pd.concat([pd.read_csv(f) for f in sorted(glob.glob("research/flow/touches_*.csv.gz"))], ignore_index=True)
E = E.dropna(subset=["hold"]); E["hold"] = E.hold.astype(str).str.lower().eq("true").astype(float)
E["year"] = np.where(E.day < "2025-11-18", "year 1", "year 2")
FEATS = ["prem_div", "delta_div", "delta_turn", "delta_with", "prem_with", "gamma_hold", "gamma_pos", "wall_shift", "strike_big", "strike_with"]
for f in FEATS: E[f] = E[f].astype(str).str.lower().map({"true": 1.0, "false": 0.0})
E["delta_div+gamma_hold"] = ((E.delta_div == 1) & (E.gamma_hold == 1)).astype(float).where(E.gamma_hold.notna())
E["delta_with+gamma_pos"] = ((E.delta_with == 1) & (E.gamma_pos == 1)).astype(float).where(E.gamma_pos.notna())
FEATS += ["delta_div+gamma_hold", "delta_with+gamma_pos"]
days = np.array(sorted(E.day.unique())); rng = np.random.default_rng(5)
by = {d: g for d, g in E.groupby("day")}


def ci(fn, B=500):
    out = []
    for _ in range(B):
        s = pd.concat([by[d] for d in rng.choice(days, len(days))])
        v = fn(s)
        if v is not None and not np.isnan(v): out.append(v)
    return [round(float(np.percentile(out, 5)), 1), round(float(np.percentile(out, 95)), 1)] if out else None


res = {"days": int(len(days)), "touches": {g: int((E.g == g).sum()) for g in E.g.unique()},
       "baseline hold %": {g: round(E[E.g == g].hold.mean() * 100, 1) for g in E.g.unique()}}
groups = {"Stacks": E.g == "Stack 2+", "Stacks + singles": E.g != "Random", "Random": E.g == "Random"}
T = {}
for f in FEATS:
    row = {}
    for gname, mask in groups.items():
        s = E[mask & E[f].notna()]
        on, off = s[s[f] == 1], s[s[f] == 0]
        row[gname] = {"on %": round(on.hold.mean() * 100, 1) if len(on) else None, "n on": int(len(on)),
                      "off %": round(off.hold.mean() * 100, 1) if len(off) else None, "n off": int(len(off))}
    lv = groups["Stacks + singles"]
    # main question: levels WITH the trigger vs random touches (any) ; and is the lift the same at random levels?
    row["levels+trigger minus random (CI)"] = ci(lambda s: 100 * (s[(s.g != "Random") & (s[f] == 1)].hold.mean() - s[s.g == "Random"].hold.mean()))
    row["trigger lift at levels (on-off, CI)"] = ci(lambda s: 100 * (s[(s.g != "Random") & (s[f] == 1)].hold.mean() - s[(s.g != "Random") & (s[f] == 0)].hold.mean()))
    row["trigger lift at random (on-off)"] = round(100 * (E[(E.g == "Random") & (E[f] == 1)].hold.mean() - E[(E.g == "Random") & (E[f] == 0)].hold.mean()), 1)
    row["by year (levels, on %)"] = {y: round(E[(E.g != "Random") & (E[f] == 1) & (E.year == y)].hold.mean() * 100, 1) for y in ("year 1", "year 2")}
    T[f] = row
res["triggers"] = T
json.dump(res, open("research/flow/flow_results.json", "w"), indent=1)
print(json.dumps(res, indent=1))
