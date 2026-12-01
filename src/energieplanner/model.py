"""Het driefasenmodel van alertheid (Three Process Model, Åkerstedt & Folkard).

Dit is Borbély's tweeprocessenmodel (slaapdruk S + biologische klok C),
uitgebreid met slaapinertie W (de suffe eerste periode na het wakker worden)
en met een omrekening naar de Karolinska Sleepiness Scale (KSS 1-9).

    alertheid = S + C + W          KSS = 10,6 - 0,6 x alertheid

  S  slaapdruk: daalt tijdens het wakker zijn naar 2,4, herstelt tijdens slaap naar 14,3
  C  biologische klok: 2,5 x cos(2*pi*(t - acrofase)/24), acrofase 16,8 uur voor een
     gemiddeld chronotype; schuift mee met jouw slaaptijden
  W  slaapinertie: -5,72 x e^(-1,51 x uren wakker)

Bronnen: Åkerstedt & Folkard (1997) Chronobiology International 14:115;
Ingre et al. (2014) PLoS ONE 9:e108679 (validatie, KSS-omrekening a=10,6, b=-0,6;
slaapinertie Wc=-5,72, Wd=-1,51). De waarden van S en C zijn de gepubliceerde
standaardwaarden; ze konden vanuit de bouwomgeving niet opnieuw tegen het artikel
worden gecontroleerd. De tests controleren wel dat ze de bekende
uitkomsten opleveren (KSS ~3 in de ochtend, ~7-8 in de nacht bij doorhalen).

Uitbreiding (standaard aan): een 12-uurscomponent voor de middagdip
("post-lunch dip"). Het originele model heeft die niet. Zonder die component
is alertheid de hele middag vrijwel vlak, met een hoogtepunt rond 16:00. Veel
studies vinden een piek in de late ochtend, een dip tussen 13:00 en 16:00 en
een tweede piek in de vroege avond (o.a. Monk 2005). Met amplitude 1,0 (ongeveer
0,3-0,6 KSS-punt) geeft het model precies dat patroon. Hoe diep de dip is,
verschilt sterk per persoon; de kalibratie kiest de amplitude (0,5 / 1,0 / 1,5)
die het best bij jouw metingen past.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, tzinfo
from typing import Optional

import numpy as np

from .slaap import Episode

STAP = timedelta(minutes=5)


@dataclass(frozen=True)
class Parameters:
    s_onder: float = 2.4
    s_boven: float = 14.3
    s_daling: float = 0.0353  # per uur wakker
    s_herstel: float = 0.381  # per uur slaap
    c_amplitude: float = 2.5
    c_acrofase: float = 16.8  # uur van de dag (gemiddeld chronotype)
    w_c: float = -5.72
    w_d: float = -1.51
    kss_a: float = 10.6
    kss_b: float = -0.6
    dip_amplitude: float = 1.0  # 0 = originele model zonder middagdip
    dip_voor_acrofase: float = 2.8  # dal van de dip ligt 2,8 uur voor de acrofase
    # Midslaap waarbij de acrofase 16,8 geldt (slaap ~23:00-07:00).
    referentie_midslaap: float = 3.0

    def voor_midslaap(self, midslaap: float, correctie_u: float = 0.0) -> "Parameters":
        """Parameters voor iemand met deze (gewoonte-)midslaap in uren na middernacht."""
        return replace(self, c_acrofase=self.c_acrofase + (midslaap - self.referentie_midslaap) + correctie_u)


@dataclass(frozen=True)
class Kalibratie:
    """Persoonlijke correcties, geleerd uit de vermoeidheidsmonitor."""

    fase_correctie_u: float = 0.0
    kss_schaal: float = 1.0
    kss_verschuiving: float = 0.0
    dip_amplitude: Optional[float] = None  # None = standaard
    dagen: int = 0
    uren: float = 0.0


def klok_uur(t: datetime) -> float:
    return t.hour + t.minute / 60 + t.second / 3600


def proces_c(uur: np.ndarray, p: Parameters) -> np.ndarray:
    c = p.c_amplitude * np.cos(2 * np.pi * (uur - p.c_acrofase) / 24)
    if p.dip_amplitude:
        dal = p.c_acrofase - p.dip_voor_acrofase
        c = c - p.dip_amplitude * np.cos(2 * np.pi * (uur - dal) / 12)
    return c


@dataclass
class Curve:
    tijden: list[datetime]
    wakker: np.ndarray
    s: np.ndarray
    c: np.ndarray
    w: np.ndarray
    kss: np.ndarray

    @property
    def alertheid(self) -> np.ndarray:
        return self.s + self.c + self.w

    def index(self, t: datetime) -> int:
        i = int(round((t - self.tijden[0]) / STAP))
        return max(0, min(len(self.tijden) - 1, i))

    def kss_op(self, t: datetime) -> float:
        return float(self.kss[self.index(t)])


def simuleer(
    episodes: list[Episode],
    van: datetime,
    tot: datetime,
    tz: tzinfo,
    p: Parameters,
    kalibratie: Optional[Kalibratie] = None,
    s_start: float = 8.0,
) -> Curve:
    """Rekent S, C, W en KSS uit in stappen van 5 minuten.

    Begin minstens een week vóór de periode die je wilt zien: dan is de
    beginwaarde van S uitgedoofd en telt je slaapgeschiedenis (slaapschuld) mee.
    """
    n = int((tot - van) / STAP) + 1
    tijden = [van + i * STAP for i in range(n)]
    wakker = np.ones(n, dtype=bool)
    for e in episodes:
        if e.eind <= van or e.start >= tot:
            continue
        i0 = max(0, int(math.ceil((e.start - van) / STAP)))
        i1 = min(n, int(math.ceil((e.eind - van) / STAP)))
        wakker[i0:i1] = False

    dt = STAP.total_seconds() / 3600
    daal = math.exp(-p.s_daling * dt)
    herstel = math.exp(-p.s_herstel * dt)
    s = np.empty(n)
    w = np.zeros(n)
    huidige = s_start
    uren_wakker = 0.0
    for i in range(n):
        if wakker[i]:
            uren_wakker = uren_wakker + dt if i > 0 and wakker[i - 1] else 0.0
            huidige = p.s_onder + (huidige - p.s_onder) * daal
            w[i] = p.w_c * math.exp(p.w_d * uren_wakker)
        else:
            huidige = p.s_boven - (p.s_boven - huidige) * herstel
        s[i] = huidige

    uur = np.array([klok_uur(t.astimezone(tz)) for t in tijden])
    c = proces_c(uur, p)
    kss = p.kss_a + p.kss_b * (s + c + w)
    if kalibratie is not None:
        kss = kalibratie.kss_verschuiving + kalibratie.kss_schaal * kss
    kss = np.clip(kss, 1.0, 9.0)
    return Curve(tijden, wakker, s, c, w, kss)


# ---------------------------------------------------------------------------
KSS_OMSCHRIJVING = {
    1: "extreem alert",
    2: "zeer alert",
    3: "alert",
    4: "redelijk alert",
    5: "niet alert, niet slaperig",
    6: "enkele tekenen van slaperigheid",
    7: "slaperig, maar zonder moeite wakker blijven",
    8: "slaperig, enige moeite om wakker te blijven",
    9: "zeer slaperig, vechten tegen de slaap",
}


def kss_niveau(kss: float) -> str:
    """Zelfde indeling als de vermoeidheidsmonitor."""
    if kss < 4.5:
        return "alert"
    if kss < 5.5:
        return "redelijk alert"
    if kss < 7.0:
        return "slaperig"
    return "zeer slaperig"
