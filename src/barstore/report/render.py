def render_text(report) -> str:
    lines = [f"Daily Report — {report.as_of}"]
    if report.survivorship_biased:
        lines.append("⚠️ SURVIVORSHIP-BIASED — results optimistic")
    lines.append(report.summary)
    lines.append("")
    lines.append(f"{'RANK':<5}{'TICKER':<8}{'DIR':<6}{'SCORE':>8}{'PRICE':>10}"
                 f"{'WEIGHT':>8}{'$SIZE':>12}{'STOP':>10}")
    for r in report.recommendations:
        stop = f"{r.stop:.2f}" if r.stop is not None else "-"
        lines.append(f"{r.rank:<5}{r.ticker:<8}{r.direction:<6}{r.score:>8.2f}"
                     f"{r.current_price:>10.2f}{r.suggested_weight:>8.2f}"
                     f"{r.suggested_dollars:>12.2f}{stop:>10}")
    return "\n".join(lines)
