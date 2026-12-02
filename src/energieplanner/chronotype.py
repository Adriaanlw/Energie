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


# ---------------------------------------------------------------------------
# Verkorte vragenlijst (rMEQ; Adan & Almirall 1991, gebaseerd op Horne & Östberg 1976).
# Vertaling door dit programma; niet de officieel gevalideerde Nederlandse versie.
RMEQ_VRAGEN = [
    (
        "Hoe laat zou je opstaan als je je dag helemaal vrij kon indelen?",
        [("05:00-06:30", 5), ("06:30-07:45", 4), ("07:45-09:45", 3), ("09:45-11:00", 2), ("11:00-12:00", 1)],
    ),
    (
        "Hoe moe voel je je in het eerste half uur na het opstaan?",
        [("Heel moe", 1), ("Tamelijk moe", 2), ("Tamelijk fris", 3), ("Heel fris", 4)],
    ),
    (
        "Hoe laat in de avond word je moe en heb je behoefte aan slaap?",
        [("20:00-21:00", 5), ("21:00-22:15", 4), ("22:15-00:45", 3), ("00:45-02:00", 2), ("02:00-03:00", 1)],
    ),
    (
        "Op welk moment van de dag voel je je meestal op je best?",
        [("05:00-08:00", 5), ("08:00-10:00", 4), ("10:00-17:00", 3), ("17:00-22:00", 2), ("22:00-05:00", 1)],
    ),
    (
        "Wat voor type ben je, denk je?",
        [("Duidelijk een ochtendmens", 6), ("Eerder ochtend dan avond", 4), ("Eerder avond dan ochtend", 2),
         ("Duidelijk een avondmens", 0)],
    ),
]


def rmeq_uitslag(antwoorden: list[int]) -> tuple[int, str]:
    """Antwoorden = gekozen optie per vraag (index). Geeft (score 4-25, categorie)."""
    if len(antwoorden) != len(RMEQ_VRAGEN):
        raise ValueError("beantwoord alle vijf de vragen")
    score = sum(RMEQ_VRAGEN[i][1][a][1] for i, a in enumerate(antwoorden))
    if score <= 7:
        cat = "uitgesproken avondmens"
    elif score <= 11:
        cat = "gematigd avondmens"
    elif score <= 17:
        cat = "neutraal type"
    elif score <= 21:
        cat = "gematigd ochtendmens"
    else:
        cat = "uitgesproken ochtendmens"
    return score, cat


