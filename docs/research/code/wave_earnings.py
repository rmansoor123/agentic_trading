import sys,numpy as np,pandas as pd,warnings; warnings.filterwarnings("ignore")
S=sys.argv[1]; c=pd.read_pickle(S+"/wc.pkl"); dv=pd.read_pickle(S+"/wdv.pkl"); raw=pd.read_pickle(S+"/wraw.pkl"); ind=pd.read_pickle(S+"/wind.pkl")
spy=c.pop("SPY"); dv=dv[c.columns]; raw=raw[c.columns]; ind=ind.reindex(c.columns); d1=c.pct_change(fill_method=None); days=np.array(c.index)
H={21:22,63:64}; F={h:(c.shift(-k)/c.shift(-1)-1).where(~(d1.abs()>1.5).rolling(h+4).max().shift(-h-2).fillna(0).astype(bool)).clip(upper=3) for h,k in H.items()}; FS={h:spy.shift(-k)/spy.shift(-1)-1 for h,k in H.items()}
r21=c/c.shift(21)-1; r126=c/c.shift(126)-1; hi=c/c.rolling(252,min_periods=200).max()-1; vol=d1.rolling(63).std()
e=pd.read_parquet("data/earnings.parquet"); e=e[e.ticker.isin(c.columns)&e.actual.notna()&e.estimate.notna()]; e["report_date"]=e.report_date.astype(str); e=e[e.report_date>=days[0]]
# reaction: close before the report to the close of the session after it; known only then
i0=np.searchsorted(days,e.report_date); e=e.assign(i=i0)[(i0>1)&(i0<len(days)-1)]
col=c.columns.get_indexer(e.ticker); A=c.to_numpy(); s=spy.to_numpy(); i=e.i.to_numpy(); re=A[i+1,col]/A[i-1,col]-s[i+1]/s[i-1]; beat=(e.actual>e.estimate).to_numpy()
G=np.zeros(A.shape,bool); B=np.zeros(A.shape,bool); ok=np.isfinite(re); G[(i+1)[ok&beat&(re>=.05)],col[ok&beat&(re>=.05)]]=1; B[(i+1)[ok&~beat&(re<=-.05)],col[ok&~beat&(re<=-.05)]]=1
G=pd.DataFrame(G,c.index,c.columns); B=pd.DataFrame(B,c.index,c.columns); g15=G.rolling(15).max().fillna(0).astype(bool); b15=B.rolling(15).max().fillna(0).astype(bool)
rng=np.random.default_rng(1); rows=[]; real=[]; rand=[]
def cross(t):
    x=pd.DataFrame({"ind":ind,"r21":r21.iloc[t],"r126":r126.iloc[t],"hi":hi.iloc[t],"vol":vol.iloc[t],"g":g15.iloc[t],"b":b15.iloc[t],"f21":F[21].iloc[t],"f63":F[63].iloc[t],"dv":dv.iloc[t]}); x=x[(raw.iloc[t]>5)&(x.dv>2e7)&x.r21.notna()]
    n=x.groupby("ind").ind.transform("size"); x=x[n>=5]; gi=x.groupby("ind"); x["ng"]=gi.g.transform("sum"); x["nb"]=gi.b.transform("sum"); x["n"]=gi.g.transform("size"); return x
def sets(x):
    gw=(x.ng>=2)&(x.ng/x.n>=.15)&(x.ng>x.nb*2); bw=(x.nb>=2)&(x.nb/x.n>=.15)&(x.nb>x.ng*2); lead=(x.r126>x.r126.quantile(.8))
    return {"BUY strong-earnings industry, all":gw,"BUY  ..the winners themselves":gw&x.g,"BUY  ..peers, not the winners":gw&~x.g&~x.b,"BUY  ..winners near yearly high":gw&x.g&(x.hi>-.05),"BUY  ..top 6-month strength":gw&lead,
     "BUY single strong report, no group":x.g&~gw,"BUY single, near yearly high":x.g&(x.hi>-.05),"SHORT weak-earnings industry, all":bw,"SHORT  ..the losers themselves":bw&x.b,"SHORT single weak report":x.b&~bw}
for off in range(0,21,7):
    for t in range(260+off,len(c)-22,21):
        x=cross(t)
        if len(x)<200: continue
        big=x.f21>=.2
        if big.sum()>=10:
            for lab,o in ((x.ind.to_numpy(),real),(rng.permutation(x.ind.to_numpy()),rand)): o.append(pd.Series(lab[big]).value_counts().head(5).sum()/big.sum())
        for k,m in sets(x).items():
            y=x[m]
            if len(y)>=3:
                sv=x.vol.rank(pct=True); peers=x[(sv>=sv[m].quantile(.25))&(sv<=sv[m].quantile(.75))]     # equally jumpy stocks
                rows.append((off,c.index[t],k,len(y),y.f21.mean()-x.f21.mean(),y.f21.mean()-peers.f21.mean(),y.f21.mean()-FS[21].iloc[t],y.f63.mean()-x.f63.mean(),y.f63.mean()-FS[63].iloc[t],(y.f21>=.2).mean(),(y.f21<=-.15).mean()))
r=pd.DataFrame(rows,columns="off date set n a21 j21 s21 a63 s63 p20 pd".split()); print("top-5 share real",np.mean(real).round(2),"by chance",np.mean(rand).round(2))
T=lambda g,k:np.nanmean([a[k].mean()/(a[k].std()/a[k].count()**.5) for _,a in g.groupby("off")])
print(r.groupby("set").apply(lambda g:pd.Series({"months":len(g)//3,"n":g.n.mean(),"21d vs avg":g.a21.mean()*100,"t":T(g,"a21"),"vs jumpy":g.j21.mean()*100,"vs SPY":g.s21.mean()*100,"63d vs avg":g.a63.mean()*100,"63 vs SPY":g.s63.mean()*100,"P+20":g.p20.mean()*100,"P-15":g.pd.mean()*100,"to2020":g.a21[g.date<"2020-07"].mean()*100,"since":g.a21[g.date>="2020-07"].mean()*100})).round(2).to_string())
x=cross(len(c)-1); gw=(x.ng>=2)&(x.ng/x.n>=.15)&(x.ng>x.nb*2); bw=(x.nb>=2)&(x.nb/x.n>=.15)&(x.nb>x.ng*2)
print("NOW strong",x[gw].groupby("ind").agg(n=("n","first"),good=("ng","first"),r21=("r21","median")).round(2).to_string()); print(x[x.g].sort_values("dv",ascending=False).head(14)[["ind","r21","hi"]].round(2).to_string()); print("NOW weak",x[bw].ind.unique())
