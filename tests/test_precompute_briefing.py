import time

import precompute_briefing as pb
from barstore.schwab import client as S


def test_schwab_days_reads_the_stored_login_only(tmp_path):
    assert pb.schwab_days(str(tmp_path)) is None
    S.TokenStore(str(tmp_path)).save({"access_token": "x", "refresh_token": "y",
                                      "refresh_expires_at": time.time() + 2.5 * 86400})
    assert pb.schwab_days(str(tmp_path)) == 2.5
