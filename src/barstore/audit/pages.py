"""Every page and tab with the addresses it reads. tests/test_audit.py compares this with the pages of the app, so that a new page cannot be forgotten.
P(route, page, tab, [(address, parts shown or None for all)], note)"""
from __future__ import annotations

from typing import NamedTuple


class P(NamedTuple):
    route: str
    page: str
    tab: str | None
    reads: tuple
    note: str = ""


def _p(route, page, tab, *reads, note=""):
    return P(route, page, tab, tuple((r, None) if isinstance(r, str) else r for r in reads), note)


MORNING = lambda *k: ("/api/morning", k + ("today", "last_session", "failed"))
SYSTEM, INTEL, REG = (lambda a: lambda *k: (a, k + ("available", "as_of")))("/api/system"), (lambda a: lambda *k: (a, k + ("available", "as_of", "trade_date", "updated")))("/api/intel"), (lambda a: lambda *k: (a, k + ("available", "as_of")))("/api/registry")
SAMPLE = "For single stocks: a sample, the first buy and the first short of the Morning plan."
PAGES = [
    _p("", "Today", None, "/api/focus", "/api/practice/plans", "/api/watchlist/running"),
    _p("plan", "Morning plan", None, "/api/plan"),
    _p("system", "Trading system", "Leads today", SYSTEM("market", "dips", "book", "book_note", "book_live", "passed_over", "sector", "jumps", "jump_note", "month_end", "trades", "summary")),
    _p("system", "Trading system", "Market state", SYSTEM("regime", "market")),
    _p("system", "Trading system", "Waves", "/api/waves"),
    _p("system", "Trading system", "What is trending", SYSTEM("groups", "stocks")),
    _p("system", "Trading system", "Traders and strategies", SYSTEM("rulebook", "regime")),
    _p("system", "Trading system", "Every strategy", SYSTEM("rulebook")),
    _p("system", "Trading system", "Baseline tests", SYSTEM("rulebook")),
    _p("system", "Trading system", "Signals", "/api/strategy-signals"),
    _p("journal", "Research and journal", "Research candidates", ("/api/journal", ("available", "as_of", "trade_date", "updated", "rules", "rows", "passed_over", "quality", "quality_since", "labels"))),
    _p("journal", "Research and journal", "Lead journal", ("/api/journal", ("available", "as_of", "summary", "rows", "odds"))),
    _p("journal", "Research and journal", "Before big moves", ("/api/big-moves", ("available", "study", "waves", "year", "years", "rows"))),
    _p("journal", "Research and journal", "Look up a day", "/api/stock-day?ticker={ticker}&day={day}", note=SAMPLE),
    _p("journal", "Research and journal", "Data limits", ("/api/big-moves", ("available", "database", "what", "living_only"))),
    _p("market", "Global macro view", None, MORNING("macro", "board"), "/api/market/etfs"),
    _p("spy", "What moved the indexes", "What moved it", "/api/market/window?fund=SPY", "/api/market/live?fund=SPY"),
    _p("spy", "What moved the indexes", "Which stocks drove it", "/api/market/drivers?fund=SPY", ("/api/registry/contribution", None)),
    _p("spy", "What moved the indexes", "Sectors over time", "/api/market/trend?months=6&fund=SPY"),
    _p("industries", "Industry view", None, MORNING("industries", "board")),
    _p("themes", "Themes", None, "/api/themes"),
    _p("correlation", "Index correlation", None, MORNING("correlation")),
    _p("trending", "Trending with news", None, MORNING("trending")),
    _p("morning", "Morning brief", None, MORNING("news", "countries", "fx", "company_cds", "movers", "news_trades"), "/api/briefing", "/api/options/status", "/api/freshness?page=morning"),
    _p("running", "Running now", None, "/api/watchlist/running", "/api/today-moves?page=running"),
    _p("movers", "News movers", None, "/api/movers", "/api/today-moves?page=movers"),
    _p("live", "Live", None, "/api/intraday/status", "/api/live/movers", "/api/intraday/netbuy", "/api/intraday/leads", "/api/freshness?page=live", note="What the screen showed at the moment of the export. The stream itself is not kept here."),
    _p("horizons", "All ideas", "Board", "/api/board"),
    _p("horizons", "All ideas", "Setups, ranked", INTEL("rows", "looked", "left")),
    _p("horizons", "All ideas", "Predicted", "/api/predictions"),
    _p("horizons", "All ideas", "Forming now", INTEL("forming", "stages")),
    _p("horizons", "All ideas", "Market and industries", INTEL("market", "sectors", "industries")),
    _p("horizons", "All ideas", "Strategies together", INTEL("strategies")),
    _p("horizons", "All ideas", "How well it works", INTEL("study", "journal")),
    _p("horizons", "All ideas", "By trader", "/api/registry"),
    _p("horizons", "All ideas", "By stock", "/api/registry/stocks?top=1000"),
    _p("horizons", "All ideas", "Looking back", "/api/registry/review"),
    _p("horizons", "All ideas", "Ideas by style", "/api/playbook?side=long", "/api/playbook?side=short", "/api/playbook/buckets", "/api/playbook/track"),
    _p("horizons", "All ideas", "Pre-market", "/api/briefing"),
    _p("horizons", "All ideas", "Daily Book", "/api/book"),
    _p("ideas", "My Ideas", None, ("/api/ideas/scorecard", None), ("/api/ideas", None), note="The user's own list. Only counts and results are exported, never a name."),
    _p("research", "Research", None, "/api/research/{ticker}", note=SAMPLE),
    _p("screener", "Screener", None, "/api/screens", "/api/leads?top_n=50", "/api/sectors"),
    _p("analyze", "Analyze", None, "/api/indicators/catalog", "/api/indicators/{ticker}", note=SAMPLE),
    _p("practice", "Practice trades", None, "/api/practice", "/api/practice/plans"),
    _p("portfolio", "Portfolio management", None, "/api/portfolio"),
    _p("library", "Strategy library", "Known strategies", "/api/library"),
    _p("library", "Strategy library", "Evidence", "/api/registry/evidence"),
    _p("strategies", "Strategies and lab", "Try a mix", "/api/lab/opportunities", note="Runs on request: the export holds its settings, not a result."),
    _p("strategies", "Strategies and lab", "Portfolio and hedges", "/api/lab/portfolio"),
    _p("strategies", "Strategies and lab", "Regimes and strategy fit", "/api/lab/regimes"),
    _p("strategies", "Strategies and lab", "Trade management", "/api/lab/trades"),
    _p("strategies", "Strategies and lab", "Engines and board", "/api/lab/engines"),
    _p("strategies", "Strategies and lab", "Factors and models", "/api/lab/factors"),
    _p("strategies", "Strategies and lab", "Early waves", ("/api/lab/factors", ("available", "waves", "periods", "names")), ("/api/registry/studies", None)),
    _p("strategies", "Strategies and lab", "Waves", "/api/lab/waves"),
    _p("strategies", "Strategies and lab", "Conditions", "/api/lab/conditions"),
    _p("strategies", "Strategies and lab", "Daily Book account", "/api/lab/book"),
    _p("strategies", "Strategies and lab", "Baseline strategies", "/api/strategies", "/api/criteria"),
    _p("backtest", "Backtest", None, "/api/backtest/available", "/api/strategies", note="Runs on request and keeps nothing: the export holds its settings, not a result."),
    _p("scorecard", "Scorecard", None, "/api/scorecard?strategy=ma_crossover&start={scored}&end={scored}", "/api/backtest/available", "/api/strategies", note="One date as an example, a month back."),
    _p("paper", "Paper", None, "/api/paper/journal", "/api/paper/livescorecard"),
    _p("reports", "Reports", None, "/api/reports", "/api/reports/cohort"),
    _p("glossary", "Glossary", None, "/api/glossary", "/api/reference"),
    _p("jobs", "Jobs", None, "/api/jobs", "/api/data-health", "/api/freshness"),
]
# addresses of the app that no page entry reads, and why
NOT_READ = {"/api/health": "only says that the app runs", "/api/meta": "in the manifest", "/api/dates": "a list of all sessions", "/api/today": "older form of Leads, no page shows it", "/api/decisions": "the decision log is in the public repository, docs/DECISIONS.md", "/api/buckets": "names of the holding times", "/api/leads/buckets": "older lists, on no page", "/api/lab/buckets": "names of the holding times", "/api/leads/lab": "older lists, on no page",
            "/api/scoring/config": "settings, on no page", "/api/lab/trades/groups": "cuts of the trade study chosen by hand", "/api/indicators/screen": "a search chosen by hand", "/api/market/day": "on no page", "/api/ideas/buckets": "names in the user's own list", "/api/intraday/watchlist": "the user's own watchlist", "/api/intraday/stream": "a live stream",
            "/api/registry/stamps": "in the evidence", "/api/registry/opportunity/{opportunity:path}": "every opportunity is in opportunity_registry.jsonl"}
