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
