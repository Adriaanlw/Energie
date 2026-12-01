"""Reisplanner tegen jetlag: wanneer licht zoeken, wanneer vermijden, wanneer slapen.

Wetenschappelijke basis
-----------------------
* Licht verschuift je klok afhankelijk van het moment (fase-responscurve;
  Khalsa e.a. 2003): licht NA je temperatuurminimum vervroegt je klok, licht in
  de uren ervóór verlaat hem. Het minimum ligt ongeveer 2 uur na het midden van
  je slaap.
* In de praktijk betekent dat (Eastman & Burgess 2009):
    - vervroegen (oostwaarts): fel licht vanaf het opstaan, 2-3 uur lang; de
      avond ervoor gedimd licht;
    - verlaten (westwaarts): fel licht in de laatste 3-4 uur voor bedtijd; 's
      ochtends de eerste uren geen fel licht (zonnebril buiten).
* Je klok verschuift per dag hooguit ~1 uur eerder of ~1,5 uur later. We kiezen
  de richting die het minste dagen kost (bij ~10+ uur oostwaarts is later
  schuiven sneller), want licht op het verkeerde moment duwt je klok de
  verkeerde kant op.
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
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Optional
from zoneinfo import ZoneInfo

from .chronotype import KlokStand

VERVROEGEN_PER_DAG = 1.0
VERLATEN_PER_DAG = 1.5
KORTE_REIS_DAGEN = 3
TEMP_MIN_NA_MIDSLAAP = 2.0  # uur
LICHT_OCHTEND_U = 2.5
LICHT_AVOND_U = 3.5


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
    terugreis: Optional["Reisplan"] = None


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
    """Wandkloktijd op dag d (uren mogen <0 of >=24 zijn)."""
    extra, rest = divmod(uren, 24)
    dag = d + timedelta(days=int(extra))
    u = int(rest)
    m = int(round((rest - u) * 60))
    if m == 60:
        u, m = u + 1, 0
    if u == 24:
        dag, u = dag + timedelta(days=1), 0
    return datetime(dag.year, dag.month, dag.day, u, m, tzinfo=tz)


def kies_strategie(verschil: float) -> tuple[str, float, float]:
    """(richting, totaal aantal uren, tempo) met het minste aantal dagen."""
    if verschil > 0:
        vroeger = math.ceil(verschil / VERVROEGEN_PER_DAG)
        later = math.ceil((24 - verschil) / VERLATEN_PER_DAG)
        if vroeger < later:  # bij gelijkspel: later schuiven is voor de meeste mensen makkelijker
            return "vervroegen", verschil, VERVROEGEN_PER_DAG
        return "verlaten", 24 - verschil, VERLATEN_PER_DAG
    vroeger = math.ceil((24 + verschil) / VERVROEGEN_PER_DAG)
    later = math.ceil(-verschil / VERLATEN_PER_DAG)
    if later <= vroeger:
        return "verlaten", -verschil, VERLATEN_PER_DAG
    return "vervroegen", 24 + verschil, VERVROEGEN_PER_DAG


def maak_reisplan(
    klok: KlokStand,
    thuis: ZoneInfo,
    bestemming: ZoneInfo,
    vertrek: date,
    terug: Optional[date] = None,
    voorbereiden_dagen: int = 2,
    bestemming_naam: str = "bestemming",
    thuis_naam: str = "thuis",
    met_terugreis: bool = True,
) -> Reisplan:
    verschil = tijdsverschil(thuis, bestemming, _moment(vertrek, 12, thuis))
    # Je lichaamsklok kent geen zomertijd: reken in de thuistijd zoals die bij vertrek gold.
    thuis_klok = timezone(_moment(vertrek, 12, thuis).utcoffset())
    verblijf = (terug - vertrek).days if terug else None
    slaapduur = klok.wakker - klok.inslapen

    def plaats(d: date) -> tuple[str, ZoneInfo]:
        if d < vertrek or (terug and d >= terug):
            return thuis_naam, thuis
        return bestemming_naam, bestemming

    if abs(verschil) < 2:
        uitleg = (
            f"Het tijdsverschil is maar {verschil:+.1f} uur. Leef direct op lokale tijd en neem "
            "'s ochtends daglicht."
        )
        return Reisplan(verschil, "geen aanpassing nodig", uitleg, [])

    # --- Korte reis: op thuistijd blijven ---
    if verblijf is not None and verblijf <= KORTE_REIS_DAGEN:
        dagen = []
        d = vertrek
        while d <= terug:
            naam, tz = plaats(d)
            wek = _moment(d, klok.wakker, thuis_klok).astimezone(tz)
            bed = _moment(d, klok.inslapen + 24, thuis_klok).astimezone(tz)
            opm = [
                "Blijf zoveel mogelijk op thuistijd: plan belangrijke afspraken in je thuis-daguren.",
                "Eet en drink koffie op je thuistijden als dat lukt.",
            ]
            if not (6 <= bed.hour <= 23 or bed.hour == 0):
                opm.append("Je thuis-bedtijd valt hier op een onhandig moment: neem wat haalbaar is, "
                           "en houd het in elk geval donker tijdens je thuis-nacht.")
            dagen.append(ReisDag(d, naam, bed, wek, (wek, wek + timedelta(hours=3)),
                                 (bed - timedelta(hours=1), bed + timedelta(hours=slaapduur)), opm))
            d += timedelta(days=1)
        uitleg = (
            f"Je bent maar {verblijf} dag(en) weg. Je klok verschuiven kost meer dagen dan je er bent, "
            "en bij thuiskomst zou je opnieuw een jetlag krijgen. Daarom: blijf op thuistijd. "
            "Hieronder staan je thuistijden omgerekend naar lokale tijd; doe wat haalbaar is."
        )
        return Reisplan(verschil, "op thuistijd blijven", uitleg, dagen)

    # --- Langer verblijf: klok verschuiven ---
    richting, totaal, tempo = kies_strategie(verschil)
    teken = -1 if richting == "vervroegen" else 1  # in thuis-uren: vervroegen = eerder
    benodigd = math.ceil(totaal / tempo)
    voor = min(voorbereiden_dagen, max(0, benodigd - 1))

    dagen = []
    bereikt = 0.0  # verschuiving die je klok aan het BEGIN van de dag al heeft
    d = vertrek - timedelta(days=voor)
    laatste = terug - timedelta(days=1) if terug else vertrek + timedelta(days=benodigd + 1)
    while d <= laatste:
        doel = min(totaal, bereikt + tempo)  # waar we vandaag naartoe werken
        naam, tz = plaats(d)
        # Vandaag: opstaan volgens de klok van vandaag, slapen al richting het doel.
        wek = _moment(d, klok.wakker + teken * bereikt, thuis_klok).astimezone(tz)
        bed = _moment(d, klok.inslapen + 24 + teken * doel, thuis_klok).astimezone(tz)
        tmin = _moment(d, klok.midslaap + TEMP_MIN_NA_MIDSLAAP + teken * bereikt, thuis_klok).astimezone(tz)
        opm: list[str] = []
        if richting == "vervroegen":
            begin = max(wek, tmin)
            zoek = (begin, begin + timedelta(hours=LICHT_OCHTEND_U))
            vermijd = (bed - timedelta(hours=3), bed)
            opm.append("Fel licht direct na het opstaan (buiten, of daglichtlamp); 's avonds gedimd licht.")
            if wek < tmin:
                opm.append(f"Ben je wakker voor {tmin:%H:%M}? Dan nog geen fel licht (dat verlaat je klok); "
                           "pas daarna.")
        else:
            zoek = (bed - timedelta(hours=LICHT_AVOND_U), bed)
            vermijd = (wek, max(wek, tmin) + timedelta(hours=2))
            opm.append("Fel licht in de late middag en avond; 's ochtends de eerste uren geen fel licht "
                       "(zonnebril buiten).")
        if d < vertrek:
            opm.append("Thuis voorbereiden: begin al met schuiven.")
        elif d == vertrek:
            opm.append("Reisdag: slaap in het vliegtuig alleen in je nieuwe slaapvenster; oogmasker en oordoppen. "
                       "Bij aankomst gelden de lichttijden hierboven (lokale tijd).")
        if doel >= totaal:
            opm.append("Klaar: je klok loopt nu (vrijwel) op lokale tijd. Gewoon ochtendlicht nemen.")
        dagen.append(ReisDag(d, naam, bed, wek, zoek, vermijd, opm))
        bereikt = doel
        d += timedelta(days=1)
        if bereikt >= totaal and d > vertrek + timedelta(days=1):
            break

    uitleg = (
        f"Tijdsverschil {verschil:+.1f} uur. Strategie: je klok {totaal:.1f} uur {richting} "
        f"(max ~{tempo:g} uur per dag), dus ongeveer {benodigd} dagen"
        + (f", waarvan {voor} al thuis voor vertrek." if voor else ".")
        + (" Later schuiven is hier sneller dan vroeger." if verschil > 0 and richting == "verlaten" else "")
        + " De lichttijden zijn het belangrijkst; slaaptijden mag je iets ruimer nemen."
    )
    plan = Reisplan(verschil, f"klok {richting}", uitleg, dagen)

    if met_terugreis and terug and verblijf and verblijf > KORTE_REIS_DAGEN:
        # Na het verblijf loopt je klok op lokale tijd: zelfde gewoonte, maar in de tijdzone van de bestemming.
        plan.terugreis = maak_reisplan(
            klok, bestemming, thuis, terug, None, voorbereiden_dagen,
            bestemming_naam=thuis_naam, thuis_naam=bestemming_naam, met_terugreis=False,
        )
        if verblijf < benodigd:
            plan.uitleg += (" Let op: je bent korter weg dan het schuiven duurt; je klok is bij vertrek naar huis "
                            "nog niet helemaal om, dus de terugreis gaat in werkelijkheid sneller.")
    if terug:
        later = tijdsverschil(thuis, bestemming, _moment(terug, 12, thuis))
        if abs(later - verschil) >= 0.5:
            plan.uitleg += (f" Tijdens je verblijf verandert het tijdsverschil (zomertijd) naar {later:+.1f} uur.")
    return plan
