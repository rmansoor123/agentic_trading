# The user's review of Phase 2 (2026-12-31), word for word

> these are some of the issues in your phase 2 implementation :

| Finding | Severity | Required correction |
|---|---|---|
| Missing trading data can be incorrectly interpreted as a company ceasing operations | **High** | Distinguish trading halts, vendor data gaps, delistings and unresolved outcomes. |
| Historical outcomes can become associated with the wrong stock if database row ordering changes | **High** | Join features and outcomes using unique security and date identifiers. I reproduced this defect. |
| Lead journal potentially uses features from after the signal date | **High** | Enforce strict point-in-time data cutoffs. |
| Journal retains selected leads rather than the entire candidate population | **Medium** | Record all candidates, including rejected ones, to evaluate selection quality. |
| Historical fundamental and industry information remains incomplete | **Medium** | Document limitations and improve incrementally. |
| Historical strategy performance predates some recent corrections | **Medium** | Recalculate before treating those results as validated. |
| Wave research focuses on limited definitions of large moves | **Medium** | Expand to multiple horizons and separate movement potential from directional prediction. |

What was done about each: [PHASE_2_REPORT.md](../PHASE_2_REPORT.md), "The review of 2026-12-31".
