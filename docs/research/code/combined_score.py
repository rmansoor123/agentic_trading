"""The user's idea: one lead from many small signals. Nine signals with the direction published research gives them, equal weights, nothing chosen from our results. Fixed before the first run, 2026-12-30.
Month end: rank every eligible stock 0-1 on each signal, average the ranks (6+ of 9 known), buy the top tenth and short the bottom tenth at the next close, hold 21 sessions.
Reported for the tenth itself, against the average stock, and as buys minus shorts; also the same with at most a fifth of each side from one industry group being ignored (none applied).
Pass: buys minus shorts > 0 in all three periods (2003-13, 2014-20, 2021-26) and t >= 3 overall; each side is judged on its own as well."""
import sys; exec(open("docs/research/code/library_round1.py").read().split("rd = e.report_date")[0].rsplit("# --- earnings", 1)[0])
vol = r1.rolling(126, min_periods=100).std(); own = r1 - by_group(r1)
X = {"Residual momentum": own.rolling(231, min_periods=200).sum().shift(21) / own.rolling(231, min_periods=200).std().shift(21), "Industry momentum": by_group(ret(126)), "12-month momentum": c.shift(21) / c.shift(252) - 1, "Near its 52-week high": c / hi(252),
     "Calm price": -vol, "Quality: gross profit on assets": fund("gpa"), "Value: cash flow on price": fund("t_free_cash") / cap, "Few new shares": -fund("sh_g"), "Pulled back this month": -ret(21)}
K = {k: rank(x) for k, x in X.items()}; n = sum(x.notna().astype(int) for x in K.values()); score = (sum(x.fillna(0) for x in K.values()) / n).where((n >= 6) & ok); sr = score.rank(axis=1, pct=True)
P = c.to_numpy(); I = np.array(idx); bull = (spy > spy.rolling(200).mean()).to_numpy(); sp_ = spy.to_numpy(); big = (cap > 2e9).to_numpy(); rows, one = [], []
for t in np.nonzero(mend)[0]:
    if I[t] < FIRST or t + 22 >= T: continue
    f = pd.Series(np.minimum(P[t + 22] / P[t + 1] - 1, 3), index=cols).where(~((c.iloc[t + 1:t + 23] / c.iloc[t:t + 22].to_numpy() - 1).abs() >= 1.5).any()); o = ok.iloc[t] & score.iloc[t].notna(); s_ = sr.iloc[t]
    if o.sum() < 200: continue
    av = f[o].mean(); top, bot = f[o & (s_ >= .9)], f[o & (s_ <= .1)]; q5 = [f[o & (s_ > a) & (s_ <= a + .2)].mean() for a in (0, .2, .4, .6, .8)]
    rows.append((I[t], top.mean(), bot.mean(), av, sp_[t + 22] / sp_[t + 1] - 1, (top > 0).mean(), (bot < 0).mean(), bull[t], len(top), *q5)); one.append({k: f[o & (x.iloc[t] >= .9)].mean() - f[o & (x.iloc[t] <= .1)].mean() for k, x in K.items()})
D = pd.DataFrame(rows, columns="d top bot avg spy win_b win_s bull n q1 q2 q3 q4 q5".split()).set_index("d"); D["ls"] = D.top - D.bot; D.to_pickle(f"/private/tmp/claude-501/s/872523850418/scratchpad/comb_{FIRST[:4]}.pkl"); pd.DataFrame(one, index=D.index).to_pickle(f"/private/tmp/claude-501/s/872523850418/scratchpad/one_{FIRST[:4]}.pkl")
if not EXAM: z = pd.DataFrame({"s": sr.iloc[-1], "score": score.iloc[-1], **{k: x.iloc[-1] for k, x in K.items()}}).dropna(subset=["s"]); z.to_pickle("/private/tmp/claude-501/s/872523850418/scratchpad/comb_now.pkl")
