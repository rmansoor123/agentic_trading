"""Trend in five windows, 1 to 12 months, with company growth (2026-12-30, exploratory). For a window of n sessions a stock is trending up when it closes above its
n-day average and that average is higher than n/4 sessions ago, plus a point each: highs climbing and lows climbing over the window's three thirds, ahead of SPY by half its
own normal move, a window high in the last fifth. Strong 3-4, medium 2, weak 0-1; down mirrors it.
Growing: latest quarter's profit and sales above a year ago, profit up in 3 of the last 4, 12-month operating cash above the year before. Shrinking mirrors it. Each from its filing date."""
import sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
S=sys.argv[1]; c=pd.read_pickle(S+"/wc.pkl"); dv=pd.read_pickle(S+"/wdv.pkl"); raw=pd.read_pickle(S+"/wraw.pkl"); ind=pd.read_pickle(S+"/wind.pkl")
keep=dv.max()>2e7; spy=c.pop("SPY"); cols=[t for t in c.columns if keep.get(t,False)]; c=c[cols].ffill(limit=3); dv=dv[cols]; raw=raw[cols]; ind=ind.reindex(cols); d1=c.pct_change(fill_method=None)
W={"1M":21,"2M":42,"3M":63,"6M":126,"12M":252}; sd=d1.sub(spy.pct_change(fill_method=None),axis=0).clip(-.25,.25).rolling(126,min_periods=100).std(); G={}
for k,n in W.items():
    a=c.rolling(n).mean(); p=n//3; h,l=c.rolling(p).max(),c.rolling(p).min(); x=(c/c.shift(n)).sub(spy/spy.shift(n),axis=0); z=x/(sd*n**.5); q=max(n//4,3); f=max(n//5,4)
    u=(c>a)&(a>a.shift(q)); d=(c<a)&(a<a.shift(q)); I=lambda v:v.astype("int8")
    pu=I((h>h.shift(p))&(h.shift(p)>h.shift(2*p)))+I((l>l.shift(p))&(l.shift(p)>l.shift(2*p)))+I(z>=.5)+I(c.rolling(f).max()>=c.rolling(n).max())
    pd_=I((h<h.shift(p))&(h.shift(p)<h.shift(2*p)))+I((l<l.shift(p))&(l.shift(p)<l.shift(2*p)))+I(z<=-.5)+I(c.rolling(f).min()<=c.rolling(n).min())
    G[k]=(np.where(u,np.where(pu>=3,3,np.where(pu==2,2,1)),0)-np.where(d,np.where(pd_>=3,3,np.where(pd_==2,2,1)),0)).astype("int8")
q=pd.read_parquet("data/fundamentals/quarters.parquet"); q=q[q.ticker.isin(cols)&q.filed.notna()].copy(); q["filed"]=q.filed.astype(str).str[:10]; q=q.sort_values(["ticker","quarter"]).drop_duplicates(["ticker","quarter"],keep="last"); g=q.groupby("ticker")
dn=q.net_income-g.net_income.shift(4); dr=q.revenue-g.revenue.shift(4); t4=g.operating_cash.transform(lambda v:v.rolling(4).sum()); dc=t4-t4.groupby(q.ticker).shift(4)
cnt=lambda b:b.astype(float).groupby(q.ticker).transform(lambda v:v.rolling(4).sum()); q["s"]=np.where((dn>0)&(dr>0)&(dc>0)&(cnt(dn>0)>=3)&(q.net_income>0),1,np.where((dn<0)&(dr<0)&(dc<0)&(cnt(dn<0)>=3),-1,0)); q["rev"]=dr/g.revenue.shift(4)
q["d"]=np.searchsorted(np.array(c.index),q.filed,side="right"); q=q[q.d<len(c)]                                      # usable from the session after filing
g2=q.sort_values(["d","quarter"]).drop_duplicates(["d","ticker"],keep="last"); E=g2.pivot(index="d",columns="ticker",values="s").reindex(range(len(c))).ffill(limit=100).reindex(columns=cols).fillna(0).to_numpy()
C=c.to_numpy(); sp=spy.to_numpy(); bad=(d1.abs()>1.5).to_numpy(); ok=((raw>5)&(dv>2e7)&c.shift(252).notna()).to_numpy(); s200=(spy>spy.rolling(200).mean()).to_numpy(); dip=(c/c.rolling(20).max()-1).to_numpy(); bounce=(c/c.rolling(20).min()-1).to_numpy()
def sets(t):
    m1,m2,m3,m6,m12=(G[k][t] for k in W); e=E[t]
    return {"UP strong 1M":m1==3,"UP strong 2M":m2==3,"UP strong 3M":m3==3,"UP strong 6M":m6==3,"UP strong 12M":m12==3,"UP all windows 2+":(m1>=2)&(m2>=2)&(m3>=2)&(m6>=2)&(m12>=2),"UP emerging: 1-2M strong, 12M not up":(m1==3)&(m2>=2)&(m12<=0),
     "UP 6M strong, 1M resting":(m6==3)&(m1<=0),"UP growing company, any trend":e==1,"UP growing + strong 3M":(e==1)&(m3==3),"UP growing + strong 6M":(e==1)&(m6==3),"UP growing + 6M strong, 1M resting":(e==1)&(m6==3)&(m1<=0),"UP growing + all windows 2+":(e==1)&(m1>=2)&(m2>=2)&(m3>=2)&(m6>=2)&(m12>=2),"UP growing + emerging":(e==1)&(m1==3)&(m2>=2)&(m12<=0),
     "DOWN strong 1M":m1==-3,"DOWN strong 3M":m3==-3,"DOWN strong 6M":m6==-3,"DOWN shrinking company, any trend":e==-1,"DOWN shrinking + strong 3M":(e==-1)&(m3==-3),"DOWN shrinking + strong 6M":(e==-1)&(m6==-3),"DOWN shrinking + 6M strong, 1M bouncing":(e==-1)&(m6==-3)&(m1>=0)}
