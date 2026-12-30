from match import *
rat={}
for ds in HIS:
    g=json.load(open(D+f"gexdex/{ds}.json"));rat[ds]=(g["QQQ"]["ratio"],g["NDX"]["ratio"])
P=[(ds,p) for ds,h in HIS.items() for p in h["L"]+[(a+b)/2 for a,b in h["Z"]]]
print("GRID TEST: share of his lines sharing one common offset (R, p)  n=",len(P))
for nm,f,steps in(("QQQ",lambda ds,p:p/rat[ds][0],(1,.5,.25,2.5,5)),("NDX",lambda ds,p:p/rat[ds][1],(5,10,20,25,50,100)),("NQ",lambda ds,p:p,(5,10,12.5,20,25,50,100))):
    for s in steps:
        a=np.array([f(d,p)/s*2*np.pi for d,p in P]);C=np.exp(1j*a);R0=abs(C.mean());p0=np.exp(-len(P)*R0**2)
        # one free offset per day
        z=0;k=0
        for d in HIS:
            c=np.array([x for x,(dd,_) in zip(C,P) if dd==d]);z+=len(c)*abs(c.mean())**2;k+=1
        from math import exp,factorial
        pd=exp(-z)*sum(z**i/factorial(i) for i in range(k))
        print(f"  {nm} every {s}: common offset {np.angle(C.mean())/2/np.pi*s%s:.2f} strength {R0:.2f} p={p0:.3f} | offset free each day p={pd:.3f}")
print("fractions of a QQQ dollar:",np.histogram([p/rat[d][0]%1 for d,p in P],bins=10,range=(0,1))[0])
# both edges of a zone = one FVG? search all timeframes in the last 30 days of 1m/5m data
Z=[(d,a,b) for d,h in HIS.items() for a,b in h["Z"]]+[("2026-12-02",27502.25,27508.25),("2026-12-23",27688.75,27696.25)]
def candles(src,end,tf,days):
    e=dt.datetime.fromisoformat(end+"T09:30"); o={}
    for k in sorted(src):
        t=dt.datetime.strptime(k,"%Y-%m-%d %H:%M")
        if not(e-dt.timedelta(days=days)<=t<e):continue
        s=t-dt.timedelta(hours=18);key=(s.date(),(s.hour*60+s.minute)//tf);b=src[k];x=o.setdefault(key,[b[0],b[1],b[2],b[3],t]);x[1]=max(x[1],b[1]);x[2]=min(x[2],b[2]);x[3]=b[3]
    return list(o.values())
tol=1.25
tot={}
for d,a,b in Z:
    res=[]
    for tf in(1,2,3,5,15,30,60,90,240,1440):
        C=candles(B["1m"] if tf<5 else B["5m"],d,tf,40)
        for sh in [0]+[s*x for x in range(12,60,4) for s in(1,-1)]:
            n=0
            for i in range(1,len(C)-1):
                for lo,hi in((C[i-1][1],C[i+1][2]),(C[i+1][1],C[i-1][2])):
                    if hi>lo and abs(lo-a-sh)<=tol and abs(hi-b-sh)<=tol:
                        n=1
                        if sh==0:res.append((tf,str(C[i][4])[5:16],lo,hi))
            tot.setdefault(tf,{}).setdefault(sh==0,[]).append(n)
    print(d,a,b,res[-4:])
for tf in tot: print("FVG both edges",tf,"min: real",sum(tot[tf][True]),"of",len(Z),"| shifted avg %.2f"%(len(Z)*np.mean(tot[tf][False])))
