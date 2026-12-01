"""Chronotype (ochtend- of avondmens) en de stand van je biologische klok.

Chronotype volgens de MCTQ (Munich ChronoType Questionnaire, Roenneberg e.a.)
-----------------------------------------------------------------------------
De wetenschappelijke maat is MSFsc: het midden van je slaap op vrije dagen,
gecorrigeerd voor het inhalen van slaap. Op vrije dagen slaap je zonder wekker,
dus dan laat je klok zien wanneer hij wil slapen. Wie op werkdagen te kort
slaapt, slaapt op vrije dagen langer uit. Dat zegt niets over je klok, dus dat
wordt eruit gerekend:

    MSF   = midden van de slaap op vrije dagen
    SDw   = slaapduur op werkdagen, SDf = op vrije dagen
    SDgem = (werkdagen x SDw + vrije dagen x SDf) / 7
    MSFsc = MSF - (SDf - SDgem) / 2      (alleen als SDf > SDw)

MSFsc is een doorlopende maat (een tijd). Voor een indeling in groepen
gebruiken sommige studies drie categorieën: vroeg (tot 4:00), intermediair
(4:00-5:00) en laat (vanaf 5:00). Dat is geen vaste standaard: de grenzen
hangen af van de populatie, en MSFsc hangt sterk af van leeftijd.
Daarnaast staat hier een fijnere indeling in vijf groepen. Die gebruikt de
grenzen 4:00 en 5:00 plus twee eigen extra grenzen (3:00 en 6:00). De vijf
namen lijken op die van de Horne-Östberg-vragenlijst (MEQ), maar dit is geen
officiële MEQ-score. Die krijg je alleen met de vragenlijst.

Sociale jetlag = |MSF - MSW|: het verschil tussen werk- en vrije dagen.

Stand van je klok
-----------------
Je klok volgt je slaaptijden (eigenlijk het licht dat daarbij hoort), maar
traag: hij kan per dag maar ongeveer een uur vervroegen en anderhalf uur
verlaten. Eén late avond verschuift hem dus maar gedeeltelijk. Dat wordt hier
nagebootst met een begrensd voortschrijdend gemiddelde.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import mean, pstdev
from typing import Optional

from .slaap import Episode, hoofdslaap_per_dag, midslaap_uren

MAX_VERVROEGING_PER_DAG = 1.0
MAX_VERLATING_PER_DAG = 1.5
VOLG_FACTOR = 0.5


def tijd_tekst(uren: float) -> str:
    """3.75 -> '03:45', -0.5 -> '23:30'."""
    m = int(round((uren % 24) * 60)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def _midslaap(e: Episode) -> float:
    return midslaap_uren(e)


@dataclass(frozen=True)
class Chronotype:
    msf: float
    msw: Optional[float]
    msfsc: float
    sd_werk: Optional[float]
    sd_vrij: float
    sociale_jetlag: Optional[float]
    vrije_nachten: int
    werknachten: int
    sd_gemiddeld: float = 0.0  # gemiddelde slaapduur over de week (MCTQ: SDweek)

    @property
    def categorie_3(self) -> str:
        if self.msfsc < 4.0:
            return "vroeg chronotype"
        if self.msfsc < 5.0:
            return "intermediair chronotype"
        return "laat chronotype"

    @property
    def categorie_5(self) -> str:
        m = self.msfsc
        if m < 3.0:
            return "uitgesproken ochtendmens"
        if m < 4.0:
            return "gematigd ochtendmens"
        if m < 5.0:
            return "neutraal type"
        if m < 6.0:
            return "gematigd avondmens"
        return "uitgesproken avondmens"

    @property
    def betrouwbaarheid(self) -> str:
        if self.vrije_nachten >= 8 and self.werknachten >= 15:
            return "betrouwbaar (4+ weken gegevens)"
        if self.vrije_nachten >= 4:
            return "redelijk (2+ weken gegevens)"
        return "voorlopig (te weinig vrije dagen gemeten)"


def bepaal_chronotype(
    episodes: list[Episode],
    vrije_dagen: tuple[int, ...] = (5, 6),
    dagen: int = 56,
    vrije_data: Optional[set[date]] = None,
) -> Optional[Chronotype]:
    """MCTQ-berekening uit gemeten slaap.

    Een vrije dag is een dag waarop je zonder wekker wakker wordt. Is je agenda
    gekoppeld, dan geeft `vrije_data` precies die dagen (geen ochtendafspraak,
    dus ook vakanties); anders gelden de weekdagen in `vrije_dagen` (0=ma).
    Ontbrekende (aangevulde) nachten tellen niet mee."""
    nachten = [(d, e) for d, e in sorted(hoofdslaap_per_dag(episodes).items()) if not e.aangevuld][-dagen:]

    def is_vrij(d: date) -> bool:
        return d in vrije_data if vrije_data is not None else d.weekday() in vrije_dagen

    vrij = [e for d, e in nachten if is_vrij(d)]
    werk = [e for d, e in nachten if not is_vrij(d)]
    n_vrij_per_week = len(vrije_dagen) if vrije_data is None else round(7 * len(vrij) / max(1, len(nachten)))
    if len(vrij) < 2:
        return None
    msf = mean(_midslaap(e) for e in vrij)
    sdf = mean(e.duur_u for e in vrij)
    msw = mean(_midslaap(e) for e in werk) if werk else None
    sdw = mean(e.duur_u for e in werk) if werk else None
    msfsc = msf
    if sdw is not None and sdf > sdw:
        n_vrij = n_vrij_per_week
        sd_gem = ((7 - n_vrij) * sdw + n_vrij * sdf) / 7
        msfsc = msf - (sdf - sd_gem) / 2
    return Chronotype(
        msf=msf,
        msw=msw,
        msfsc=msfsc,
        sd_werk=sdw,
        sd_vrij=sdf,
        sociale_jetlag=abs(msf - msw) if msw is not None else None,
        vrije_nachten=len(vrij),
        werknachten=len(werk),
        sd_gemiddeld=((7 - n_vrij_per_week) * sdw + n_vrij_per_week * sdf) / 7 if sdw is not None else sdf,
    )


@dataclass(frozen=True)
class KlokStand:
    midslaap: float  # waar je klok nu staat, uitgedrukt als midden van de slaap
    inslapen: float  # je gewoonte, uren na middernacht (23:30 = -0.5)
    wakker: float
    onzekerheid_u: float  # 1 standaardafwijking van de klokstand
    nachten: int
    onregelmatigheid_u: float  # spreiding van je midslaap over de laatste week
    laatste: Optional[date] = None


def schat_klokstand(episodes: list[Episode], standaard: tuple[float, float] = (-1.0, 7.0)) -> KlokStand:
    nachten = [(d, e) for d, e in sorted(hoofdslaap_per_dag(episodes).items()) if not e.aangevuld][-28:]
    if not nachten:
        mid = (standaard[0] + standaard[1]) / 2
        return KlokStand(mid, standaard[0], standaard[1], 1.5, 0, 0.0)

    stand = _midslaap(nachten[0][1])
    for _, e in nachten[1:]:
        verschil = _midslaap(e) - stand
        verschil = max(-MAX_VERVROEGING_PER_DAG, min(MAX_VERLATING_PER_DAG, VOLG_FACTOR * verschil))
        stand += verschil

    recent = [e for _, e in nachten[-7:]]
    spreiding = pstdev([_midslaap(e) for e in recent]) if len(recent) > 1 else 0.0
    # Inslapen/wakker: gewogen naar recent, maar via dezelfde klokstand gecentreerd.
    duur = mean(e.duur_u for e in recent)
    basis = 1.25 if len(nachten) < 3 else max(0.5, 1.25 - 0.04 * len(nachten))
    onzekerheid = min(2.0, basis + 0.5 * spreiding)
    return KlokStand(
        midslaap=stand,
        inslapen=stand - duur / 2,
        wakker=stand + duur / 2,
        onzekerheid_u=onzekerheid,
        nachten=len(nachten),
        onregelmatigheid_u=spreiding,
        laatste=nachten[-1][0],
    )
