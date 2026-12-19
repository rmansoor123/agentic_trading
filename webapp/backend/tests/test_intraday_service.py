"""IntradayService: replay run produces + journals leads; purge keeps the journal."""
import asyncio

from demo_data import generate_demo_store
from intraday_service import IntradayService


def test_replay_run_produces_leads_and_purge_keeps_journal(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = IntradayService(str(tmp_path))
    svc.intraday_cfg = {**svc.intraday_cfg, "replay_speed": 0}     # instant replay for the test

    async def go():
        await svc.start(source="replay", watchlist=["AAPL", "MSFT"])
        await asyncio.sleep(0.5)
        await svc.stop()
    asyncio.run(go())

    assert svc.status()["watchlist"] == ["AAPL", "MSFT"]
    before = len(svc.todays_leads())
    assert before > 0                                             # the pipeline actually fired leads

    res = svc.purge_today()
    assert res["purged"] is True
    # journal is permanent — a fresh service still sees the same leads
    assert len(IntradayService(str(tmp_path)).todays_leads()) == before


def test_watchlist_manual_override(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = IntradayService(str(tmp_path))
    svc.set_watchlist(add=["AAPL"])
    assert "AAPL" in svc.watchlist
    svc.set_watchlist(remove=["AAPL"])
    assert "AAPL" not in svc.watchlist


def test_live_restart_rebuilds_state_from_todays_spill(tmp_path, monkeypatch):
    import datetime as dt
    from barstore.intraday import live_tmp
    from barstore.intraday.feed import ReplayFeed, Tick
    from barstore.intraday.session import session_bounds

    generate_demo_store(str(tmp_path), seed=7)
    now = dt.datetime.now(dt.timezone.utc)
    open_ts = session_bounds(now)[0].timestamp()
    svc = IntradayService(str(tmp_path))     # built first: its startup purge runs before the spill
    spill = live_tmp.TickSpill(str(tmp_path))
    spill.add(Tick("AAPL", open_ts + 1, 100.0, 10))
    spill.add(Tick("AAPL", open_ts + 60, 102.0, 30))
    spill.add(Tick("MSFT", open_ts - 600, 50.0, 5, "extended-hours"))
    spill.flush()

    monkeypatch.setattr(svc, "_build_feed", lambda source: ReplayFeed([]))

    async def go():
        await svc.start(source="live", watchlist=["AAPL", "MSFT"])
        await asyncio.sleep(0.05)
        await svc.stop()
    asyncio.run(go())

    assert svc.restored_ticks == 3
    st = svc._states["AAPL"]
    assert st.session_open == 100.0 and st.day_volume == 40
    assert st.vwap == (100 * 10 + 102 * 30) / 40
    assert svc._states["MSFT"].day_volume == 0          # pre-market print is not the session
    assert svc.late_start is False                      # the spill saw the open
    # net buying is rebuilt from the spill too: 100 -> 102 is an uptick (30 bought)
    nb = svc.net_buying()
    assert nb["AAPL"]["buy"] == 30 and nb["AAPL"]["sell"] == 0 and nb["AAPL"]["ratio"] == 1.0
    assert nb["AAPL"]["points"][-1] == [1, 30.0]
    assert svc.status()["prices"]["AAPL"]["net_buy_ratio"] == 1.0


def test_purge_today_removes_live_tmp(tmp_path):
    import datetime as dt
    import os
    from barstore.intraday import live_tmp
    generate_demo_store(str(tmp_path), seed=7)
    day = live_tmp.et_date(dt.datetime.now(dt.timezone.utc))
    svc = IntradayService(str(tmp_path))
    os.makedirs(live_tmp.polls_dir(str(tmp_path), day))
    assert svc.purge_today()["removed_buffer"] is True
    assert not os.path.exists(live_tmp.day_dir(str(tmp_path), day))