# ---------------------------------------------------------------------------
# Volledige vragenlijst (MEQ; Horne & Östberg 1976, 19 vragen, score 16-86), in de
# zelftestversie van het Center for Environmental Therapeutics. De vijf rMEQ-vragen
# zitten erin (vraag 1, 7, 10, 18 en 19), dus de korte score volgt er vanzelf uit.
# Vertaling door dit programma; niet de officieel gevalideerde Nederlandse versie.
MEQ_VRAGEN = [
    ("Hoe laat zou je opstaan als je je dag helemaal vrij kon indelen?",
     [("05:00-06:30", 5), ("06:30-07:45", 4), ("07:45-09:45", 3), ("09:45-11:00", 2), ("11:00-12:00", 1)]),
    ("Hoe laat zou je naar bed gaan als je je avond helemaal vrij kon indelen?",
     [("20:00-21:00", 5), ("21:00-22:15", 4), ("22:15-00:30", 3), ("00:30-01:45", 2), ("01:45-03:00", 1)]),
    ("Als je 's ochtends op een vaste tijd op moet: hoe afhankelijk ben je dan van een wekker?",
     [("Helemaal niet", 4), ("Een beetje", 3), ("Tamelijk", 2), ("Heel erg", 1)]),
    ("Hoe makkelijk vind je het om 's ochtends op te staan (als je niet onverwacht wordt gewekt)?",
     [("Heel moeilijk", 1), ("Tamelijk moeilijk", 2), ("Tamelijk makkelijk", 3), ("Heel makkelijk", 4)]),
    ("Hoe alert voel je je in het eerste half uur na het wakker worden?",
     [("Helemaal niet alert", 1), ("Een beetje alert", 2), ("Tamelijk alert", 3), ("Heel alert", 4)]),
    ("Hoeveel trek heb je in het eerste half uur na het wakker worden?",
     [("Helemaal geen trek", 1), ("Een beetje trek", 2), ("Tamelijk veel trek", 3), ("Heel veel trek", 4)]),
    ("Hoe voel je je in het eerste half uur na het wakker worden?",
     [("Heel moe", 1), ("Tamelijk moe", 2), ("Tamelijk fris", 3), ("Heel fris", 4)]),
    ("Als je de volgende dag niets hebt: hoe laat ga je dan naar bed, vergeleken met normaal?",
     [("Zelden of nooit later", 4), ("Minder dan 1 uur later", 3), ("1 tot 2 uur later", 2),
      ("Meer dan 2 uur later", 1)]),
    ("Je gaat sporten. Een vriend stelt voor: twee keer per week een uur, van 07:00 tot 08:00. "
     "Alleen lettend op je eigen biologische klok: hoe zou dat gaan?",
     [("Ik zou in goede vorm zijn", 4), ("Redelijke vorm", 3), ("Ik zou het moeilijk vinden", 2),
      ("Ik zou het heel moeilijk vinden", 1)]),
    ("Hoe laat in de avond word je moe en heb je behoefte aan slaap?",
     [("20:00-21:00", 5), ("21:00-22:15", 4), ("22:15-00:45", 3), ("00:45-02:00", 2), ("02:00-03:00", 1)]),
    ("Je wilt op je best zijn voor een toets van twee uur die geestelijk zwaar is. Je mag je dag "
     "helemaal vrij indelen. Welk tijdstip kies je?",
     [("08:00-10:00", 6), ("11:00-13:00", 4), ("15:00-17:00", 2), ("19:00-21:00", 0)]),
    ("Als je om 23:00 naar bed zou gaan: hoe moe zou je dan zijn?",
     [("Helemaal niet moe", 0), ("Een beetje moe", 2), ("Tamelijk moe", 3), ("Heel moe", 5)]),
    ("Je bent een keer een paar uur later dan normaal naar bed gegaan, maar je hoeft de volgende "
     "ochtend niet op een vaste tijd op. Wat gebeurt er waarschijnlijk?",
     [("Ik word op mijn gewone tijd wakker en slaap niet meer in", 4),
      ("Ik word op mijn gewone tijd wakker en doezel daarna nog wat", 3),
      ("Ik word op mijn gewone tijd wakker en val weer in slaap", 2),
      ("Ik word pas later dan normaal wakker", 1)]),
    ("Je moet een nacht van 04:00 tot 06:00 wakker blijven voor een nachtwacht. De dag erna heb je "
     "niets. Wat past het best bij je?",
     [("Ik ga pas na de nachtwacht naar bed", 1), ("Ik doe ervoor een dutje en slaap erna", 2),
      ("Ik slaap ervoor goed en doe erna een dutje", 3), ("Ik slaap alleen ervoor", 4)]),
    ("Je moet twee uur zwaar lichamelijk werk doen. Je mag je dag helemaal vrij indelen. "
     "Welk tijdstip kies je?",
     [("08:00-10:00", 4), ("11:00-13:00", 3), ("15:00-17:00", 2), ("19:00-21:00", 1)]),
    ("Je gaat sporten. Een vriend stelt voor: twee keer per week een uur, van 22:00 tot 23:00. "
     "Alleen lettend op je eigen biologische klok: hoe zou dat gaan?",
     [("Ik zou in goede vorm zijn", 1), ("Redelijke vorm", 2), ("Ik zou het moeilijk vinden", 3),
      ("Ik zou het heel moeilijk vinden", 4)]),
    ("Stel dat je je werktijden zelf mag kiezen: vijf uur per dag (met pauzes), interessant werk, "
     "betaald naar resultaat. Hoe laat begin je?",
     [("Tussen 04:00 en 08:00", 5), ("Tussen 08:00 en 09:00", 4), ("Tussen 09:00 en 14:00", 3),
      ("Tussen 14:00 en 17:00", 2), ("Tussen 17:00 en 04:00", 1)]),
    ("Op welk moment van de dag voel je je meestal op je best?",
     [("05:00-08:00", 5), ("08:00-10:00", 4), ("10:00-17:00", 3), ("17:00-22:00", 2), ("22:00-05:00", 1)]),
    ("Je hoort weleens van 'ochtendmensen' en 'avondmensen'. Wat ben jij?",
     [("Duidelijk een ochtendmens", 6), ("Eerder ochtend dan avond", 4), ("Eerder avond dan ochtend", 2),
      ("Duidelijk een avondmens", 0)]),
]
MEQ_IN_RMEQ = [0, 6, 9, 17, 18]  # welke MEQ-vragen samen de rMEQ vormen


def meq_uitslag(antwoorden: list[int]) -> tuple[int, str]:
    """Antwoorden = gekozen optie per vraag (index). Geeft (score 16-86, categorie)."""
    if len(antwoorden) != len(MEQ_VRAGEN):
        raise ValueError("beantwoord alle 19 de vragen")
    score = sum(MEQ_VRAGEN[i][1][a][1] for i, a in enumerate(antwoorden))
    if score <= 30:
        cat = "uitgesproken avondmens"
    elif score <= 41:
        cat = "gematigd avondmens"
    elif score <= 58:
        cat = "neutraal type"
    elif score <= 69:
        cat = "gematigd ochtendmens"
    else:
        cat = "uitgesproken ochtendmens"
    return score, cat


def chronotype_samenvatting(
    ct: Optional[Chronotype], vragenlijst: Optional[dict], fase_correctie_u: float = 0.0
) -> list[str]:
    """Wat de verschillende bronnen over je chronotype zeggen, eerlijk naast elkaar."""
    regels = []
    if ct is not None:
        regels.append(f"Slaap (MCTQ): {ct.categorie_5}, midden van je slaap op vrije dagen {tijd_tekst(ct.msfsc)} "
                      f"– {ct.betrouwbaarheid}.")
    else:
        regels.append("Slaap (MCTQ): nog niet te bepalen (er zijn vrije dagen zonder wekker nodig).")
    if vragenlijst and "score" in vragenlijst and vragenlijst.get("soort") == "meq":
        regels.append(f"Vragenlijst (MEQ, volledig): {vragenlijst['categorie']} (score {vragenlijst['score']} "
                      f"van 86).")
    elif vragenlijst and "score" in vragenlijst:
        regels.append(f"Vragenlijst (korte versie): {vragenlijst['categorie']} (score {vragenlijst['score']} "
                      f"van 25). Vul de volledige vragenlijst in voor een nauwkeuriger uitslag.")
    else:
        regels.append("Vragenlijst (MEQ): nog niet ingevuld (dashboard > Chronotype, 19 vragen, ±5 minuten).")
    if abs(fase_correctie_u) >= 0.25:
        richting = "later" if fase_correctie_u > 0 else "eerder"
        regels.append(f"Metingen (camera en eigen inschatting): je klok loopt ~{abs(fase_correctie_u) * 60:.0f} min "
                      f"{richting} dan je slaaptijden doen vermoeden.")
    return regels
