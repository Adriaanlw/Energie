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
from dataclasses import dataclass, field, replace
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


def _lichtsoort(venster: tuple[datetime, datetime]) -> str:
    """Praktische tip: overdag naar buiten, anders een daglichtlamp of fel licht binnen."""
    midden = venster[0] + (venster[1] - venster[0]) / 2
    if 9 <= midden.hour < 16:
        return "buiten of bij een raam (anders daglichtlamp)"
    return "daglichtlamp of fel licht binnen (buiten is het waarschijnlijk donker)"


def _verschoven(klok: KlokStand, uren: float) -> KlokStand:
    return replace(klok, midslaap=klok.midslaap + uren, inslapen=klok.inslapen + uren, wakker=klok.wakker + uren)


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
    verschil_override: Optional[float] = None,
) -> Reisplan:
    """Maak een jetlagplan.

    `verschil_override` (alleen intern, voor de terugreis): hoeveel uur je klok echt terug moet,
    als je klok op de bestemming nog niet helemaal was omgeschakeld.
    """
    voorbereiden_dagen = max(0, voorbereiden_dagen)
    verschil = tijdsverschil(thuis, bestemming, _moment(vertrek, 12, thuis))
    te_schuiven = verschil if verschil_override is None else verschil_override
    # Je lichaamsklok kent geen zomertijd: reken in de thuistijd zoals die bij vertrek gold.
    thuis_klok = timezone(_moment(vertrek, 12, thuis).utcoffset())
    verblijf = (terug - vertrek).days if terug else None
    slaapduur = klok.wakker - klok.inslapen

    def plaats(d: date) -> tuple[str, ZoneInfo]:
        if d < vertrek or (terug and d >= terug):
            return thuis_naam, thuis
        return bestemming_naam, bestemming

    if abs(te_schuiven) < 2:
        uitleg = (
            f"Het tijdsverschil is maar {te_schuiven:+.1f} uur. Leef direct op lokale tijd en neem "
            "'s ochtends daglicht."
        )
        return Reisplan(verschil, "geen aanpassing nodig", uitleg, [])

    # --- Korte reis: ankerslaap op thuistijd ---
    if verblijf is not None and verblijf <= KORTE_REIS_DAGEN:
        dagen = []
        d = vertrek
        while d < terug:
            naam, tz = plaats(d)
            midden = _moment(d, klok.midslaap + 24, thuis_klok)  # midden van je thuis-nacht
            anker = ((midden - timedelta(hours=2)).astimezone(tz), (midden + timedelta(hours=2)).astimezone(tz))
            tmin = (midden + timedelta(hours=TEMP_MIN_NA_MIDSLAAP)).astimezone(tz)
            wek_thuis = _moment(d, klok.wakker + 24, thuis_klok).astimezone(tz)
            opm = [
                f"Ankerslaap: slaap in elk geval van {anker[0]:%H:%M} tot {anker[1]:%H:%M} (je thuis-nacht); "
                "de rest van je slaap mag op een moment dat hier uitkomt (Minors & Waterhouse 1981).",
                "Plan belangrijke afspraken in je thuis-daguren als dat kan.",
                f"Rond {tmin:%H:%M} (je biologische nacht) liefst geen fel licht.",
            ]
            dagen.append(ReisDag(d, naam, anker[0], anker[1], (wek_thuis, wek_thuis + timedelta(hours=3)),
                                 (tmin - timedelta(hours=3), tmin + timedelta(hours=1)), opm))
            d += timedelta(days=1)
        uitleg = (
            f"Je bent maar {verblijf} dag(en) weg. Je klok verschuiven kost meer dagen dan je er bent, "
            "en bij thuiskomst zou je opnieuw een jetlag krijgen. Daarom: blijf zoveel mogelijk op je "
            "thuisritme, met in elk geval 4 uur 'ankerslaap' in je thuis-nacht (Waterhouse e.a. 2007)."
        )
        return Reisplan(verschil, "op thuistijd blijven", uitleg, dagen)

    # --- Langer verblijf: klok verschuiven ---
    richting, totaal, tempo = kies_strategie(te_schuiven)
    teken = -1 if richting == "vervroegen" else 1  # in thuis-uren: vervroegen = eerder
    benodigd = math.ceil(totaal / tempo)
    voor = min(voorbereiden_dagen, max(0, benodigd - 1))

    # Terugreis eerst bepalen, zodat heen- en terugplan niet over elkaar heen vallen.
    voor_terug = 0
    if met_terugreis and terug and verblijf and verblijf > KORTE_REIS_DAGEN:
        voor_terug = min(voorbereiden_dagen, max(0, verblijf - 2))

    dagen = []
    bereikt = 0.0  # verschuiving die je klok aan het BEGIN van de dag al heeft
    d = vertrek - timedelta(days=voor)
    laatste = terug - timedelta(days=1 + voor_terug) if terug else vertrek + timedelta(days=benodigd + 1)
    lokaal_bed = _moment(vertrek, klok.inslapen + 24, bestemming)  # je gewone bedtijd, op lokale klok
    vorige_wek: Optional[datetime] = None  # geplande wektijd van vanochtend
    while d <= laatste:
        doel = min(totaal, bereikt + tempo)  # waar we vandaag naartoe werken
        naam, tz = plaats(d)
        # Lichaamsklok: bedtijd vanavond (richting het doel) en wektijd morgenochtend.
        bed = _moment(d, klok.inslapen + 24 + teken * doel, thuis_klok).astimezone(tz)
        wek = _moment(d + timedelta(days=1), klok.wakker + teken * doel, thuis_klok).astimezone(tz)
        wek_vandaag = _moment(d, klok.wakker + teken * bereikt, thuis_klok).astimezone(tz)
        if vorige_wek is not None and d > vertrek:
            wek_vandaag = vorige_wek.astimezone(tz)  # op de bestemming: je lokale wektijd
        tmin = _moment(d, klok.midslaap + TEMP_MIN_NA_MIDSLAAP + teken * bereikt, thuis_klok).astimezone(tz)
        opm: list[str] = []
        op_bestemming = tz is bestemming and d >= vertrek
        if op_bestemming:
            # Slapen in de lokale nacht waar het kan (praktischer, en helpt mee).
            gewoon = bed.replace(hour=lokaal_bed.hour, minute=lokaal_bed.minute)
            if gewoon < bed - timedelta(hours=12):
                gewoon += timedelta(days=1)
            elif gewoon > bed + timedelta(hours=12):
                gewoon -= timedelta(days=1)
            if richting == "verlaten":
                # Westwaarts: later opblijven gaat makkelijk; niet vóór 21:30 lokaal naar bed.
                bed = max(bed, gewoon - timedelta(minutes=90))
            else:
                # Oostwaarts: hooguit een uur eerder dan je lichaamsklok wil, en niet later dan nodig.
                bed = max(gewoon, bed - timedelta(hours=1)) if bed > gewoon else bed
            wek = bed + timedelta(hours=slaapduur)
        if richting == "vervroegen":
            begin = max(wek_vandaag, tmin)
            zoek = (begin, begin + timedelta(hours=LICHT_OCHTEND_U))
            vermijd = (bed - timedelta(hours=3), bed)
            opm.append(f"Licht zoeken: {_lichtsoort(zoek)}. 's Avonds gedimd licht.")
            if wek_vandaag < tmin:
                opm.append(f"Ben je wakker voor {tmin:%H:%M}? Dan nog geen fel licht (zonnebril/gedimd); "
                           "dat zou je klok de verkeerde kant op duwen.")
        else:
            zoek = (bed - timedelta(hours=LICHT_AVOND_U), bed)
            vermijd = (wek_vandaag, max(wek_vandaag, tmin) + timedelta(hours=2))
            opm.append(f"Licht zoeken in de late middag/avond: {_lichtsoort(zoek)}. "
                       "'s Ochtends de eerste uren geen fel licht (zonnebril buiten).")
            if op_bestemming:
                opm.append("Word je erg vroeg wakker? Blijf dan in het donker liggen of houd het licht gedimd.")
        if d < vertrek:
            opm.append(f"Voorbereiden ({naam}): begin al met schuiven.")
        elif d == vertrek:
            opm.append("Reisdag: slaap in het vliegtuig alleen in je nieuwe slaapvenster; oogmasker en oordoppen. "
                       "Bij aankomst gelden de tijden hierboven (lokale tijd).")
        if doel >= totaal:
            opm.append("Klaar: je klok loopt nu (vrijwel) op lokale tijd. Gewoon ochtendlicht nemen.")
        dagen.append(ReisDag(d, naam, bed, wek, zoek, vermijd, opm))
        vorige_wek = wek
        bereikt = doel
        d += timedelta(days=1)
        if bereikt >= totaal and d > vertrek + timedelta(days=1):
            break
    bereikt_terug = bereikt

    uitleg = (
        f"Tijdsverschil {verschil:+.1f} uur. Strategie: je klok {totaal:.1f} uur {richting} "
        f"(max ~{tempo:g} uur per dag), dus ongeveer {benodigd} dagen"
        + (f", waarvan {voor} al voor vertrek." if voor else ".")
        + (" Later schuiven is hier sneller dan vroeger." if te_schuiven > 0 and richting == "verlaten" else "")
        + " De lichttijden zijn het belangrijkst. Slaap op je bestemming zoveel mogelijk in de lokale nacht."
    )
    plan = Reisplan(verschil, f"klok {richting}", uitleg, dagen)

    if voor_terug or (met_terugreis and terug and verblijf and verblijf > KORTE_REIS_DAGEN):
        # Hoe ver is je klok bij vertrek naar huis echt verschoven? (= wat het heenplan haalde)
        klok_daar = _verschoven(klok, teken * bereikt_terug + verschil)  # in lokale uren van de bestemming
        plan.terugreis = maak_reisplan(
            klok_daar, bestemming, thuis, terug, None, voorbereiden_dagen,
            bestemming_naam=thuis_naam, thuis_naam=bestemming_naam, met_terugreis=False,
            verschil_override=teken * bereikt_terug,
        )
        if bereikt_terug < totaal:
            plan.uitleg += (f" Je bent korter weg dan het schuiven duurt: je klok is bij vertrek naar huis "
                            f"ongeveer {bereikt_terug:.0f} van de {totaal:.0f} uur verschoven; het terugplan houdt daar "
                            "rekening mee.")
    if terug:
        later = tijdsverschil(thuis, bestemming, _moment(terug, 12, thuis))
        if abs(later - verschil) >= 0.5:
            plan.uitleg += (f" Tijdens je verblijf verandert het tijdsverschil (zomertijd) naar {later:+.1f} uur.")
    return plan
