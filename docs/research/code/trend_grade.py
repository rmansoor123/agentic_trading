"""Trend grade, the user's four rules (2026-12-30). Direction is required: close above a 200-day average that is higher than 21 sessions ago.
Then one point each: highs climbing and lows climbing over three 21-session blocks, ahead of SPY over both 126 and 252 sessions, a 52-week high in
the last 21 sessions. Strong 3-4, medium 2, weak 0-1. Downtrends mirror it. Exploratory."""
import sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
S=sys.argv[1]; c=pd.read_pickle(S+"/wc.pkl"); dv=pd.read_pickle(S+"/wdv.pkl"); raw=pd.read_pickle(S+"/wraw.pkl"); ind=pd.read_pickle(S+"/wind.pkl")
spy=c.pop("SPY"); dv=dv[c.columns]; raw=raw[c.columns]; ind=ind.reindex(c.columns); c=c.ffill(limit=3); d1=c.pct_change(fill_method=None)
a=c.rolling(200).mean(); H,L=c.rolling(21).max(),c.rolling(21).min(); y,yl=c.rolling(252,min_periods=250).max(),c.rolling(252,min_periods=250).min()
rel=lambda n:(c/c.shift(n)).sub(spy/spy.shift(n),axis=0)
UP=(c>a)&(a>a.shift(21)); DN=(c<a)&(a<a.shift(21)); I=lambda x:x.astype("int8")
pu=I((H>H.shift(21))&(H.shift(21)>H.shift(42)))+I((L>L.shift(21))&(L.shift(21)>L.shift(42)))+I((rel(126)>0)&(rel(252)>0))+I(H>=y)
pd_=I((H<H.shift(21))&(H.shift(21)<H.shift(42)))+I((L<L.shift(21))&(L.shift(21)<L.shift(42)))+I((rel(126)<0)&(rel(252)<0))+I(L<=yl)
def grade(t):
    u,d=UP.iloc[t],DN.iloc[t]; g=pd.Series("no trend",c.columns)
    for ok,p,n in ((u,pu.iloc[t],"up"),(d,pd_.iloc[t],"down")): g[ok&(p>=3)]="strong "+n; g[ok&(p==2)]="medium "+n; g[ok&(p<=1)]="weak "+n
    return g[(raw.iloc[t]>5)&(dv.iloc[t]>2e7)&y.iloc[t].notna()]
bad=(d1.abs()>1.5); F={h:(c.shift(-h-1)/c.shift(-1)-1).where(~bad.rolling(h+4).max().shift(-h-2).fillna(0).astype(bool)).clip(upper=3) for h in(21,63)}; FS={h:spy.shift(-h-1)/spy.shift(-1)-1 for h in(21,63)}; s200=spy>spy.rolling(200).mean()
rows=[];st=[]
for off in(0,7,14):
    for t in range(280+off,len(c)-64,21):
        g=grade(t); later=grade(t+63).reindex(g.index); m={h:F[h].iloc[t].reindex(g.index).mean() for h in F}
        for k,ix in g.groupby(g).groups.items():
            if len(ix)<5: continue
            f={h:F[h].iloc[t][ix] for h in F}; w=f[63].dropna()
            rows.append((off,c.index[t],k,len(ix),*(f[h].mean()-m[h] for h in F),*(f[h].mean()-FS[h].iloc[t] for h in F),f[63].mean(),(w>0).mean(),w[w>0].mean(),w[w<=0].mean(),bool(s200.iloc[t]),later[ix].astype(str).str.endswith(k.split()[-1]).mean()))
r=pd.DataFrame(rows,columns="off date g n a21 a63 s21 s63 raw63 win aw al bull stay".split()); T=lambda q,k,s:np.mean([v[k].iloc[::s].mean()/(v[k].iloc[::s].std()/len(v.iloc[::s])**.5) for _,v in q.groupby("off")])
print(r.groupby("g").apply(lambda q:pd.Series({"n":q.n.mean(),"21d vs avg":q.a21.mean()*100,"63d vs avg":q.a63.mean()*100,"t63":T(q,"a63",3),"63 vs SPY":q.s63.mean()*100,"63d":q.raw63.mean()*100,"won":q.win.mean()*100,"avg win":q.aw.mean()*100,"avg loss":q.al.mean()*100,"to2020":q.a63[q.date<"2020-07"].mean()*100,"since":q.a63[q.date>="2020-07"].mean()*100,"bull":q.a63[q.bull].mean()*100,"bear":q.a63[~q.bull].mean()*100,"same way 63d on":q.stay.mean()*100})).round(1).to_string())
g=grade(len(c)-1); print(c.index[-1],len(g),g.value_counts().to_dict(),"SPY vs 200d",round(spy.iloc[-1]/spy.rolling(200).mean().iloc[-1]-1,4))
mc=pd.read_parquet("data/metrics.parquet").set_index("ticker").market_cap; q=pd.DataFrame({"g":g,"ind":ind[g.index],"cap":mc.reindex(g.index)/1e9,"r6":(c.iloc[-1]/c.iloc[-127]-1)[g.index],"r1":(c.iloc[-1]/c.iloc[-22]-1)[g.index],"dip":(c.iloc[-1]/c.rolling(20).max().iloc[-1]-1)[g.index],"over50":(c.iloc[-1]/c.rolling(50).mean().iloc[-1]-1)[g.index],"score":np.where(UP.iloc[-1][g.index],pu.iloc[-1][g.index],pd_.iloc[-1][g.index])})
k=q.groupby("ind").agg(n=("g","size"),su=("g",lambda v:(v=="strong up").mean()),up=("g",lambda v:v.str.endswith(" up").mean()),sd=("g",lambda v:(v=="strong down").mean()),dn=("g",lambda v:v.str.endswith(" down").mean())); k=k[k.n>=8]
print(k.nlargest(9,"su").round(2).to_string()); print(k.nlargest(9,"sd").round(2).to_string())
b=q[q.cap>=5]
for n in("strong up","medium up","weak up","strong down","medium down","weak down"): print("##",n,len(b[b.g==n])); z=b[b.g==n]; z=z.sort_values(["score","r6"],ascending=[False,"down" in n]).head(14 if "strong" in n else 7); print(z.drop(columns="g").round(2).to_string())
z=b[(b.g=="strong up")&(b.dip<=-.05)&(b.dip>=-.15)&(b.over50>0)]; print("strong up, dipped 5-15%, over 50d:",len(z)); print(z.sort_values("r6",ascending=False).head(14).round(2).to_string())
print(q.reindex(["NVDA","AAPL","MSFT","PANW","CRWD","PLTR","ARQQ","WOLF","TBBB","UL","CCC"]).round(2).to_string())
