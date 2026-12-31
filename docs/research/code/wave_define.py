"""A wave by what is unusual for each stock: return less SPY's, over its own normal move for that many days. Exploratory, 2026-12-30."""
import sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
S=sys.argv[1]; c=pd.read_pickle(S+"/wc.pkl"); dv=pd.read_pickle(S+"/wdv.pkl"); raw=pd.read_pickle(S+"/wraw.pkl"); ind=pd.read_pickle(S+"/wind.pkl")
spy=c.pop("SPY"); dv=dv[c.columns]; raw=raw[c.columns]; ind=ind.reindex(c.columns); ex=c.pct_change(fill_method=None).sub(spy.pct_change(fill_method=None),axis=0)
sd=ex.clip(-.25,.25).rolling(126,min_periods=100).std(); W=(5,10,21,63)
rel={n:(c/c.shift(n)-1).sub(spy/spy.shift(n)-1,axis=0) for n in W}; Z={n:rel[n]/(sd.shift(n)*n**.5) for n in W}           # normal move measured before the window
F=(c.shift(-22)/c.shift(-1)-1).where(~(ex.abs()>1.5).rolling(25).max().shift(-23).fillna(0).astype(bool)).clip(upper=3); FS=spy.shift(-22)/spy.shift(-1)-1
def cross(t):
    x=pd.DataFrame({"ind":ind,"sd":sd.iloc[t],"f":F.iloc[t],"dv":dv.iloc[t],**{f"z{n}":Z[n].iloc[t] for n in W},**{f"r{n}":rel[n].iloc[t] for n in W}})
    x=x[(raw.iloc[t]>5)&(x.dv>2e7)&x.z63.notna()]; k=x.groupby("ind").ind.transform("size"); return x[k>=5]
def groups(x,n):
    g=x.groupby("ind"); o=pd.DataFrame({"n":g.size(),"up":g[f"z{n}"].apply(lambda v:(v>=1).mean()),"dn":g[f"z{n}"].apply(lambda v:(v<=-1).mean()),"rel":g[f"r{n}"].median()})
    o["wave"]=np.where((o.up>=1/3)&(o.up*o.n>=3)&(o.up>=2*o.dn),1,np.where((o.dn>=1/3)&(o.dn*o.n>=3)&(o.dn>=2*o.up),-1,0)); return o
rows=[];cnt=[]
for off in (0,7,14):
    for t in range(270+off,len(c)-22,21):
        x=cross(t)
        if len(x)<200: continue
        g={n:groups(x,n).wave for n in W}; cnt.append([(g[21]==1).sum(),(g[21]==-1).sum()])
        for s,nm in ((1,"up"),(-1,"down")):
            m={"starting (10d, not yet 63d)":(g[10]==s)&(g[63]!=s),"running (21d and 63d)":(g[21]==s)&(g[63]==s),"tiring (63d, not 21d)":(g[63]==s)&(g[21]!=s)}
            for k,v in m.items():
                y=x[x.ind.isin(v.index[v])&x.f.notna()]
                if len(y)>=3: rows.append((off,c.index[t],nm+" "+k,len(y),y.f.mean()-x.f.mean(),y.f.mean()-FS.iloc[t]))
r=pd.DataFrame(rows,columns="off date set n a s".split()); print("groups in a wave on a usual day, up/down:",np.median(cnt,axis=0))
print(r.groupby("set").apply(lambda q:pd.Series({"dates":len(q)/3,"n":q.n.mean(),"vs avg%":q.a.mean()*100,"t":np.mean([v.a.mean()/(v.a.std()/len(v)**.5) for _,v in q.groupby("off")]),"vs SPY%":q.s.mean()*100,"to2020":q.a[q.date<"2020-07"].mean()*100,"since":q.a[q.date>="2020-07"].mean()*100})).round(2).to_string())
x=cross(len(c)-1); one=x.sd*21**.5; print("normal month vs SPY, middle stock:",one.median().round(3)); print((x.assign(o=one).groupby("ind").o.median().loc[lambda v:v.index.isin(["Utilities - Regulated Electric","Banks - Regional","Software - Infrastructure","Semiconductors","Biotechnology","Residential Construction","Computer Hardware"])]).round(3).to_dict())
print({t:round(one.get(t,np.nan),3) for t in("DUK","JPM","AAPL","PANW","NVDA","IONQ")}); print("unusual now up/down",(x.z21>=1).sum(),(x.z21<=-1).sum(),len(x),"| of ups, gained 5-20% vs SPY:",((x.z21>=1)&(x.r21<.2)).sum())
G={n:groups(x,n) for n in W}
for s in (1,-1):
    for n in (10,21,63): q=G[n]; q=q[q.wave==s].sort_values("rel",ascending=s<0); print("UP" if s>0 else "DOWN",n,[(i,int(a.n),round(a.up if s>0 else a.dn,2),round(a.rel*100,1)) for i,a in q.head(9).iterrows()])
