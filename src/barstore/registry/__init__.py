"""One identity for every opportunity and one record for every strategy's evidence (Phase 10). Nothing here finds, ranks or judges stocks: the modules keep doing that. This package gives their output a common form, ties evidence to the exact plan, and keeps what was said.
  contract.py   the words and the form: the twelve parts of a plan, evidence classes, lifecycle states, the fields of an opportunity
  plans.py      the plans of the modules whose rules are written in code, and what their tests found
  evidence.py   the registry of all strategies, built from plans.py and from what the studies left
  sources.py    reads each module's output and gives it the common form
  shorts.py     what can go wrong with a short, and whether the shares can be had
  store.py      keeps every evening (append-only, trade/commit.py)
  together.py   the same stock in several modules: agreement, disagreement, independence of the evidence
  personas.py   which opportunities suit which trader
  fresh.py      which session each output belongs to and whether it can be used
  review.py     what became of opportunities, and large moves that were missed"""
