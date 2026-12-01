"""Zonsopkomst en -ondergang (zonsopkomstvergelijking, nauwkeurig tot ~1 minuut)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone, tzinfo
from typing import Optional

GRONINGEN = (53.22, 6.57)


@dataclass(frozen=True)
class Zon:
    opkomst: Optional[datetime]
    ondergang: Optional[datetime]
    schemer_begin: Optional[datetime]  # burgerlijke schemering (zon 6 graden onder de horizon)
    schemer_eind: Optional[datetime]

    @property
    def daglengte_u(self) -> Optional[float]:
        if self.opkomst and self.ondergang:
            return (self.ondergang - self.opkomst).total_seconds() / 3600
        return None


def _jd_naar_tijd(jd: float, tz: tzinfo) -> datetime:
    return datetime.fromtimestamp((jd - 2440587.5) * 86400, tz=timezone.utc).astimezone(tz)


def zon(d: date, breedte: float, lengte: float, tz: tzinfo) -> Zon:
    r = math.radians
    # Juliaanse dag om 0:00 UTC (eindigt op .5); n = dagnummer sinds J2000.
    jd = datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() / 86400 + 2440587.5
    n = math.ceil(jd - 2451545.0 + 0.0008)
    j_ster = n - lengte / 360
    m = (357.5291 + 0.98560028 * j_ster) % 360
    c = 1.9148 * math.sin(r(m)) + 0.0200 * math.sin(r(2 * m)) + 0.0003 * math.sin(r(3 * m))
    lam = (m + c + 180 + 102.9372) % 360
    transit = 2451545.0 + j_ster + 0.0053 * math.sin(r(m)) - 0.0069 * math.sin(r(2 * lam))
    decl = math.asin(math.sin(r(lam)) * math.sin(r(23.4397)))

    def tijden(hoogte: float) -> tuple[Optional[datetime], Optional[datetime]]:
        cos_w = (math.sin(r(hoogte)) - math.sin(r(breedte)) * math.sin(decl)) / (
            math.cos(r(breedte)) * math.cos(decl)
        )
        if not -1 <= cos_w <= 1:
            return None, None  # poolnacht of middernachtzon
        w = math.degrees(math.acos(cos_w))
        return _jd_naar_tijd(transit - w / 360, tz), _jd_naar_tijd(transit + w / 360, tz)

    op, onder = tijden(-0.833)
    s_begin, s_eind = tijden(-6.0)
    return Zon(op, onder, s_begin, s_eind)
