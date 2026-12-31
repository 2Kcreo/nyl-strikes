from rz import *
def hl(x): return max(b[1] for _,b in x),min(b[2] for _,b in x)
FIB=[0,.236,.382,.5,.618,.786]; f32=lambda r:[k+q for k in range(-4,5) for q in FIB]
def recipes(d):
    i=days.index(d); p=days[i-1]; r=w(at(p,9,30),at(p,16),True); H,L=hl(r); C=r[-1][1][3]; O=w(at(d,9,28),at(d,9,30)); 
    if not O: return None
    O=O[-1][1][3]; on=w(at(d-dt.timedelta(days=1),18),at(d,9,30),True); on=on if len(on)>50 else w(at(d,0),at(d,9,30),True); oH,oL=hl(on)
    rng=[hl(w(at(x,9,30),at(x,16),True)) for x in days[max(0,i-14):i]]; A=np.mean([a-b for a,b in rng])
    pre=hl(w(at(d,8),at(d,9,30),True)); R=range(-40,41)
    F={}
    F["Equal steps from the open (ATR/20)"]=[O+k*A/20 for k in R]
    F["Percent steps from yesterday's close (0.08%)"]=[C*(1+k*.0008) for k in R]
    F["Percent steps from the open (0.08%)"]=[O*(1+k*.0008) for k in R]
    F["Fibs of yesterday's range, extended"]=[L+q*(H-L) for q in f32(0)]
    F["Fibs of the overnight range, extended"]=[oL+q*(oH-oL) for q in f32(0)]
    F["Fibs of 8:00-9:30, extended"]=[pre[1]+q*(pre[0]-pre[1]) for q in f32(0)]
    F["Overnight range in 1/8s"]=[oL+k/8*(oH-oL) for k in range(-32,41)]
    F["Std-dev steps of overnight range (0.5s)"]=[x for k in np.arange(0,6.5,.5) for x in(oH+k*(oH-oL),oL-k*(oH-oL))]
    F["Yesterday's range in 1/16s"]=[L+k/16*(H-L) for k in range(-48,65)]
    F["Square of 9 from yesterday's close"]=[(C**.5+k*.0625)**2 for k in R]
    F["Pivot points (classic, all halves)"]=(lambda P:sorted({y for a in(P,2*P-L,2*P-H,P+H-L,P-H+L,H+2*(P-L),L-2*(H-P)) for y in(a,)}|{(a+b)/2 for a,b in zip(*(lambda q:(q,q[1:]))(sorted((P,2*P-L,2*P-H,P+H-L,P-H+L,H+2*(P-L),L-2*(H-P))))) }))((H+L+C)/3)
    F["Round 25s"]=[25*k for k in range(int(O/25)-40,int(O/25)+41)]
    # old turning points: earlier swing highs/lows of the last 5 days, merged within 6 pts
    tp=sorted(x[0] for x in turns(w(at(days[max(0,i-5)],9,30),at(d,9,30)),40)); m=[]
    for x in tp:
        if m and x-m[-1][-1]<=6: m[-1].append(x)
        else: m.append([x])
    F["Old turning points, last 5 days"]=[np.mean(x) for x in m]; F["Old turning points hit 3+ times"]=[np.mean(x) for x in m if len(x)>=3]
    # "using math and more": prices where 4+ different recipes agree within 3 pts
    pts=[(x,k) for k,v in F.items() if "Equal" not in k and "Round" not in k and "hit 3+" not in k for x in v if abs(x-O)<1.2*A]
    c=sorted({x for x,_ in pts}); sc=sorted(((len({k for y,k in pts if abs(y-x)<=3}),x) for x in c),reverse=True); pick=[]
    for s,x in sc:
        if s>=4 and all(abs(x-y)>12 for y in pick): pick.append(x)
    F["STACK: 4+ recipes agree"]=pick
    return F
if __name__=="__main__":
    SL=[s*x for x in np.arange(6,61,2.) for s in(1,-1)]; acc={}; DD=[d for d in days if d>=dt.date(2026,11,17)]
    for d in DD:
        F=recipes(d)
        if not F: continue
        for wn,z in(("all",at(d,16)),):
            bs=w(at(d,9,30),z)
            if len(bs)<60: continue
            tr=turns(bs); lo,hi=min(b[2] for _,b in bs),max(b[1] for _,b in bs)
            for k,v in F.items():
                v=np.array(sorted(v)); 
                if not len(v): v=np.array([0.])
                h=lambda sh:sum(np.abs(v+sh-p).min()<=3 for p,_,_ in tr)
                day=lambda sh:sum(np.abs(v+sh-e).min()<=3 for e in(lo,hi))
                acc.setdefault(k,[]).append((h(0),len(tr),np.mean([h(s) for s in SL]),day(0),np.mean([day(s) for s in SL]),((v>lo)&(v<hi)).sum()/(hi-lo)*100))
    rnd=random.Random(3); print("days",len(next(iter(acc.values()))),"turns",sum(x[1] for x in next(iter(acc.values()))))
    out=[]
    for k,v in acc.items():
        f=lambda v:100*(sum(x[0] for x in v)-sum(x[2] for x in v))/sum(x[1] for x in v)
        bt=sorted(f(rnd.choices(v,k=len(v))) for _ in range(3000)); n=sum(x[1] for x in v)
        out.append((f(v),k,100*sum(x[0] for x in v)/n,100*sum(x[2] for x in v)/n,bt[150],bt[2850],100*sum(x[3] for x in v)/(2*len(v)),100*sum(x[4] for x in v)/(2*len(v)),np.mean([x[5] for x in v]),f(v[:len(v)//2]),f(v[len(v)//2:])))
    for o in sorted(out,reverse=True): print("%-46s turns ticked %.1f%% slid %.1f%% edge %+.1f (%+.1f..%+.1f) | day hi/lo %.0f%% slid %.0f%% | zones/100pt %.1f | halves %+.1f %+.1f"%(o[1],o[2],o[3],o[0],o[4],o[5],o[6],o[7],o[8],o[9],o[10]))
