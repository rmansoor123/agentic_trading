# Who calculates a trade's result

**One rule: `src/barstore/lab/engine.py`.** `simulate` follows many trades, `walk` one, `follow` one for a screen, `forward_returns` scores signals. All give the same answer for the same trade
(`tests/test_one_rule.py`, `tests/test_one_result_everywhere.py`). New code that follows a trade must call them; a test fails when another file starts checking stops by itself.

The rule: bought at the open of the next market session. Each day the open comes first: past the stop or the target, the trade ends at the open. Then the stop, then the target, during the day (daily prices cannot say which came first, so the worse is taken). Otherwise the close of the last day. No price, no trade: a halted stock is sold at its next open; one that never trades again counts at its last price. Days are market sessions. The market or average stock is measured from the same open to the same moment; for a fill during the day, the hour is unknown and the middle of open and close is used.

| Part | Used by | Now |
|---|---|---|
| `lab/engine.py` `simulate`, `portfolio`, `account` | all new tests, "Trading system" results | the rule itself |
| `system/measure.py` `traded` | Every strategy, Baseline tests, nightly job | calls `simulate` |
| `system/measure.py` `trades`, `record` | nothing on screen | kept only to repeat the first runs |
| `opportunity/outcomes.py` `follow` | the opportunity database | its own fast loop over 4.9 million stock-days; equal to `simulate` and `forward_returns` (tested) |
| `opportunity/journal.py` `results` | Lead journal | lists: `plan.trades`; strategies: the trades of `measure.traded` |
| `intel/study.py` `trades`, `intel/forward.py` `results` | Ranked opportunities: study, lab and forward journal | call `simulate`, with a given entry level for orders at a breakout |
| `book/account.py` `run` | Daily Book account, past and paper | an account of whole shares filled at the open, with order limits; costs from `E.costs`. Checks no stops: positions end by a new decision |
| `alpha/plans.py` `follow`, `progress` | Opportunity board: past plans and the forward test | its own fast loop over 3.9 million stock-days and both sides; the same trades end on the same day at the same price as in the engine (tested) |
| `trade/follow.py` `trade` | Trade management: past opportunities, paper trades and shadows on the board | its own loop, because entries can wait and stops can move; equal to a plain reading of the rules (tested), and a paper trade equals the study's trade (tested) |
| `trade/portfolio.py` `run` | Trade management accounts | money for the trades of `trade/follow.py`; checks no stops |
| `trade/ledger.py` `night` | paper accounts of the board | an account book that is only added to; fills and exits come from `trade/follow.py`, and it agrees with `trade/portfolio.py` (tested) |
| `trade/shadow.py` `night` | five frozen momentum accounts followed forward | calls `book/account.py` `run` one evening at a time |
| `regime/outcome.py` `follow` | was a wave right, wrong or not seen | same order of events as `trade/follow.py`; gives a label, not money |
| `intel/answers.py` `follow` | wave research | largest moves after each day, not trades |
| `plan.py` `trades` | Morning plan, sector and jump leads | calls `follow` |
| `practice.py` `trades`, `stopped_return` | Practice shorts, stop study | calls `follow`, `walk` |
| `practice_plans.py` `trades` | Practice dips and pairs | calls `follow` for each leg |
| `ledger.py` | Track record, stop and parameter sweeps | calls `walk` on market sessions |
| `ideas.py` | Logged ideas | calls `walk` |
| `lab/trade_plans.py` `simulate` | trade plan, moving average and screen studies | calls `simulate` |
| `calibration.py`, `lab/panel.py`, `lab/leader_signals.py`, `flow/pressure.py` | signal lab, Daily Book weights, flow studies | call `forward_returns` |
| `paper/outcome.py` | paper record | calls the ledger |
| `book/replay.py` `open_to_open` | Daily Book replay and live record, Wave results | daily steps from open to open; compounded they equal the engine's trade (tested) |
| `backtest/engine.py` | Backtest page | an account of whole shares; same fills as `portfolio` (tested). Cash can no longer go below zero |
| `intraday_lab/sim.py` | intraday lab | minutes, not days, so its own loop; same order of events (open, stop, target) |
| `macro/lab.py`, `themes.py`, `scripts/run_persistence_study.py`, `system/measure.py` `market_record` | index and fund studies | plain index returns, no stops, no halts: nothing to differ |

What still differs on purpose, and says so: screens that follow single picks (plan, practice, ideas) show results **before** costs; strategy tests show them **after** costs, with the return before costs beside it.

Since Phase 4.1, costs, borrowing and what happens at a fill come from `lab/execution.py` for all of them. Phase 5 adds no engine: `scripts/run_quant.py` and `scripts/precompute_quant.py` use the same prices, costs and `book/account.py`.

Phase 10 adds no engine. `registry/review.py` measures earlier leads from the next open with the costs of `lab/execution.py`; the register reads what each module wrote and measures nothing. Dollars traded and company size come from `lab/volume.py` everywhere.
