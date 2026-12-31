import sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
S=sys.argv[1]; c=pd.read_pickle(S+"/wc.pkl"); dv=pd.read_pickle(S+"/wdv.pkl"); raw=pd.read_pickle(S+"/wraw.pkl"); ind=pd.read_pickle(S+"/wind.pkl")
spy=c.pop("SPY"); dv=dv[c.columns]; raw=raw[c.columns]; ind=ind.reindex(c.columns); d1=c.pct_change(fill_method=None)
ret=lambda n:c/c.shift(n)-1
R={n:ret(n) for n in (5,10,21,126)}; F=c.shift(-22)/c.shift(-1)-1; FS=spy.shift(-22)/spy.shift(-1)-1       # in at the next close, 21 sessions
up=(d1>0).rolling(21).mean(); top=d1.rolling(21).max(); hi=c.rolling(252,min_periods=200).max()
bad=(d1.abs()>1.5); F=F.where(~bad.rolling(25).max().shift(-23).fillna(0).astype(bool)).clip(upper=3)
def cross(i):
    x=pd.DataFrame({"ind":ind,"r5":R[5].iloc[i],"r10":R[10].iloc[i],"r21":R[21].iloc[i],"r126":R[126].iloc[i],"up":up.iloc[i],"max":top.iloc[i],"high":c.iloc[i]/hi.iloc[i]-1,"f":F.iloc[i],"dv":dv.iloc[i]})
    x=x[(raw.iloc[i]>5)&(x.dv>2e7)&x.r21.notna()]; n=x.groupby("ind").ind.transform("size"); return x[n>=5]
def waves(x,col,s,n=5):
    g=x.groupby("ind")[col]; m=pd.DataFrame({"med":g.median(),"broad":g.apply(lambda v:(v>s).mean())}); return m[m.broad>=.7].med.nlargest(n)
rows=[];wav=[];keep={k:[] for k in("stay","new")}; conc=[]
for off in (0,7,14):
    prev=None
    for i in range(260+off,len(c)-22,21):
        x=cross(i); x=x.dropna(subset=["f"])
        if len(x)<200: continue
        date=c.index[i]; big=x.f>=.2
        if big.sum()>=10:
            t=x[big].ind.value_counts().head(5); conc.append((off,date,big.mean(),big.sum(),t.sum()/big.sum(),x.ind.isin(t.index).mean()))
        for w,col in (("5d","r5"),("10d","r10"),("21d","r21")):
            s=spy.iloc[i]/spy.iloc[i-int(w[:-1])]-1; W=waves(x,col,s)
            m=x.ind.isin(W.index)
            sets={w+" wave":m}
            if w=="21d":
                if prev is not None: sets.update({"wave new this month":x.ind.isin([k for k in W.index if k not in prev]),"wave 2nd month+":x.ind.isin([k for k in W.index if k in prev])}); keep["stay"].append(np.mean([k in W.index for k in prev]) if len(prev) else np.nan)
                prev=set(W.index)
                q=x[m]; 
                if len(q)>=9:
                    rk=q.r21.rank(pct=True); sets.update({"wave leaders (top third)":x.index.isin(q.index[rk>2/3]),"wave laggards (bottom third)":x.index.isin(q.index[rk<=1/3]),
                     "wave, steady risers":x.index.isin(q.index[(q.r21>0)&(q["max"]<q["max"].median())&(q.up>=.55)]),"wave, near 52w high":x.index.isin(q.index[q.high>-.05]),"wave, strong 6 months too":x.index.isin(q.index[q.r126>x.r126.quantile(.7)])})
                g=x.groupby("ind").r21.median(); sets["coldest 5 industries"]=x.ind.isin(g.nsmallest(5).index)
            for k,mm in sets.items():
                y=x[mm]
                if len(y)>=3: rows.append((off,date,k,len(y),y.f.mean()-x.f.mean(),y.f.mean()-FS.iloc[i],(y.f>=.2).mean(),(y.f<=-.15).mean(),big.mean()))
r=pd.DataFrame(rows,columns="off date set n vs_avg vs_spy p20 pdown base".split())
def summ(g):
    t=[a.vs_avg.mean()/(a.vs_avg.std()/len(a)**.5) for _,a in g.groupby("off")]; h=g.date<"2020-07"
    return pd.Series({"months":len(g)//3,"stocks":g.n.mean(),"vs_avg%":g.vs_avg.mean()*100,"t":np.mean(t),"vs_spy%":g.vs_spy.mean()*100,"P(+20%)":g.p20.mean()*100,"base":g.base.mean()*100,"P(-15%)":g.pdown.mean()*100,"1st half":g.vs_avg[h].mean()*100,"2nd half":g.vs_avg[~h].mean()*100})
print(r.groupby("set").apply(summ).round(2).to_string()); q=pd.DataFrame(conc,columns="off date share n top5 uni".split()); print("stocks +20% next month: share",q.share.mean().round(3),"median count",q.n.median(),"| top-5 industries hold",q.top5.mean().round(2),"of them, but only",q.uni.mean().round(2),"of all stocks; top5>=50% in",(q.top5>=.5).mean().round(2)); print("wave still a wave next month",np.nanmean(keep["stay"]).round(2))
x=cross(len(c)-1); s=lambda n:spy.iloc[-1]/spy.iloc[-1-n]-1
for w,col,n in (("21d","r21",21),("10d","r10",10),("5d","r5",5)): print("NOW",w,"SPY",round(s(n)*100,1),{k:round(v*100,1) for k,v in waves(x,col,s(n)).items()})
print("coldest",(x.groupby("ind").r21.median().nsmallest(5)*100).round(1).to_dict()); b=x[x.r21>=.2]; print("up 20%+ in a month now",len(b),"of",len(x)); print(b.ind.value_counts().head(8).to_dict())
W=waves(x,"r21",s(21)); print(x[x.ind.isin(W.index)].sort_values("dv",ascending=False).groupby("ind").head(6).sort_values(["ind","r21"],ascending=[True,False])[["ind","r5","r21","r126","high","up"]].round(2).to_string())
