"""Reisplanner tegen jetlag: wanneer licht zoeken, wanneer vermijden, wanneer slapen.

Wetenschappelijke basis
-----------------------
* Licht verschuift je klok afhankelijk van het moment (fase-responscurve):
  licht vlak NA je temperatuurminimum (rond 2-3 uur voor je gewone wektijd)
  vervroegt je klok; licht in de uren DAARVOOR verlaat hem.
  (Khalsa e.a. 2003; Czeisler e.a. 1989)
* Je klok verschuift per dag maximaal ongeveer 1 uur eerder of 1,5 uur later
  (Eastman & Burgess 2009). Naar het oosten (vervroegen) is dus moeilijker.
* Bij 9 uur of meer naar het oosten is het vaak makkelijker je klok de andere
  kant op te schuiven (later), om te voorkomen dat licht op het verkeerde moment
  je juist de verkeerde kant op duwt (Eastman & Burgess).
* Korte reis (3 dagen of minder): niet verschuiven, maar op thuistijd blijven
  leven waar het kan (Waterhouse e.a. 2007). Dit raadt Huberman ook aan.
* Voor vertrek al 1-3 dagen beginnen met verschuiven maakt de jetlag korter
  (Eastman e.a. 2005).
* Melatonine (lage dosis, 0,5 mg) kan helpen, maar overleg dat met je huisarts;
  het hoort niet in een automatisch schema.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Optional
from zoneinfo import ZoneInfo

from .chronotype import KlokStand

VERVROEGEN_PER_DAG = 1.0
VERLATEN_PER_DAG = 1.5
KORTE_REIS_DAGEN = 3
OOST_GRENS = 8.0  # meer dan 8 uur naar het oosten: liever verlaten
TEMP_MIN_VOOR_WEKKEN = 2.5  # uur


@dataclass
class ReisDag:
    datum: date
    plaats: str
    bedtijd: datetime
    wektijd: datetime
    zoek_licht: Optional[tuple[datetime, datetime]]
    vermijd_licht: Optional[tuple[datetime, datetime]]
    opmerkingen: list[str] = field(default_factory=list)


@dataclass
class Reisplan:
    verschil_u: float  # bestemming min thuis, positief = oostwaarts
    strategie: str
    uitleg: str
    dagen: list[ReisDag]


def tijdsverschil(thuis: ZoneInfo, bestemming: ZoneInfo, moment: datetime) -> float:
    a = moment.astimezone(thuis).utcoffset().total_seconds() / 3600
    b = moment.astimezone(bestemming).utcoffset().total_seconds() / 3600
    v = b - a
    while v > 12:
        v -= 24
    while v <= -12:
        v += 24
    return v


def _moment(d: date, uren: float, tz: tzinfo) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz) + timedelta(hours=uren)


def _overlapt(a: tuple[datetime, datetime], b: tuple[datetime, datetime]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def maak_reisplan(
    klok: KlokStand,
    thuis: ZoneInfo,
    bestemming: ZoneInfo,
    vertrek: date,
    terug: Optional[date] = None,
    voorbereiden_dagen: int = 2,
    bestemming_naam: str = "bestemming",
) -> Reisplan:
    moment = _moment(vertrek, 12, thuis)
    verschil = tijdsverschil(thuis, bestemming, moment)
    verblijf = (terug - vertrek).days if terug else None

    def plaats(d: date) -> tuple[str, ZoneInfo]:
        if d < vertrek or (terug and d >= terug):
            return "thuis", thuis
        return bestemming_naam, bestemming

    # --- Kleine verschillen: gewoon lokale tijd aannemen ---
    if abs(verschil) < 2:
        strategie = "geen aanpassing nodig"
        uitleg = (
            f"Het tijdsverschil is maar {verschil:+.1f} uur. Leef direct op lokale tijd en neem "
            "'s ochtends daglicht."
        )
        return Reisplan(verschil, strategie, uitleg, [])

    # --- Korte reis: op thuistijd blijven ---
    if verblijf is not None and verblijf <= KORTE_REIS_DAGEN:
        dagen = []
        d = vertrek
        while d <= terug:
            naam, tz = plaats(d)
            bed = _moment(d, klok.inslapen + 24, thuis).astimezone(tz)
            wek = _moment(d, klok.wakker, thuis).astimezone(tz)
            zoek = (wek, wek + timedelta(hours=3))
            vermijd = (bed - timedelta(hours=1), bed + timedelta(hours=klok.wakker - klok.inslapen))
            opm = [
                "Blijf zoveel mogelijk op thuistijd: plan belangrijke afspraken in je thuis-daguren.",
                "Eet en drink koffie op je thuistijden als dat lukt.",
            ]
            dagen.append(ReisDag(d, naam, bed, wek, zoek, vermijd, opm))
            d += timedelta(days=1)
        uitleg = (
            f"Je bent maar {verblijf} dag(en) weg. Je klok verschuiven kost meer dagen dan je er bent, "
            "en bij thuiskomst zou je opnieuw een jetlag krijgen. Daarom: blijf op thuistijd. "
            "Hieronder staan je thuistijden omgerekend naar lokale tijd."
        )
        return Reisplan(verschil, "op thuistijd blijven", uitleg, dagen)

    # --- Langer verblijf: klok verschuiven ---
    if verschil > 0 and verschil <= OOST_GRENS:
        richting, totaal, tempo = "vervroegen", verschil, VERVROEGEN_PER_DAG
    elif verschil > 0:
        richting, totaal, tempo = "verlaten", 24 - verschil, VERLATEN_PER_DAG
    else:
        richting, totaal, tempo = "verlaten", -verschil, VERLATEN_PER_DAG
    teken = 1 if richting == "vervroegen" else -1
    benodigd = math.ceil(totaal / tempo)
    voor = min(voorbereiden_dagen, max(0, benodigd - 1))

    dagen = []
    verschoven = 0.0
    d = vertrek - timedelta(days=voor)
    laatste = terug - timedelta(days=1) if terug else vertrek + timedelta(days=benodigd + 1)
    temp_min_thuis = klok.wakker - TEMP_MIN_VOOR_WEKKEN
    while d <= laatste:
        verschoven = min(totaal, verschoven + tempo)
        verschuiving = -teken * verschoven  # in thuis-uren: vervroegen = eerder
        naam, tz = plaats(d)
        bed = _moment(d, klok.inslapen + 24 + verschuiving, thuis).astimezone(tz)
        wek = _moment(d + timedelta(days=1), klok.wakker + verschuiving, thuis).astimezone(tz)
        tmin = _moment(d + timedelta(days=1), temp_min_thuis + verschuiving, thuis).astimezone(tz)
        if richting == "vervroegen":
            zoek = (tmin, tmin + timedelta(hours=3))
            vermijd = (tmin - timedelta(hours=4), tmin)
        else:
            zoek = (tmin - timedelta(hours=3), tmin)
            vermijd = (tmin, tmin + timedelta(hours=4))
        opm = []
        slaap = (bed, wek)
        if _overlapt(zoek, slaap):
            opm.append("Het licht-venster begint tijdens je slaap: neem direct na het opstaan fel licht.")
        wakker_vandaag = (wek - timedelta(days=1), bed)
        wakker_morgen = (wek, wek + timedelta(hours=16))
        if _overlapt(vermijd, wakker_vandaag) or _overlapt(vermijd, wakker_morgen):
            opm.append("In het vermijd-venster ben je wakker: zonnebril op buiten, binnen gedimd licht.")
        if d < vertrek:
            opm.append("Thuis voorbereiden: begin al met schuiven.")
        elif d == vertrek:
            opm.append("Reisdag: slaap in het vliegtuig alleen in je nieuwe slaapvenster; oogmasker en oordoppen.")
        if verschoven >= totaal and not any("Klaar" in o for o in opm):
            opm.append("Klaar: je klok loopt nu (vrijwel) op lokale tijd. Gewoon ochtendlicht nemen.")
        dagen.append(ReisDag(d, naam, bed, wek, zoek, vermijd, opm))
        d += timedelta(days=1)
        if verschoven >= totaal and d > vertrek + timedelta(days=1):
            break

    uitleg = (
        f"Tijdsverschil {verschil:+.1f} uur. Strategie: je klok {totaal:.1f} uur {richting} "
        f"(max ~{tempo:g} uur per dag), dus ongeveer {benodigd} dagen"
        + (f", waarvan {voor} al thuis voor vertrek." if voor else ".")
        + (" Bij 9+ uur oostwaarts is later schuiven meestal makkelijker dan vroeger." if verschil > OOST_GRENS else "")
        + " Licht-vensters zijn het belangrijkst; slaaptijden mag je iets ruimer nemen."
    )
    return Reisplan(verschil, f"klok {richting}", uitleg, dagen)
