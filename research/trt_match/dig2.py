from match import *
rat={}
for ds in HIS:
    g=json.load(open(D+f"gexdex/{ds}.json"));rat[ds]=(g["QQQ"]["ratio"],g["NDX"]["ratio"])
rng=np.random.default_rng(1)
P=[(ds,p) for ds,h in HIS.items() for p in h["L"]+[(a+b)/2 for a,b in h["Z"]]]
per=np.exp(np.arange(np.log(6),np.log(160),0.0004))
def scan(x):
    a=np.exp(2j*np.pi*np.outer(1/per,x)).mean(1);z=len(x)*np.abs(a)**2;i=z.argmax();return z[i],per[i]
base={"NQ":np.array([p for d,p in P]),"QQQ x41.3":np.array([p/rat[d][0]*41.3 for d,p in P]),"NDX":np.array([p/rat[d][1] for d,p in P])}
for k,x in base.items():
    z,pp=scan(x);nul=[scan(x+rng.uniform(-80,80,len(x)))[0] for _ in range(60)]
    print(k,"best spacing %.2f pts (QQQ $%.3f), score %.1f, random scores reach that %.0f%% of the time"%(pp,pp/41.3,z,100*np.mean(np.array(nul)>=z)))
# do lines repeat on other days, and in which price: NQ, QQQ, NDX?
dd=[d for d,_ in P]
for lab,f in(("NQ price",lambda d,p:p),("QQQ price",lambda d,p:p/rat[d][0]*41.3),("NDX price",lambda d,p:p/rat[d][1])):
    x=np.array([f(d,p) for d,p in P])
    def cnt(sh):
        y=x+np.array([sh[d] for d in dd]);n=0
        for i in range(len(y)):
            for j in range(i): n+= dd[i]!=dd[j] and abs(y[i]-y[j])<=1.5
        return n
    r=cnt({d:0 for d in HIS});nl=[cnt({d:rng.uniform(-60,60) for d in HIS}) for _ in range(500)]
    print("repeats in",lab,r,"| random",round(np.mean(nl),1),"p=%.3f"%np.mean(np.array(nl)>=r))
    if lab=="QQQ price" or lab=="NQ price":
        print("   ",[(dd[j][5:],dd[i][5:],round(P[j][1],1),round(P[i][1],1)) for i in range(len(x)) for j in range(i) if dd[i]!=dd[j] and abs(x[i]-x[j])<=1.5])