rows=[]
for off in(0,7,14):
    for t in range(300+off,len(c)-64,21):
        f={h:np.where(bad[t+1:t+h+2].any(0),np.nan,np.minimum(C[t+h+1]/C[t+1]-1,3)) for h in(21,63)}; o=ok[t]; av={h:np.nanmean(f[h][o]) for h in f}; b={h:sp[t+h+1]/sp[t+1]-1 for h in f}
        for k,m in sets(t).items():
            m=m&o
            if m.sum()>=5: y=f[63][m]; y=y[np.isfinite(y)]; rows.append((off,c.index[t],k,m.sum(),np.nanmean(f[21][m])-av[21],np.nanmean(f[63][m])-av[63],np.nanmean(f[63][m])-b[63],y.mean(),(y>0).mean(),y[y>0].mean(),y[y<=0].mean(),s200[t]))
r=pd.DataFrame(rows,columns="off date g n a21 a63 s63 raw win aw al bull".split()); T=lambda q:np.mean([v.a63.iloc[::3].mean()/(v.a63.iloc[::3].std()/len(v.iloc[::3])**.5) for _,v in q.groupby("off")])
print(r.groupby("g",sort=False).apply(lambda q:pd.Series({"n":q.n.mean(),"21d/avg":q.a21.mean()*100,"63d/avg":q.a63.mean()*100,"t":T(q),"63d/SPY":q.s63.mean()*100,"63d":q.raw.mean()*100,"won":q.win.mean()*100,"avgW":q.aw.mean()*100,"avgL":q.al.mean()*100,"to2020":q.a63[q.date<"2020-07"].mean()*100,"since":q.a63[q.date>="2020-07"].mean()*100,"SPY<200d":q.a63[~q.bull.astype(bool)].mean()*100})).round(1).to_string())
t=len(c)-1; mc=pd.read_parquet("data/metrics.parquet").set_index("ticker").market_cap.reindex(cols)/1e9; X=pd.DataFrame({"ind":ind,"cap":mc,**{k:G[k][t] for k in W},**{"r"+k:c.iloc[-1]/c.iloc[-1-n]-1 for k,n in W.items()},"dip":dip[t],"grow":E[t]},index=cols)[ok[t]]
print("NOW",c.index[-1],len(X)); print(pd.DataFrame({k:X[k].value_counts() for k in W}).fillna(0).astype(int).sort_index(ascending=False).to_string()); N=X.groupby("ind").ind.transform("size"); Y=X[N>=8]
for k in W:
    m=Y.groupby("ind").agg(n=(k,"size"),up=(k,lambda v:(v==3).mean()),dn=(k,lambda v:(v==-3).mean()),r=("r"+k,"median")); fmt=lambda z,s:[(i,f"{a[s]:.0%}",f"{a.r:+.0%}") for i,a in z.iterrows()]; print(k,"UP",fmt(m.nlargest(6,"up"),"up")); print("   DOWN",fmt(m.nlargest(6,"dn"),"dn"))
B=X[X.cap>=3]; sh=lambda z:z[["ind","cap",*W,"r1M","r3M","r6M","r12M","dip"]].round(2).to_string(); al=(B[list(W)]>=2).all(axis=1); da=(B[list(W)]<=-2).all(axis=1)
print("growing",(X.grow==1).sum(),"shrinking",(X.grow==-1).sum())
for nm,z in (("GROWING + all windows",B[al&(B.grow==1)].sort_values("r6M",ascending=False).head(16)),("GROWING + strong 6M, 1M resting",B[(B["6M"]==3)&(B["1M"]<=0)&(B.grow==1)].sort_values("r6M",ascending=False).head(14)),("GROWING + emerging",B[(B["1M"]==3)&(B["2M"]>=2)&(B["12M"]<=0)&(B.grow==1)].sort_values("r1M",ascending=False).head(12)),("emerging any",B[(B["1M"]==3)&(B["2M"]>=2)&(B["12M"]<=0)].sort_values("r1M",ascending=False).head(10)),("SHRINKING + all windows down",B[da&(B.grow==-1)].sort_values("r6M").head(12)),("SHRINKING + strong 6M down",B[(B["6M"]==-3)&(B.grow==-1)].sort_values("r6M").head(12))): print("##",nm,len(z)); print(sh(z))
