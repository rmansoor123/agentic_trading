def limit_by_sector(ranked_tickers: list[str], sector_of: dict[str, str],
                    max_per_sector: int) -> list[str]:
    """Walk tickers in rank order (best first); keep at most max_per_sector per
    sector, dropping the rest (REQ-6.3)."""
    counts: dict[str, int] = {}
    kept = []
    for t in ranked_tickers:
        sector = sector_of.get(t, "UNKNOWN")
        if counts.get(sector, 0) < max_per_sector:
            kept.append(t)
            counts[sector] = counts.get(sector, 0) + 1
    return kept
