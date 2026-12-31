"""Entries, filters and exits on the trend + growth groups. Rules are chosen on entries before 2021 and shown on entries since. Next close in, closes only. Exploratory, 2026-12-30."""
import sys,itertools,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
exec(open("docs/research/code/trend_windows.py").read().split("def sets(t)")[0]); vol=pd.read_pickle(sys.argv[1]+"/wvol.pkl")[cols]
m1,m2,m3,m6,m12=(G[k] for k in W); T,NC=C.shape; iv=pd.factorize(ind.to_numpy())[0]; N=np.zeros((T,NC),bool); Nd=N.copy()
for t in range(260,T,5):                                              # industry gate, refreshed weekly: share of members in a strong 6-month trend, top fifth
    o=ok[t]&(iv>=0); n=np.bincount(iv[o],minlength=iv.max()+1); u=np.bincount(iv[o],(m6[t][o]==3),minlength=iv.max()+1)/np.maximum(n,1); d=np.bincount(iv[o],(m6[t][o]==-3),minlength=iv.max()+1)/np.maximum(n,1); b=n>=5
    N[t:t+5]=(b&(u>=np.quantile(u[b],.8))&(u>0))[iv]; Nd[t:t+5]=(b&(d>=np.quantile(d[b],.8))&(d>0))[iv]
rv=(vol/vol.rolling(50).mean()).to_numpy(); hi50=(c>=c.rolling(50).max()).to_numpy(); lo50=(c<=c.rolling(50).min()).to_numpy(); ma50=c.rolling(50).mean().to_numpy(); h3=c.shift(1).rolling(3).max().to_numpy(); l3=c.shift(1).rolling(3).min().to_numpy(); pdip=(c.shift(1)/c.shift(1).rolling(20).max()-1).to_numpy(); pb=(c.shift(1)/c.shift(1).rolling(20).min()-1).to_numpy()
LG={"growing, 6M strong":(E==1)&(m6==3)&(m3>=2),"growing, just starting":(E==1)&(m1==3)&(m2>=2)&(m12<=0),"6M strong, any company":(m6==3)&(m3>=2)}
SG={"shrinking, 6M down":(E==-1)&(m6==-3),"6M down, any company":(m6==-3)&(m3<=-2)}
LE={"when it qualifies":np.ones((T,NC),bool),"dip 5-15% then turns up":(pdip<=-.05)&(pdip>=-.15)&(C>h3),"50-day high on 1.5x volume":hi50&(rv>=1.5)}
SE={"when it qualifies":np.ones((T,NC),bool),"bounce 5-15% then turns down":(pb>=.05)&(pb<=.15)&(C<l3),"50-day low on 1.5x volume":lo50&(rv>=1.5)}
X=("21 days","63 days","63 days, 8% stop","15% trailing stop","close past 50-day average"); LIM={"21 days":21,"63 days":63,"63 days, 8% stop":63,"15% trailing stop":126,"close past 50-day average":126}
def exits(i,j,s):
    e=i+1; p=C[e:e+127,j]/C[e,j]; out=[]
    if len(p)<127 or bad[e:e+127,j].any() or not np.isfinite(p).all(): return None
    pk=np.maximum.accumulate(p) if s>0 else np.minimum.accumulate(p); f=lambda m,l:(int(np.argmax(m[1:l+1]))+1 if m[1:l+1].any() else l)
    st=(p<=.92) if s>0 else (p>=1.08); tr=(p/pk<=.85) if s>0 else (p/pk>=1.15); ma=ma50[e:e+127,j]/C[e,j]; mm=(p<ma) if s>0 else (p>ma)
    return e,(21,63,min(f(st,63),63),f(tr,126),f(mm,126)),p
rows=[]; dt=np.array(c.index); bull=s200
for s,GR,EN,IG in ((1,LG,LE,N),(-1,SG,SE,Nd)):
    for (gk,g),(ek,en) in itertools.product(GR.items(),EN.items()):
        m=g&en&ok; m[1:]&=~(g&en)[:-1]; m[:300]=0; m[T-130:]=0; ev=[(j,i) for i,j in np.argwhere(m)]; ev.sort(); R=[(j,i,exits(i,j,s)) for j,i in ev]; R=[z for z in R if z[2]]
        for fk,ff in (("no filter",lambda i,j:True),("strong/weak industry",lambda i,j:IG[i,j]),("market",lambda i,j:bull[i]==(s>0)),("market + industry",lambda i,j:IG[i,j] and bull[i]==(s>0))):
            Q=[z for z in R if ff(z[1],z[0])]
            for xi,xk in enumerate(X):
                last=(-1,-1); tr=[]
                for j,i,(e,xs,p) in Q:
                    if last[0]==j and i<last[1]: continue
                    h=xs[xi]; r_=s*(p[h]-1); tr.append((dt[i],r_,r_-s*(sp[e+h]/sp[e]-1),h)); last=(j,e+h)
                if len(tr)<60: continue
                z=pd.DataFrame(tr,columns="d r x h".split()); A=z[z.d<"2021"]; B=z[z.d>="2021"]
                def st(v):
                    if len(v)<30: return (len(v),)+(np.nan,)*7
                    mo=v.groupby(v.d.str[:7]).x.mean(); w=v.r>0; return len(v),v.r.mean()*100,v.x.mean()*100,mo.mean()/(mo.std()/len(mo)**.5),w.mean()*100,v.r[w].mean()*100,v.r[~w].mean()*100,v.h.mean()
                rows.append(("BUY" if s>0 else "SHORT",gk,ek,fk,xk,*st(A),*st(B),v_ if (v_:=(z.groupby(z.d.str[:4]).r.mean()>0).mean()*100) else 0))
k="n r x t win aw al days".split(); D=pd.DataFrame(rows,columns=["side","group","entry","filter","exit",*["a_"+i for i in k],*["b_"+i for i in k],"yrs+"]); D.to_csv(sys.argv[1]+"/ee.csv",index=False); pd.set_option("display.width",330)
sh=["group","entry","filter","exit","a_n","a_r","a_x","a_t","b_n","b_r","b_x","b_t","b_win","b_aw","b_al","b_days","yrs+"]
for side in("BUY","SHORT"):
    q=D[(D.side==side)&(D.a_n>=100)&(D.b_n>=60)]; print("==",side,len(q),"rule sets; best 10 by 2014-20 t vs SPY, then their 2021+ (b_)"); print(q.nlargest(10,"a_t")[sh].round(1).to_string(index=False)); print("all sets: b_x>0 share",(q.b_x>0).mean().round(2),"corr a_x,b_x",q.a_x.rank().corr(q.b_x.rank()).round(2))
    for f in("group","entry","filter","exit"): print(q.groupby(f)[["a_r","a_x","b_r","b_x","b_win"]].mean().round(2).to_string())
