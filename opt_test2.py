"""Round 2: time-aware zones (today's earlier turns, opening range), confluence with options levels, context filters."""
import sys, json
import numpy as np, pandas as pd
from opt_lib import D, SH, rng, gsel, Zs, zigzag

T = sys.argv[1] if len(sys.argv) > 1 else "t15"


def score2(d, Z, turns, mask=None):
    """Z rows: centre, half, t_act (minute index from 9:35 base). mask: bool per minute where counting is allowed."""
    px = d["px"][5:]; u = d["u"]; n = len(px)
    if len(Z) == 0: return np.zeros(1 + len(SH)), np.zeros(1 + len(SH))
    Z = np.array(Z, float); ta = Z[:, 2].astype(int)
    act = np.arange(n)[:, None] >= ta[None, :]
    if mask is not None: act &= mask[:, None]
    cs, es = [], []
    for off in np.concatenate([[0.0], SH * u]):
        c = Z[:, 0] + off
        inz = (np.abs(px[:, None] - c[None, :]) <= Z[:, 1][None, :]) & act
        ent = int((inz[1:] & ~inz[:-1]).sum() + inz[0].sum())
        cau = 0
        for i, p, _ in turns:
            j = i - 5
            if 0 <= j < n and inz[j].any(): cau += 1
        cs.append(cau); es.append(ent)
    return np.array(cs, float), np.array(es, float)


def evaluate(name, fn, mask_fn=None):
    rows = []
    for d in D:
        Z = fn(d)
        m = mask_fn(d) if mask_fn else None
        c, e = score2(d, Z, d[T], m)
        nt = len(d[T]) if m is None else sum(1 for i, p, _ in d[T] if 0 <= i - 5 < len(m) and m[i - 5])
        rows.append((nt, c[0], c[1:].mean(), e[0], e[1:].mean()))
    A = np.array(rows)
    st = lambda A: (A[:, 1].sum() / max(1, A[:, 0].sum()), A[:, 2].sum() / max(1, A[:, 0].sum()), A[:, 1].sum() / max(1, A[:, 3].sum()), A[:, 2].sum() / max(1, A[:, 4].sum()))
    cap, caps, pr, prs = st(A); bp = []
    for _ in range(400):
        a = st(A[rng.integers(0, len(A), len(A))]); bp.append(a[2] / a[3] if a[3] else np.nan)
    h = len(A) // 2; y1 = st(A[:h]); y2 = st(A[h:])
    out = dict(set=name, turns=T, capture=round(100 * cap, 1), capture_shifted=round(100 * caps, 1),
               precision=round(100 * pr, 2), precision_shifted=round(100 * prs, 2), prec_lift=round(pr / prs, 3) if prs else None,
               prec_ci=[round(np.nanpercentile(bp, 5), 3), round(np.nanpercentile(bp, 95), 3)],
               y1=round(y1[2] / y1[3], 3) if y1[3] else None, y2=round(y2[2] / y2[3], 3) if y2[3] else None,
               entries_per_day=round(A[:, 3].mean(), 1))
    print(json.dumps(out), flush=True); return out


def static(fn):
    return lambda d: [(c, h, 0) for c, h in fn(d)]


ALL = gsel(lambda g: True)
STK = gsel(lambda g: len(g) >= 2)


def earlier_turns(th=1.5, half=0.5):
    def fn(d):
        px = d["px"]; out = []
        for i, p, s in zigzag(px, th * d["u"]):
            # confirmed when price has moved th away after the extreme
            k = next((k for k in range(i + 1, len(px)) if abs(px[k] - p) >= th * d["u"]), None)
            if k is not None: out.append((p, half * d["u"], max(0, k - 5)))
        return out
    return fn


def opening_range(mins):
    return lambda d: [(d["px"][:mins].max(), 0.5 * d["u"], mins - 5), (d["px"][:mins].min(), 0.5 * d["u"], mins - 5)]


def confl(base, other, tol=0.5):
    """zones of base that sit within tol*u of an 'other' zone; activation = other's activation."""
    def fn(d):
        b = base(d); o = other(d); out = []
        for c, h, t in b:
            m = [ot for oc, oh, ot in o if abs(oc - c) <= tol * d["u"]]
            if m: out.append((c, h, min(max(t, x) for x in m)))
        return out
    return fn


def prev_turns(d):
    return [(p, 0.5 * d["u"], 0) for _, p, _ in d["prev"]["t15"]] if d["prev"] else []


res = []
res.append(evaluate("ALL (baseline)", static(ALL)))
res.append(evaluate("ALL inside 1 EM (round-1 noise cut)", static(lambda d: [z for z in ALL(d) if abs(z[0] - d["S"]) <= d["em"]])))
res.append(evaluate("Today's earlier 15-pt turns (retest)", earlier_turns(1.5)))
res.append(evaluate("Today's earlier 30-pt turns (retest)", earlier_turns(3.0)))
res.append(evaluate("Opening range 15 min hi/lo", opening_range(15)))
res.append(evaluate("Opening range 30 min hi/lo", opening_range(30)))
res.append(evaluate("Opening range 60 min hi/lo", opening_range(60)))
res.append(evaluate("ALL that line up with today's earlier turn", confl(static(ALL), earlier_turns(1.5))))
res.append(evaluate("Stacks that line up with today's earlier turn", confl(static(STK), earlier_turns(1.5))))
res.append(evaluate("ALL that line up with yesterday's turns", confl(static(ALL), prev_turns)))
res.append(evaluate("Stacks that line up with yesterday's turns", confl(static(STK), prev_turns)))
res.append(evaluate("ALL that line up with OR30 hi/lo", confl(static(ALL), opening_range(30))))
# context filters on ALL
stretch = lambda k: (lambda d: np.abs(d["px"][5:] - d["S"]) >= k * d["em"])
res.append(evaluate("ALL, only when price >= 0.5 EM from open", static(ALL), stretch(0.5)))
res.append(evaluate("ALL, only when price >= 1 EM from open", static(ALL), stretch(1.0)))
res.append(evaluate("ALL, only when price < 0.5 EM from open", static(ALL), lambda d: np.abs(d["px"][5:] - d["S"]) < 0.5 * d["em"]))
hours = lambda a, b: (lambda d: (np.arange(len(d["px"]) - 5) + 5 >= a) & (np.arange(len(d["px"]) - 5) + 5 < b))
res.append(evaluate("ALL, 9:35-10:30", static(ALL), hours(0, 60)))
res.append(evaluate("ALL, 10:30-12:00", static(ALL), hours(60, 150)))
res.append(evaluate("ALL, 12:00-14:00", static(ALL), hours(150, 270)))
res.append(evaluate("ALL, 14:00-16:00", static(ALL), hours(270, 390)))
# stretched from VWAP-proxy: distance from the running mean price
def runmean_stretch(k):
    def m(d):
        px = d["px"]; rm = np.cumsum(px) / np.arange(1, len(px) + 1)
        return (np.abs(px - rm) >= k * d["u"])[5:]
    return m
res.append(evaluate("ALL, price >= 20 pts from session average", static(ALL), runmean_stretch(2.0)))
res.append(evaluate("ALL, price >= 40 pts from session average", static(ALL), runmean_stretch(4.0)))
pd.DataFrame(res).to_csv(f"research/opt_test2_{T}.csv", index=False)
