def record_recommendations(report_builder, journal, as_of, current_holdings=None,
                           equity_curve=None):
    """Generate the daily report with the SAME ReportBuilder used in backtest, and log
    it to the paper journal (REQ-8.1 anti-drift + REQ-8.2 log-before-capital)."""
    report = report_builder.build(as_of, current_holdings=current_holdings,
                                  equity_curve=equity_curve)
    journal.record(report)
    return report
