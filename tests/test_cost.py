from barstore.backtest.cost import CostModel


def test_buy_and_sell_fills_apply_slippage():
    c = CostModel(commission_bps=10.0, slippage_bps=5.0)
    assert c.buy_fill(100.0) == 100.0 * (1 + 5.0 / 1e4)    # 100.05
    assert c.sell_fill(100.0) == 100.0 * (1 - 5.0 / 1e4)   # 99.95


def test_commission_is_bps_of_notional():
    c = CostModel(commission_bps=10.0, slippage_bps=0.0)
    assert c.commission(10000.0) == 10.0                   # 0.1% of 10000


def test_zero_model_has_no_costs():
    z = CostModel.zero()
    assert z.buy_fill(100.0) == 100.0
    assert z.sell_fill(100.0) == 100.0
    assert z.commission(10000.0) == 0.0
