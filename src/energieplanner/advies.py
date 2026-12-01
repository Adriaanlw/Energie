"""Slaap- en lichtadvies voor één dag, met scenario's.

Gebaseerd op de circadiaanse wetenschap (o.a. Czeisler, Khalsa, Roenneberg,
Eastman, Walker, Drake) en de protocollen die Andrew Huberman daaruit
samenvat. Waar Huberman verder gaat dan het bewijs, staat dat erbij.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Optional

from .chronotype import KlokStand, tijd_tekst
from .zon import zon

ZEKER = "sterk bewijs"
REDELIJK = "redelijk bewijs"
ZWAK = "beperkt bewijs"


@dataclass(frozen=True)
class Advies:
    tijd: Optional[datetime]
    onderwerp: str
    tekst: str
    bewijs: str


def _t(d: date, uren: float, tz: tzinfo) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz) + timedelta(hours=uren)


def dagadvies(
    d: date,
    klok: KlokStand,
    tz: tzinfo,
    breedte: float,
    lengte: float,
    slaapbehoefte_u: float = 8.0,
    inslaaptijd_min: int = 15,
    wektijd_u: Optional[float] = None,
    dip: Optional[datetime] = None,
    bedtijd: Optional[datetime] = None,
) -> list[Advies]:
    """Advies voor dag `d` (vanaf het opstaan tot het slapengaan).

    `bedtijd` = geplande lichten-uit (uit het wekplan voor morgen); anders wektijd + 24 u - slaapbehoefte.
    """
    wek_u = klok.wakker if wektijd_u is None else wektijd_u
    wek = _t(d, wek_u, tz)
    in_bed = bedtijd or wek + timedelta(days=1) - timedelta(hours=slaapbehoefte_u, minutes=inslaaptijd_min)
    lichten_uit = in_bed
    z = zon(d, breedte, lengte, tz)
    uit: list[Advies] = []

    uit.append(
        Advies(
            wek,
            "Opstaan",
            f"Sta elke dag rond {wek:%H:%M} op, ook in het weekend (hooguit een uur later). "
            "Een vast wekmoment is het sterkste anker voor je klok.",
            ZEKER,
        )
    )

    # Ochtendlicht
    if z.opkomst is None or z.opkomst > wek + timedelta(minutes=30):
        op = f"{z.opkomst:%H:%M}" if z.opkomst else "vandaag niet"
        uit.append(
            Advies(
                wek + timedelta(minutes=10),
                "Daglichtlamp",
                f"De zon komt pas om {op} op. Zet binnen een uur na het opstaan 20-30 minuten "
                "een daglichtlamp van 10.000 lux aan, op 30-50 cm, schuin voor je (niet recht in kijken). "
                "Ga daarna, zodra het licht is, nog even naar buiten.",
                ZEKER + " (ochtendlicht) / " + REDELIJK + " (daglichtlamp bij gezonde mensen)",
            )
        )
    else:
        uit.append(
            Advies(
                wek + timedelta(minutes=15),
                "Ochtendlicht",
                "Ga binnen een uur na het opstaan naar buiten: ongeveer 10 minuten bij zon, "
                "15-20 minuten bij bewolking, 30 minuten of meer bij zware bewolking. "
                "Door een raam heen werkt veel minder goed. Geen zonnebril als het kan. "
                "(De minuten zijn Hubermans vuistregels; het principe zelf is goed onderzocht.)",
                ZEKER + " (ochtendlicht) / " + ZWAK + " (precieze minuten)",
            )
        )

    uit.append(
        Advies(
            wek + timedelta(minutes=90),
            "Cafeïne",
            "Huberman raadt aan je eerste koffie 90-120 minuten na het opstaan te nemen. "
            "Dat het de middagdip voorkomt, is niet goed onderzocht; probeer het gerust. "
            f"Beter onderzocht: na {(in_bed - timedelta(hours=8)):%H:%M} (ongeveer 8 uur voor bedtijd) "
            "geen cafeïne meer voor een gewone kop koffie (~100 mg); bij een dubbele espresso of "
            "energiedrank (~200 mg) liever 12-13 uur van tevoren stoppen (Gardiner 2023). Zelfs 6 uur "
            "voor bedtijd kost een grote dosis nog ~1 uur slaap (Drake 2013). Mensen verschillen hier sterk in.",
            ZWAK + " (moment van eerste koffie) / " + REDELIJK + " (stoptijd)",
        )
    )

    # Dutje: op jouw middagdip, en ver genoeg voor jouw bedtijd. De bekende regel
    # "voor 15:00" is een vuistregel voor iemand die rond 23:00 slaapt; voor een
    # avondmens schuift dat later. We houden 8 uur afstand tot het slapengaan.
    uiterlijk = in_bed - timedelta(hours=8)
    dutje = dip or (wek + timedelta(hours=7))
    dutje = min(dutje, uiterlijk - timedelta(minutes=20))
    uit.append(
        Advies(
            dutje,
            "Dutje (optioneel)",
            f"Alleen als je er behoefte aan hebt. Moment: rond je middagdip, uiterlijk {uiterlijk:%H:%M} wakker "
            "(8 uur voor je bedtijd; de bekende 'voor 15:00'-regel is dezelfde regel voor iemand die om 23:00 slaapt). "
            "Twee goede lengtes: (1) kort, 10-20 minuten: je komt nog niet in diepe slaap, dus je bent direct fris "
            "(Brooks & Lack 2006); (2) een volle slaapcyclus van ~90 minuten: je wordt wakker uit lichte slaap, "
            "maar het haalt meer slaapdruk weg voor de nacht, dus alleen als je bedtijd ver genoeg weg is of je "
            "slaapschuld hebt. Langer dan ~90 minuten liever niet (dan begin je aan een tweede cyclus). "
            "30-60 minuten mag ook, maar dan word je vaak uit diepe slaap gewekt en ben je 15-30 minuten suf. "
            "Het model rekent een gemeten dutje automatisch mee in je slaapdruk. "
            "Geen dutje? 10-20 minuten buiten wandelen helpt ook.",
            REDELIJK,
        )
    )

    if z.ondergang:
        uit.append(
            Advies(
                z.ondergang - timedelta(minutes=30),
                "Avondzon",
                f"De zon gaat om {z.ondergang:%H:%M} onder. Huberman raadt aan rond zonsondergang "
                "even buiten te zijn; het idee dat dat je beschermt tegen kunstlicht later op de avond "
                "is nauwelijks onderzocht. Buiten zijn overdag in het algemeen helpt je klok wel: "
                "meer daglicht overdag maakt je minder gevoelig voor licht 's avonds.",
                ZWAK + " (zonsondergang) / " + REDELIJK + " (daglicht overdag)",
            )
        )

    uit.append(
        Advies(
            in_bed - timedelta(hours=2),
            "Sport",
            "Sporten in de avond is meestal geen probleem voor je slaap; alleen zware training die minder "
            "dan een uur voor bedtijd eindigt, kan het inslapen vertragen (Stutz 2019). Liefst 2 uur ervoor klaar.",
            REDELIJK,
        )
    )

    # Dimmen vanaf je melatoninestart (DLMO, ~2 uur voor je gewone inslaaptijd), of eerder
    # als je vanavond eerder naar bed moet.
    dlmo = _t(d + timedelta(days=1), klok.inslapen - 2.0, tz)
    dimmen = min(dlmo, in_bed - timedelta(hours=2, minutes=30))
    uit.append(
        Advies(
            dimmen,
            "Licht dimmen",
            "Dim vanaf nu het licht: lage, warme lampen, geen fel plafondlicht. Je melatonine "
            "begint nu te stijgen (dim-light melatonin onset) en fel licht remt die en verschuift "
            "je klok later. Scherm op warme kleuren en zachter. Tot je biologische ochtend "
            f"(ongeveer {_t(d + timedelta(days=1), klok.midslaap + 3.0, tz):%H:%M}) geen fel licht, ook niet "
            "als je 's nachts even opstaat (gebruik een zwak nachtlampje).",
            ZEKER + " (licht remt melatonine) / " + REDELIJK + " (effect van schermen is klein)",
        )
    )

    uit.append(
        Advies(
            in_bed,
            "Naar bed",
            f"Lichten uit om {lichten_uit:%H:%M} ({slaapbehoefte_u:.1f} uur slaap + "
            f"{inslaaptijd_min} minuten om in slaap te vallen, tot je wektijd van morgen). Ga niet véél eerder dan normaal naar bed: "
            "1-3 uur voor je gewone bedtijd houdt je klok je juist wakker en val je moeilijk in slaap. "
            "Slaapkamer koel (~18 °C), donker en stil.",
            ZEKER + " (vaste tijden, tweede wind) / " + REDELIJK + " (temperatuur)",
        )
    )
    return sorted(uit, key=lambda a: a.tijd or wek)


# ---------------------------------------------------------------------------
def scenario_later_naar_bed(klok: KlokStand, uren_later: float) -> list[str]:
    nieuw_bed = klok.inslapen + uren_later
    return [
        f"Je gaat om ongeveer {tijd_tekst(nieuw_bed)} naar bed in plaats van {tijd_tekst(klok.inslapen)}.",
        f"Sta morgen toch op rond je gewone tijd ({tijd_tekst(klok.wakker)}), hooguit 1 uur later "
        f"({tijd_tekst(klok.wakker + 1)}). Uitslapen verschuift je klok en maakt de volgende avonden lastiger.",
        "Neem morgen direct na het opstaan fel licht (buiten of daglichtlamp): dat zet je klok terug op schema.",
        "Morgen: als je het nodig hebt een dutje (10-20 min, of ~90 min), uiterlijk 8 uur voor bedtijd. Cafeïne op de gewone tijden, "
        "niet extra laat.",
        "Laat vanavond geen fel licht meer na je gewone bedtijd; dim waar het kan.",
        "Morgenavond weer op de gewone tijd naar bed, niet véél eerder (je klok houdt je dan nog wakker).",
    ]


def scenario_eerder_op(klok: KlokStand, uren_eerder: float, dagen: int = 1) -> list[str]:
    nieuw_wek = klok.wakker - uren_eerder
    temp_min = klok.midslaap + 2.0  # dieptepunt van je lichaamstemperatuur
    regels = [f"Je moet om {tijd_tekst(nieuw_wek)} op in plaats van {tijd_tekst(klok.wakker)}."]
    if nieuw_wek < temp_min:
        regels.append(
            f"Je staat op vóór je biologische ochtend (~{tijd_tekst(temp_min)}). Licht direct bij het opstaan "
            "helpt je wakker te worden, maar verschuift je klok dan juist later. Gebruik daarom tot "
            f"{tijd_tekst(temp_min)} gewoon normaal licht, en zet de daglichtlamp (of ga naar buiten) pas daarna, "
            "20-30 minuten."
        )
    else:
        regels.append(
            "Direct na het opstaan fel licht: daglichtlamp 20-30 minuten, of naar buiten zodra het licht is. "
            "Dit is het belangrijkste."
        )
    regels.append(
        "Je zult de eerste uren minder scherp zijn (je klok zit nog in de nacht): plan het lastigste werk "
        "niet in het eerste uur."
    )
    if dagen <= 1:
        regels.append(
            "De avond ervoor hooguit een uur eerder naar bed; veel eerder lukt meestal niet "
            f"(je klok houdt je dan nog wakker). Dus ongeveer {tijd_tekst(klok.inslapen - min(1.0, uren_eerder))}."
        )
    else:
        per_dag = min(1.0, uren_eerder / max(1, dagen - 1))
        regels.append(
            f"Het gaat om {dagen} dagen: schuif vanaf een paar dagen vooraf elke dag {per_dag * 60:.0f} minuten "
            "eerder op én eerder naar bed, met elke ochtend fel licht en 's avonds gedimd licht."
        )
    return regels
