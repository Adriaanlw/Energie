"""Combineert de signalen tot één vermoeidheidsscore van 0 tot 100."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .kenmerken import beperk

# Niveaus volgens de Karolinska Sleepiness Scale (KSS, 1-9), de meest gebruikte
# gevalideerde schaal voor slaperigheid. De camera meet slaperigheid (de neiging
# om in slaap te vallen), niet algemene vermoeidheid. Zelfde grenzen als de
# energieplanner (die "alert" nog splitst in alert en neutraal):
#   alert          ~ KSS 1-5
#   slaperig       ~ KSS 6
#   zeer slaperig  ~ KSS 7-9  (vanaf KSS 7 nemen prestaties en reactietijd aantoonbaar af)
# Let op: oogsignalen stijgen vooral vanaf KSS 6-7. Onder KSS ~5 ziet de camera
# weinig verschil; "alert" betekent dus vooral: geen tekenen van slaperigheid.
ALERT = "alert"
SLAPERIG = "slaperig"
ZEER_SLAPERIG = "zeer slaperig"


@dataclass(frozen=True)
class Signalen:
    perclos: float  # 0..1
    gem_knipperduur: Optional[float]  # seconden
    knipper_verhouding: Optional[float]  # huidige knipperfrequentie / jouw normale
    geeuwen_5min: int
    knikken_5min: int
    lang_dicht_5min: int


# (gewicht, waarde waarbij het signaal begint te tellen, waarde waarbij het maximaal telt)
GEWICHTEN = {
    "perclos": (0.40, 0.04, 0.20),
    "knipperduur": (0.20, 0.15, 0.40),
    "geeuwen": (0.20, 0.0, 3.0),
    "knikken": (0.10, 0.0, 2.0),
    "knipperfrequentie": (0.10, 1.0, 1.8),
    "lang_dicht": (0.15, 0.0, 2.0),
}


def _lineair(x: float, laag: float, hoog: float) -> float:
    return beperk((x - laag) / (hoog - laag))


def bijdragen(s: Signalen) -> dict[str, float]:
    """Bijdrage per signaal (0..gewicht), handig om te laten zien waaróm je moe lijkt."""
    waarden = {
        "perclos": s.perclos,
        "knipperduur": s.gem_knipperduur,
        "geeuwen": float(s.geeuwen_5min),
        "knikken": float(s.knikken_5min),
        "knipperfrequentie": s.knipper_verhouding,
        "lang_dicht": float(s.lang_dicht_5min),
    }
    uit = {}
    for naam, (gewicht, laag, hoog) in GEWICHTEN.items():
        x = waarden[naam]
        uit[naam] = 0.0 if x is None else gewicht * _lineair(x, laag, hoog)
    return uit


# Score (0-100) -> geschatte KSS. Stukgewijs lineair; de grenzen van de
# niveaus (35 en 60) vallen op KSS 5,5 en 7.
# 35 -> KSS 5,5 (grens slaperig), 50 -> KSS 6,5 (grens zeer slaperig, ~KSS 7).
_KSS_PUNTEN = ((0.0, 3.0), (35.0, 5.5), (50.0, 6.5), (100.0, 9.0))


def kss_uit_score(score: float) -> float:
    s = max(0.0, min(100.0, score))
    for (x0, y0), (x1, y1) in zip(_KSS_PUNTEN, _KSS_PUNTEN[1:]):
        if s <= x1:
            return y0 + (y1 - y0) * (s - x0) / (x1 - x0)
    return 9.0


# PERCLOS is de best gevalideerde oogmaat (Wierwille 1994; Dinges 1998). Op zichzelf
# moet hij al een niveau kunnen bepalen: PERCLOS 15% = slaperig, 30% = zeer slaperig.
_PERCLOS_PUNTEN = ((0.04, 0.0), (0.15, 40.0), (0.30, 65.0), (0.50, 85.0))


def perclos_score(perclos: float) -> float:
    if perclos <= _PERCLOS_PUNTEN[0][0]:
        return 0.0
    for (x0, y0), (x1, y1) in zip(_PERCLOS_PUNTEN, _PERCLOS_PUNTEN[1:]):
        if perclos <= x1:
            return y0 + (y1 - y0) * (perclos - x0) / (x1 - x0)
    return _PERCLOS_PUNTEN[-1][1]


def ruwe_score(s: Signalen, gevoeligheid: float = 1.0) -> float:
    """Gewogen som van alle signalen, maar nooit lager dan wat PERCLOS alleen al zegt."""
    som = 100.0 * sum(bijdragen(s).values())
    return 100.0 * beperk(max(som, perclos_score(s.perclos)) * gevoeligheid / 100.0)


class ScoreVolger:
    """Vloeiende score (exponentieel gemiddelde) met niveaus met hysterese."""

    def __init__(self, tijdconstante_s: float, grens_licht: float, grens_moe: float, hysterese: float):
        self.tau = tijdconstante_s
        self.grens_licht = grens_licht
        self.grens_moe = grens_moe
        self.hysterese = hysterese
        self.score: Optional[float] = None
        self.niveau: Optional[str] = None
        self._t: Optional[float] = None

    def reset(self) -> None:
        self.score = None
        self.niveau = None
        self._t = None

    def update(self, t: float, ruw: float) -> float:
        if self.score is None or self._t is None:
            self.score = ruw
        else:
            dt = max(0.0, t - self._t)
            alfa = 1.0 - math.exp(-dt / self.tau)
            self.score += alfa * (ruw - self.score)
        self._t = t
        self.niveau = self._bepaal_niveau(self.score)
        return self.score

    def _bepaal_niveau(self, score: float) -> str:
        h = self.hysterese
        huidig = self.niveau
        if huidig == ZEER_SLAPERIG:
            if score >= self.grens_moe - h:
                return ZEER_SLAPERIG
            return SLAPERIG if score >= self.grens_licht - h else ALERT
        if huidig == SLAPERIG:
            if score >= self.grens_moe:
                return ZEER_SLAPERIG
            return SLAPERIG if score >= self.grens_licht - h else ALERT
        # ALERT of nog geen niveau
        if score >= self.grens_moe:
            return ZEER_SLAPERIG
        return SLAPERIG if score >= self.grens_licht else ALERT
