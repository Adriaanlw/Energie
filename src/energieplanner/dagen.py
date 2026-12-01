"""Dagen met elkaar vergelijken: hoe slaperig was je, en waarmee hangt dat samen?

Slaapschuld
-----------
Wetenschappelijk goed onderbouwd: wie meerdere nachten te kort slaapt, bouwt
een tekort op dat niet met één lange nacht weg is (Van Dongen e.a. 2003;
Banks e.a. 2010). Hier: het tekort ten opzichte van je slaapbehoefte over de
laatste 14 nachten, waarbij recente nachten zwaarder wegen (halveringstijd
~4 nachten). Nachten zonder gegevens tellen niet mee (we weten het niet).

Waarom apart van de KSS-curve? Bij chronisch slaaptekort stijgt de ervaren
slaperigheid maar weinig (mensen wennen eraan en merken het nauwelijks),
terwijl reactietijd en concentratie wel steeds verder achteruitgaan (Van Dongen
e.a. 2003). Het alertheidsmodel voorspelt ervaren slaperigheid; de slaapschuld
laat zien wat je zelf niet goed voelt. Het is geen "bank" die je uur voor uur
kunt terugbetalen: één keer lang uitslapen herstelt prestaties niet volledig
(Banks e.a. 2010; Belenky e.a. 2003; Kitamura e.a. 2016) en verschuift je klok.
Een extra lange nacht telt daarom maar half mee tegen het tekort. Regelmaat en elke nacht genoeg slaap zijn de basis;
de schuld is een signaal om een paar nachten iets eerder naar bed te gaan.

"Readiness"-scores van wearables (Oura, Whoop, Garmin) zijn eigen mengsels van
hartslagvariabiliteit, rusthartslag en slaap en zijn niet onafhankelijk
gevalideerd als maat voor alertheid. Daarom gebruiken we die niet. In plaats
daarvan geven we de verwachte slaperigheid vandaag (het model, dat je
slaapgeschiedenis al meeneemt) naast wat de camera echt meet.

Verbanden
---------
Per dag: gemiddelde gemeten KSS (camera, alleen echte metingen tussen 9 en 18
uur) en mogelijke oorzaken. De samenhang wordt berekend met de
Spearman-rangcorrelatie, pas vanaf 10 dagen met gegevens voor beide. Een
verband is geen bewijs van oorzaak, en met minder dan ~30 dagen is alles
voorlopig. Ontbrekende waarden (horloge niet om) worden overgeslagen, niet als
0 geteld. Was het horloge maar een deel van de dag om (minder dan 12 uur met
hartslagmetingen), dan tellen daglicht, stappen en sport van die dag ook als
onbekend: een halve meting zou je anders onterecht "weinig buiten" geven.
Slaapduur en -tijden blijven dan wel bruikbaar (die komen uit de nacht).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Optional

import numpy as np

from .slaap import Episode, hoofdslaap_per_dag, is_dutje, midden, volledig_gedragen

HALVERINGSTIJD_NACHTEN = 4.0
SCHULD_NACHTEN = 14
MIN_DAGEN_VERBAND = 10


def slaapschuld(episodes: list[Episode], behoefte_u: float, dag: date) -> tuple[Optional[float], int]:
    """(gewogen slaaptekort in uren, aantal gemeten nachten) tot en met de nacht voor `dag`."""
    per_dag = hoofdslaap_per_dag(episodes)
    tekort = 0.0
    gewicht_som = 0.0
    n = 0
    for i in range(SCHULD_NACHTEN):
        d = dag - timedelta(days=i)
        e = per_dag.get(d)
        if e is None or e.aangevuld:
            continue
        # Dutjes op de dag ervoor tellen mee.
        dutjes = sum(x.duur_u for x in episodes if is_dutje(x) and midden(x).date() == d - timedelta(days=1))
        g = 0.5 ** (i / HALVERINGSTIJD_NACHTEN)
        verschil = behoefte_u - e.duur_u - dutjes
        # Een lange nacht compenseert maar gedeeltelijk (Banks 2010; Kitamura 2016).
        tekort += g * (verschil if verschil > 0 else 0.5 * verschil)
        gewicht_som += g
        n += 1
    if n == 0:
        return None, 0
    # Weergave als "tekort over een week": gewogen gemiddeld tekort per nacht x 7.
    # Zo is het getal vergelijkbaar, ongeacht hoeveel nachten er gemeten zijn.
    gemiddeld_per_nacht = tekort / gewicht_som
    return max(0.0, gemiddeld_per_nacht * 7), n


def herstel_advies(schuld_u: Optional[float]) -> str:
    if schuld_u is None:
        return "Nog geen slaapgegevens om je slaapschuld te berekenen."
    if schuld_u <= 1.0:
        return "Je slaapschuld is klein. Houd je ritme vast."
    nachten = math.ceil(schuld_u / 0.75)
    return (
        f"Slaapschuld ongeveer {schuld_u:.1f} uur. Inhalen: ga de komende {nachten} nachten 30-60 minuten "
        "eerder naar bed en sta op je gewone tijd op. Lang uitslapen verschuift je klok (en maakt de "
        "volgende avond lastiger); een dutje (10-20 min, of ~90 min, uiterlijk 8 uur voor bedtijd) kan wel."
    )


@dataclass
class DagRij:
    datum: date
    slaap_u: Optional[float]
    inslapen: Optional[datetime]
    wakker: Optional[datetime]
    schuld_u: Optional[float]
    daglicht_min: Optional[float]
    sport_min: Optional[float]
    stappen: Optional[float]
    kss_gemeten: Optional[float]
    meetminuten: float
    draaguren: Optional[float] = None
    pvt_missers: Optional[float] = None  # gemiddeld aantal missers in de reactietest die dag


def kss_per_dag(metingen: list[tuple[datetime, float]], van_uur: int = 9, tot_uur: int = 18) -> dict[date, tuple[float, float]]:
    """(gemiddelde KSS, minuten meting) per dag, alleen overdag."""
    bakken: dict[date, list[float]] = {}
    for t, k in metingen:
        if van_uur <= t.hour < tot_uur:
            bakken.setdefault(t.date(), []).append(k)
    # metingen zijn elke 10 s: 6 per minuut
    return {d: (mean(v), len(v) / 6) for d, v in bakken.items() if len(v) >= 6 * 30}


def dagoverzicht(
    episodes: list[Episode],
    totalen: dict[str, dict[date, float]],
    metingen: list[tuple[datetime, float]],
    behoefte_u: float,
    tot: date,
    dagen: int = 28,
) -> list[DagRij]:
    per_dag = hoofdslaap_per_dag(episodes)
    kss = kss_per_dag(metingen)
    rijen = []
    for i in range(dagen - 1, -1, -1):
        d = tot - timedelta(days=i)
        e = per_dag.get(d)
        gemeten = e is not None and not e.aangevuld
        schuld, _ = slaapschuld(episodes, behoefte_u, d)
        k = kss.get(d)

        def horloge(soort: str, dag: date) -> Optional[float]:
            # Halve dag gedragen = te weinig daglicht/stappen gemeten: dan onbekend.
            if volledig_gedragen(totalen, dag) is False:
                return None
            return totalen.get(soort, {}).get(dag)

        rijen.append(
            DagRij(
                d,
                e.duur_u if gemeten else None,
                e.start if gemeten else None,
                e.eind if gemeten else None,
                schuld,
                horloge("daglicht", d),
                horloge("sport", d - timedelta(days=1)),  # sport gisteren -> vandaag
                horloge("stappen", d - timedelta(days=1)),
                k[0] if k else None,
                k[1] if k else 0.0,
                totalen.get("draaguren", {}).get(d),
            )
        )
    return rijen


def _spearman(x: list[float], y: list[float]) -> float:
    rx = np.argsort(np.argsort(x)).astype(float)
    ry = np.argsort(np.argsort(y)).astype(float)
    if np.std(rx) == 0 or np.std(ry) == 0:
        return 0.0
    return float(np.corrcoef(rx, ry)[0, 1])


@dataclass(frozen=True)
class Verband:
    factor: str
    rho: float
    n: int

    @property
    def sterkte(self) -> str:
        a = abs(self.rho)
        return "geen" if a < 0.2 else "zwak" if a < 0.4 else "matig" if a < 0.6 else "sterk"

    @property
    def zin(self) -> str:
        if self.sterkte == "geen":
            return f"{self.factor}: geen duidelijk verband (n={self.n})"
        richting = "slaperiger" if self.rho > 0 else "alerter"
        return f"{self.factor}: meer = {richting} ({self.sterkte}, rho={self.rho:+.2f}, n={self.n})"


FACTOREN = {
    "slaapduur vannacht": lambda r: r.slaap_u,
    "slaapschuld": lambda r: r.schuld_u,
    "inslaaptijd": lambda r: None if r.inslapen is None else (r.inslapen.hour + r.inslapen.minute / 60 + 12) % 24,
    "daglicht": lambda r: r.daglicht_min,
    "sport gisteren": lambda r: r.sport_min,
    "stappen gisteren": lambda r: r.stappen,
}


def verbanden(rijen: list[DagRij]) -> list[Verband]:
    uit = []
    for naam, f in FACTOREN.items():
        paren = [(f(r), r.kss_gemeten) for r in rijen if f(r) is not None and r.kss_gemeten is not None]
        if len(paren) >= MIN_DAGEN_VERBAND:
            uit.append(Verband(naam, _spearman([a for a, _ in paren], [b for _, b in paren]), len(paren)))
    return sorted(uit, key=lambda v: -abs(v.rho))


def beste_slaapduur(rijen: list[DagRij]) -> Optional[tuple[float, int]]:
    """Slaapduur (halve uren) waarna je de dag erna het alertst was, als er genoeg dagen zijn."""
    bakken: dict[float, list[float]] = {}
    for r in rijen:
        if r.slaap_u is not None and r.kss_gemeten is not None:
            bakken.setdefault(round(r.slaap_u * 2) / 2, []).append(r.kss_gemeten)
    kandidaten = [(mean(v), b, len(v)) for b, v in bakken.items() if len(v) >= 4]
    if len(kandidaten) < 3:
        return None
    _, beste, n = min(kandidaten)
    return beste, n
