"""Nep-slaapgegevens voor tests."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from energieplanner.slaap import Episode

TZ = ZoneInfo("Europe/Amsterdam")


def nachten(
    tot: date,
    aantal: int = 28,
    inslapen: float = 23.0,
    wakker: float = 7.0,
    weekend_inslapen: float | None = None,
    weekend_wakker: float | None = None,
) -> list[Episode]:
    """Hoofdslaap per nacht; `tot` is de laatste wekdag. Uren als klokuren (23.0 = 23:00)."""
    uit = []
    for i in range(aantal):
        wd = tot - timedelta(days=aantal - 1 - i)
        vrij = wd.weekday() >= 5
        bi = weekend_inslapen if (vrij and weekend_inslapen is not None) else inslapen
        wk = weekend_wakker if (vrij and weekend_wakker is not None) else wakker
        dag_ervoor = wd - timedelta(days=1)
        start = datetime(dag_ervoor.year, dag_ervoor.month, dag_ervoor.day, tzinfo=TZ) + timedelta(hours=bi)
        if bi < 12:  # na middernacht
            start += timedelta(days=1)
        eind = datetime(wd.year, wd.month, wd.day, tzinfo=TZ) + timedelta(hours=wk)
        uit.append(Episode(start, eind))
    return uit
