"""Logboek per dag (CSV) zodat je later kunt terugzien wanneer je moe werd."""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Optional

from .monitor import Toestand
from .score import kss_uit_score

KOLOMMEN = [
    "tijd",
    "status",
    "score",
    "kss",
    "niveau",
    "perclos",
    "knipper_per_min",
    "gem_knipperduur",
    "geeuwen_5min",
    "knikken_5min",
    "lang_dicht_5min",
    "iso",  # tijd met tijdzone (eenduidig, ook in de nacht van de wintertijd)
]


def _getal(x: Optional[float], decimalen: int) -> str:
    return "" if x is None else f"{x:.{decimalen}f}"


class Logboek:
    def __init__(self, map_: Path):
        self.map = map_
        self._bestand = None
        self._schrijver = None
        self._datum: Optional[str] = None

    def _open(self, datum: str) -> None:
        self.sluit()
        self.map.mkdir(parents=True, exist_ok=True)
        pad = self.map / f"{datum}.csv"
        nieuw = not pad.exists() or pad.stat().st_size == 0
        self._bestand = open(pad, "a", newline="", encoding="utf-8")
        self._schrijver = csv.writer(self._bestand)
        if nieuw:
            self._schrijver.writerow(KOLOMMEN)
        self._datum = datum

    def schrijf(self, toestand: Toestand, nu: Optional[datetime] = None) -> None:
        nu = nu or datetime.now().astimezone()
        datum = nu.strftime("%Y-%m-%d")
        if datum != self._datum:
            self._open(datum)
        s = toestand.signalen
        self._schrijver.writerow(
            [
                nu.strftime("%H:%M:%S"),
                toestand.status,
                _getal(toestand.score, 1),
                "" if toestand.score is None else f"{kss_uit_score(toestand.score):.1f}",
                toestand.niveau or "",
                _getal(s.perclos if s else None, 4),
                _getal(toestand.knipper_per_min, 1),
                _getal(s.gem_knipperduur if s else None, 3),
                "" if s is None else s.geeuwen_5min,
                "" if s is None else s.knikken_5min,
                "" if s is None else s.lang_dicht_5min,
                nu.isoformat(timespec="seconds") if nu.tzinfo else "",
            ]
        )
        self._bestand.flush()

    def sluit(self) -> None:
        if self._bestand is not None:
            self._bestand.close()
        self._bestand = None
        self._schrijver = None
        self._datum = None
