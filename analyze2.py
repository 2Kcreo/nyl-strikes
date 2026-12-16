import pandas as pd, numpy as np, json
v = pd.read_csv("/home/claude/tape/visits.csv.gz"); rng = np.random.default_rng(2)
days = np.array(sorted(v.day.unique())); half = days[len(days) // 2]; nd = len(days)
real = v[v.shifted == 0]
v["tn"] = np.where(v.touch_n >= 3, "3rd+", v.touch_n.astype(str))
q1, q2 = real.speed5.quantile([1/3, 2/3]); v["speed"] = np.where(v.speed5 <= q1, "slow", np.where(v.speed5 <= q2, "medium", "fast"))
p1, p2 = real.push_d5.quantile([1/3, 2/3]); v["push"] = np.where(v.push_d5 <= p1, "weak push", np.where(v.push_d5 <= p2, "medium push", "strong push"))
v["tod"] = pd.cut(v.minute, [0, 60, 150, 270, 390], labels=["9:35-10:30", "10:30-12:00", "12:00-14:00", "14:00-15:45"]).astype(str)
v["ext"] = pd.cut(v.ext_em, [-2, 0.5, 1.0, 99], labels=["<0.5 EM from open", "0.5-1 EM", ">1 EM"]).astype(str)
v["on"] = np.where(v.near_on == 1, "near overnight hi/lo", "not near"); v["vw"] = np.where(v.near_vwap == 1, "near VWAP", "not near VWAP")
v["kind"] = np.where(v["stack"] == 1, "stack", "single")
def stats(sub):
    a, b = sub[sub.shifted == 0], sub[sub.shifted == 1]
    if len(a) < 50: return None
    ga = a.groupby("day").hold.agg(["sum", "count"]); gb = b.groupby("day").hold.agg(["sum", "count"]); dd = []
    for _ in range(300):
        pk = rng.choice(days, len(days)); A = ga.reindex(pk).fillna(0).sum(); Bq = gb.reindex(pk).fillna(0).sum()
        if A["count"] and Bq["count"]: dd.append(A["sum"] / A["count"] - Bq["sum"] / Bq["count"])
    h = lambda x: round(100 * x.hold.mean(), 1)
    return dict(per_day=round(len(a) / nd, 1), hold=h(a), hold_random=h(b), diff=round(h(a) - h(b), 1),
                ci=[round(100 * x, 1) for x in np.percentile(dd, [5, 95])],
                halves=[round(h(a[a.day < half]) - h(b[b.day < half]), 1), round(h(a[a.day >= half]) - h(b[b.day >= half]), 1)])
res = {"ALL": stats(v)}
for col in ["tn", "speed", "push", "regime", "tod", "ext", "on", "vw", "kind"]:
    for val in sorted(v[col].unique()):
        r = stats(v[v[col] == val])
        if r: res[f"{col} = {val}"] = r
for k, r in res.items(): print(f"{k:<34}", r)
json.dump(res, open("/home/claude/nyl-strikes/research/tape_visit_results.json", "w"), indent=1)
print("speed cuts", round(q1, 1), round(q2, 1), "push cuts", round(p1), round(p2))
