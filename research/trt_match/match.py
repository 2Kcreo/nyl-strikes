from cal import *
from his import HIS
import bisect,random,re
D=R+"docs/data/"
ALL=sorted(B["5m"]); T=[dt.datetime.strptime(k,"%Y-%m-%d %H:%M") for k in ALL]
def win(a,b): i=bisect.bisect_left(T,a);j=bisect.bisect_left(T,b);return [(T[x],B["5m"][ALL[x]]) for x in range(i,j)]
days=sorted({t.date() for t in T if t.weekday()<5 and dt.time(9,30)<=t.time()<dt.time(16,0)})
def rth(d): return win(dt.datetime.combine(d,dt.time(9,30)),dt.datetime.combine(d,dt.time(16,0)))
def hl(w): return [max(x[1][1] for x in w),min(x[1][2] for x in w)]
def prof(w,bin=4):
    # time-at-price profile
    h={}
    for t,b in w:
        for p in range(int(b[2]//bin),int(b[1]//bin)+1): h[p]=h.get(p,0)+1/(int(b[1]//bin)-int(b[2]//bin)+1)
    poc=max(h,key=h.get);tot=sum(h.values());lo=hi=poc;s=h[poc]
    while s<.7*tot:
        a=h.get(hi+1,0);c=h.get(lo-1,0)
        if a>=c: hi+=1;s+=a
        else: lo-=1;s+=c
        if hi-lo>4000:break
    return poc*bin+bin/2,hi*bin+bin,lo*bin,h
def fams(ds):
    d=dt.date.fromisoformat(ds); now=dt.datetime.combine(d,dt.time(9,30)); F={}
    prev=[x for x in days if x<d]; p=rth(prev[-1])
    g=json.load(open(D+f"gexdex/{ds}.json")); q=g["QQQ"]["ratio"];n=g["NDX"]["ratio"]
    F["New GEX + DEX (all 8)"]=[l["nq"] for s in("QQQ","NDX") for l in g[s]["levels"]]
    st=json.load(open(D+f"stacked/{ds}.json"))
    nyl=[(float(m[1]),int(m[2] or 0)) for m in re.finditer(r"^([\d.]+)(?: L(\d+))?$",st["nyl"],re.M)]
    iv=[(float(m[1]),int(m[2])) for m in re.finditer(r"^([\d.]+) IVW \w+ \d+ L(\d+)$",st["iv"],re.M)]
    c=lambda k:k*(q if k<5000 else n)
    F["NYL strikes QQQ"]=[c(k) for k,l in nyl if k<5000]; F["NYL strikes NDX"]=[c(k) for k,l in nyl if k>5000]
    F["IV walls QQQ"]=[c(k) for k,l in iv if k<5000]; F["IV walls NDX"]=[c(k) for k,l in iv if k>5000]
    F["Options only preset (NDX + QQQ layer 5)"]=[c(k) for k,l in nyl if k>5000 or l==5]
    F["Every QQQ $1 strike"]=[k*q for k in range(560,760)]
    F["Every NDX 25 strike"]=[k*n for k in range(24000,30000,25)]
    F["Round 100s"]=[100*k for k in range(240,300)]; F["Round 50s"]=[50*k for k in range(480,600)]
    a=[];
    for x in prev[-5:]:
        w=rth(x);P=prof(w);a+=[*hl(w),w[0][1][0],w[-1][1][3]]
    F["AMT: last 5 days RTH high/low/open/close"]=a
    a=[]
    for x in prev[-5:]: P=prof(rth(x));a+=list(P[:3])
    F["AMT: last 5 days POC / value area"]=a
    on=win(dt.datetime.combine(d-dt.timedelta(days=1),dt.time(18,0)),now)
    if len(on)<20: on=win(now-dt.timedelta(hours=15),now)
    P=prof(on);F["Overnight high/low/POC/value"]=[*hl(on),*P[:3]]
    # 3 and 7 day volume (time) nodes
    for nd in(3,7):
        w=win(dt.datetime.combine(prev[-nd],dt.time(0,0)),now);h=prof(w,8)[3];ks=sorted(h);v=[h.get(k,0) for k in range(ks[0],ks[-1]+1)]
        sm=np.convolve(v,[.25,.5,.25],"same")
        F[f"{nd}-day profile peaks (HVN)"]=[(ks[0]+i)*8+4 for i in range(3,len(sm)-3) if sm[i]==max(sm[i-3:i+4])]
        F[f"{nd}-day profile valleys (LVN)"]=[(ks[0]+i)*8+4 for i in range(3,len(sm)-3) if sm[i]==min(sm[i-3:i+4])]
    # candle based (MSNR: closes where direction flips; opens gaps), swing points, FVG edges, by timeframe
    w=win(now-dt.timedelta(days=14),now)
    for tf in(15,30,60,240):
        o={}
        for t,b in w:
            m=(t.hour*60+t.minute) if tf<240 else ((t.hour*60+t.minute)-18*60)%1440
            k=(t.date() if tf<240 else (t-dt.timedelta(hours=18)).date(),m//tf);x=o.setdefault(k,[b[0],b[1],b[2],b[3]]);x[1]=max(x[1],b[1]);x[2]=min(x[2],b[2]);x[3]=b[3]
        C=[o[k] for k in o]; nm=f"{tf//60}h" if tf>=60 else f"{tf}m"
        F[f"MSNR closes {nm}"]=[C[i][3] for i in range(len(C)-1) if (C[i][3]>C[i][0])!=(C[i+1][3]>C[i+1][0])]
        F[f"Swing highs/lows {nm}"]=[C[i][1] for i in range(2,len(C)-2) if C[i][1]==max(x[1] for x in C[i-2:i+3])]+[C[i][2] for i in range(2,len(C)-2) if C[i][2]==min(x[2] for x in C[i-2:i+3])]
        fv=[]
        for i in range(1,len(C)-1):
            if C[i+1][2]>C[i-1][1]: fv.append((C[i-1][1],C[i+1][2]))
            if C[i+1][1]<C[i-1][2]: fv.append((C[i+1][1],C[i-1][2]))
        F[f"FVG edges {nm}"]=[y for x in fv for y in x]
    q1={dt.datetime.fromtimestamp(b[0],ET).replace(tzinfo=None):b[1:5] for b in json.load(open(R+"research/livecheck/QQQ_5m.json"))}
    a=[]
    for x in prev[-10:]:
        w=[v for t,v in sorted(q1.items()) if t.date()==x and dt.time(9,30)<=t.time()<dt.time(16,0)]
        if w:a+=[w[0][0]*q,w[-1][3]*q,max(v[1] for v in w)*q,min(v[2] for v in w)*q]
    F["QQQ last 10 days open/close/high/low"]=a
    return F
if __name__=="__main__":
    TOL=3.0;acc={}
    for ds,h in HIS.items():
        pts=h["L"]+[(a+b)/2 for a,b in h["Z"]]; lo,hi=min(pts)-60,max(pts)+60
        for k,v in fams(ds).items():
            v=sorted(v)
            def hit(sh): return sum(any(abs(p-(x+sh))<=TOL for x in v) for p in pts)
            real=hit(0);rnd=[hit(s*x) for x in np.arange(8,60,1.0) for s in(1,-1)]
            a=acc.setdefault(k,[0,0,0.,np.zeros(len(rnd)),0]);a[0]+=real;a[1]+=len(pts);a[2]+=np.mean(rnd);a[3]=a[3]+np.array(rnd);a[4]+=sum(lo<=x<=hi for x in v)
    n=len(HIS)
    print(f"his levels {list(acc.values())[0][1]}, within {TOL} pts")
    rows=[(100*a[0]/a[1],100*a[2]/a[1],float((a[3]>=a[0]).mean()),a[4]/n,k) for k,a in acc.items()]
    for r in sorted(rows,key=lambda r:r[1]-r[0]): print(f"{r[4]:44s} match {r[0]:5.1f}%  shifted {r[1]:5.1f}%  edge {r[0]-r[1]:+5.1f}  beaten by {100*r[2]:3.0f}% of shifts  levels/day {r[3]:.0f}")
