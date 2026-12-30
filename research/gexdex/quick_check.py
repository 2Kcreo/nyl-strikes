# Written before looking at any result. 5-min NQ=F, days with a levels file. Zone = level +/-2.5.
# Touch: bar range enters the zone, previous close outside it. Reject: T pts back before T pts through (bars after the touch bar; a bar doing both = dropped).
# Re-arm after price has been 50 pts away. Baseline = same levels moved +/-15..60 pts. CI = resampling days.
import json,glob,random,datetime as dt
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York"); R="/home/claude/nyl-strikes/"
bars=[b for b in json.load(open(R+"research/livecheck/NQF_5m.json")) if b[0]%300==0 and b[2] and b[3]]
byday={}
for b in bars:
    t=dt.datetime.fromtimestamp(b[0],ET); byday.setdefault(str(t.date()),[]).append((t.hour*60+t.minute,b[2],b[3],b[4]))
def touches(bs,p,T,h=2.5):
    out=[];armed=True;i=1
    while i<len(bs):
        _,hi,lo,c=bs[i];pc=bs[i-1][3]
        if not armed:
            if lo>p+50 or hi<p-50: armed=True
        elif lo<=p+h and hi>=p-h and abs(pc-p)>h:
            up=pc<p; res=None
            for j in range(i+1,len(bs)):
                H,L=bs[j][1],bs[j][2]
                back=(L<=p-h-T) if up else (H>=p+h+T); thru=(H>=p+h+T) if up else (L<=p-h-T)
                if back and thru: break
                if back or thru: res=int(back);break
            if res is not None: out.append(res)
            armed=False
        i+=1
    return out
def sets(d,lo,hi):
    o={"GEX top5":[], "DEX top5":[], "GEX+DEX same strike":[]}
    for p in("QQQ","NDX"):
        for l in d[p]["levels"]:
            g=l.get("gex_rank",99)<=5;x=l.get("dex_rank",99)<=5
            if g:o["GEX top5"].append(l["nq"])
            if x:o["DEX top5"].append(l["nq"])
            if g and x:o["GEX+DEX same strike"].append(l["nq"])
    o["Round 100s (all)"]=[100*k for k in range(int(lo//100)-1,int(hi//100)+3)]
    o["Round 500s + 1000s"]=[500*k for k in range(int(lo//500)-1,int(hi//500)+3)]
    return o
random.seed(7); SH=[s*x for x in range(15,61,5) for s in(1,-1)]
for name,a,b in(("6:30-16:00",390,960),("9:30-16:00",570,960)):
  for T in(25,50):
    print(f"\n{name}, {T} pts back before {T} pts through"); res={}
    for f in sorted(glob.glob(R+"docs/data/gexdex/20*.json")):
        d=json.load(open(f)); bs=[x for x in byday.get(d["day"],[]) if a-5<=x[0]<b]
        if len(bs)<30: continue
        L=min(x[2] for x in bs);H=max(x[1] for x in bs)
        for k,ps in sets(d,L,H).items():
            real=[r for p in ps for r in touches(bs,p,T)]; mv=[r for s in SH for p in ps for r in touches(bs,p+s,T)]
            res.setdefault(k,[]).append((sum(real),len(real),sum(mv),len(mv)))
    for k,v in res.items():
        def st(v):
            A,B,C,D=map(sum,zip(*v)); return 100*A/max(1,B),100*C/max(1,D),B
        r,m,n=st(v); bt=sorted((lambda z:z[0]-z[1])(st(random.choices(v,k=len(v)))) for _ in range(4000))
        print(f"  {k:22s} days {len(v)} touches {n:4d}  rejects {r:5.1f}%  moved lines {m:5.1f}%  diff {r-m:+5.1f}  (90% range {bt[200]:+.1f} to {bt[3800]:+.1f})")
