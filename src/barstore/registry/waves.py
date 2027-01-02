"""What each page means by a wave, side by side, and which questions about a wave we can answer. The rules stay where they are; this only names them, so that two pages are never read as one.
All of them measure against the stock's own usual swing; all but the big-move study take the market out first."""
from __future__ import annotations

SUPPORTED, EXPERIMENTAL, NONE = "supported", "experimental", "not available"
D = lambda key, name, where, what, event, target, spans, against, source: {"key": key, "name": name, "where": where, "what": what, "event": event, "target": target, "spans": spans, "measured_against": against, "source": source}
DEFINITIONS = [
    D("system", "Waves of the trading system", "Trading system, Waves", "A sustained abnormal move of two or more of its own usual swings, 1.5 times as direct as chance. Eleven stages.", "the move is already large", "none: it describes", "5 to 750 sessions in five bands", "market and own swings", "src/barstore/waves.py"),
    D("lifecycle", "Wave as a life cycle", "All ideas, Ranked setups", "Formation, ignition, expansion, maturity, decay, failed, around a level: the highest close of its base (lowest for a fall).", "a close through the level on 1.5 times the usual volume", "the gain over the average stock until the end of the holding time", "5, 21, 63 and 126 sessions", "market and own swings", "src/barstore/intel/lifecycle.py"),
    D("forming", "Forming now", "All ideas, Forming now", "The first stage of the life cycle only, with a score for how likely it breaks out.", "formation near the level", "a close through the level and a run of some swings after it", "21, 63 and 126 sessions", "market and own swings", "src/barstore/intel/tonight.py"),
    D("early", "Early waves", "All ideas, Predicted, Early waves", "Formation, ignition or a new 20-day extreme in the last five sessions, not yet far, in stocks likely to move.", "a young wave", "10% in 5 or 10 sessions, 20% in 21 or 42, 30% in 63, before half or a third of that against it", "5 to 63 sessions", "percent", "src/barstore/quant/waves.py"),
    D("board", "Waves of the opportunity board", "All ideas, Opportunity board", "The life cycle, with expansion split into acceleration and expansion and maturity into maturity and exhaustion.", "as the life cycle", "the result of the board's own plan, after costs", "5 to 63 sessions", "market and own swings", "src/barstore/alpha/board.py"),
    D("moves", "Past big moves", "Trading system, and the research pages", "A rise or fall large in percent and large for the stock, found afterwards.", "only known once it is over", "none: hindsight, for ideas only", "5 to 63 sessions", "percent and own swings", "src/barstore/opportunity/movers.py"),
    D("quant", "Wave score", "All ideas, Predicted", "The chance of a large move one way less the chance of one the other way, learned year by year.", "every stock, every evening", "as early waves", "5 to 63 sessions", "percent", "src/barstore/quant/waves.py"),
]
F = lambda key, name, state, words, source=None: {"key": key, "name": name, "state": state, "words": words, "source": source}
FORECASTS = [
    F("large", "Chance of a large move, either way", SUPPORTED, "The one forecast that held in both periods. It follows the stock's usual swings closely and says nothing about the side.", "docs/PHASE_8_REPORT.md"),
    F("up", "Chance to rise", EXPERIMENTAL, "Shown on the predicted lists. Right about as often as a coin.", "docs/PHASE_5_REPORT.md"),
    F("down", "Chance to fall", EXPERIMENTAL, "The other side of the chance to rise, with the same weakness.", "docs/PHASE_5_REPORT.md"),
    F("ignite", "Chance that a forming wave breaks out", SUPPORTED, "Breakouts are found more often than by chance. Buying them did not beat the average stock.", "src/barstore/intel/results.json"),
    F("magnitude", "Size of the expected move", SUPPORTED, "From the stock's own swings; shown as its usual move over the holding time.", "src/barstore/registry/sources.py"),
    F("remaining", "How much of the wave is left", NONE, "Only the spread of how past cases at the same stage ended is shown. It is not a forecast for the stock.", "src/barstore/alpha/study.json"),
    F("duration", "How long it will last", NONE, "Never tested as a forecast. Holding times are fixed by the strategies, not estimated."),
    F("adverse", "How far it may go against the trade", EXPERIMENTAL, "The worst day by day of past cases, and the stock's own worst of a year. Gaps can be larger.", "src/barstore/registry/shorts.py"),
    F("continue", "Chance that it goes on", NONE, "Being in a later stage was tested as a reason to buy; no setup beat the average stock dependably in both periods.", "src/barstore/intel/results.json"),
    F("exhaust", "Chance that it ends", NONE, "Leaving a wave when it looked exhausted was tested against holding on and did not help in both periods.", "docs/PHASE_7_REPORT.md"),
]


def page() -> dict:
    return {"definitions": DEFINITIONS, "forecasts": FORECASTS, "nested": "Each stock is measured in every span at once: a fall of days inside a rise of months is shown as both."}
