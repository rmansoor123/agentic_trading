import pandas as pd


class Ingestor:
    def __init__(self, adapter, store, source_name: str, start: str, end: str, ingested_at: str):
        self.adapter = adapter
        self.store = store
        self.source_name = source_name
        self.start = start
        self.end = end
        self.ingested_at = ingested_at

    def run(self, universe: pd.DataFrame, benchmark_symbol: str = "SPY") -> None:
        all_bars, all_actions, securities = [], [], []

        for _, row in universe.iterrows():
            ticker = row["ticker"]
            eod = self.adapter.fetch_eod(ticker, self.start, self.end)
            if eod.empty:
                continue
            eod = eod.assign(ticker=ticker, source=self.source_name, ingested_at=self.ingested_at)
            all_bars.append(eod)

            ca = self.adapter.fetch_corporate_actions(ticker)
            if not ca.empty:
                all_actions.append(ca.assign(ticker=ticker))

            meta = self.adapter.fetch_metadata(ticker)
            # Fall back to universe-row values when adapter metadata is empty
            # (e.g. when fundamentals tier is unavailable — see EODHDAdapter.fetch_metadata).
            securities.append({
                "ticker": ticker,
                "name": meta["name"] or row.get("name", ""),
                "exchange": meta["exchange"] or row.get("exchange", ""),
                "type": meta["type"] or row.get("type", ""),
                "sector": meta["sector"],
                "industry": meta["industry"],
                "first_date": eod["date"].min(),
                "last_date": eod["date"].max(),
                "is_active": True,
                "market_cap": float(meta.get("market_cap", 0.0) or 0.0),
                "shares_outstanding": float(meta.get("shares_outstanding", 0.0) or 0.0),
            })

        # Benchmark: fetch bars AND its corporate actions so benchmark() can
        # serve a point-in-time total-return series (DATA-1.10). Its actions are
        # stored under the benchmark symbol in the shared corporate_actions table.
        bench = self.adapter.fetch_eod(benchmark_symbol, self.start, self.end)
        bench_ca = self.adapter.fetch_corporate_actions(benchmark_symbol)
        if not bench_ca.empty:
            all_actions.append(bench_ca.assign(ticker=benchmark_symbol))

        bars = pd.concat(all_bars, ignore_index=True) if all_bars else pd.DataFrame()
        actions = pd.concat(all_actions, ignore_index=True) if all_actions else \
            pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])
        self.store.write_bars(bars)
        self.store.write_corporate_actions(actions)
        self.store.write_securities(pd.DataFrame(securities))
        self.store.write_delistings(pd.DataFrame(
            columns=["ticker", "delist_date", "reason", "final_value"]))  # empty, Phase 0
        self.store.write_benchmark(bench)

        hist_range = f"{bars['date'].min()}..{bars['date'].max()}" if not bars.empty else ""
        self.store.set_meta(universe_asof=self.end, history_range=hist_range,
                            vendor=self.source_name, benchmark_symbol=benchmark_symbol)
