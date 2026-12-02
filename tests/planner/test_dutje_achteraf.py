from datetime import datetime
from zoneinfo import ZoneInfo

from energieplanner.dagboek import dutje_achteraf, lees_dutjes


def test_zestig_minuten_gelegen(tmp_path):
    tz = ZoneInfo("Europe/Amsterdam")
    assert dutje_achteraf(tmp_path, datetime(2026, 12, 2, 15, 0, tzinfo=tz), 60) == 50
    (ep,) = lees_dutjes(tmp_path, tz)
    assert (ep.eind - ep.start).total_seconds() == 50 * 60
    assert dutje_achteraf(tmp_path, datetime(2026, 12, 2, 15, 0, tzinfo=tz), 300) is None
