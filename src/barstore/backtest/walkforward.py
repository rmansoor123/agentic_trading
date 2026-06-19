def walk_forward(engine, build_strategy, constructor, cost_model, splits):
    """Run engine on each (is_start, is_end, oos_start, oos_end) split; report IS and
    OOS separately so in-sample-only winners are exposed (REQ-5.3).

    `build_strategy` is a zero-arg factory returning a fresh Strategy per window.
    """
    results = []
    for is_start, is_end, oos_start, oos_end in splits:
        strat = build_strategy()
        is_res = engine.run(strat, constructor, cost_model, is_start, is_end)
        oos_res = engine.run(strat, constructor, cost_model, oos_start, oos_end)
        results.append({"in_sample": is_res, "out_of_sample": oos_res})
    return results
