"""De voorspelling voor één dag: curve, piek, dip, fasen en 'hoe lang nog'."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, tzinfo
from typing import Optional

import numpy as np

from .chronotype import KlokStand, schat_klokstand
from .model import STAP, Curve, Kalibratie, Parameters, kss_niveau, simuleer
from .slaap import Episode, hoofdslaap_per_dag, vul_ontbrekende_nachten

GESCHIEDENIS_DAGEN = 14
INERTIE_GRENS = -1.5  # W boven deze waarde: slaapinertie grotendeels voorbij
PIEK_MARGE = timedelta(minutes=45)
MIN_FASE = timedelta(minutes=20)


@dataclass(frozen=True)
class Fase:
    naam: str
    van: datetime
    tot: datetime
    uitleg: str


@dataclass
class Dagvoorspelling:
    datum: date
    wakker: datetime
    bedtijd: datetime
    curve: Curve
    klok: KlokStand
    fasen: list[Fase]
    piek: Optional[datetime]
    dip: Optional[datetime]
    tweede_piek: Optional[datetime]
    wmz: tuple[datetime, datetime]
    band_curves: list[Curve] = field(default_factory=list)  # klok sigma eerder / later
    doorwaken: Optional[Curve] = None  # als je na je bedtijd toch wakker blijft
    wektijd_geschat: bool = False
    inertie_eind: Optional[datetime] = None

    def fase_op(self, t: datetime) -> Optional[Fase]:
        for f in self.fasen:
            if f.van <= t < f.tot:
                return f
        return None


UITLEG = {
    "slaapinertie": "Net wakker: je brein start nog op. Geen belangrijke beslissingen; licht en beweging helpen.",
    "opstarten": "Je alertheid stijgt. Goed voor plannen en lichtere taken.",
    "ochtendpiek": "Beste moment voor diep, geconcentreerd werk.",
    "na de piek": "Nog goed alert, maar over het hoogtepunt heen.",
    "middagdip": "Natuurlijke dip. Routinewerk, overleg, wandelen, of een dutje als je wilt (10-20 min of ~90 min, uiterlijk 8 uur voor bedtijd).",
    "herstel": "Alertheid komt weer op.",
    "tweede piek": "Tweede goede periode, vaak prettig voor creatief of sociaal werk.",
    "tweede adem": "Je 'tweede adem': je klok houdt je juist wakker, dus in slaap vallen lukt nu slecht. Ga niet te vroeg naar bed.",
    "avond": "Melatonine stijgt, slaapdruk wint. Licht dimmen, afbouwen.",
    "slaaptijd": "Je biologische nacht.",
}


def _lokale_tijd(d: date, uren: float, tz: tzinfo) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz) + timedelta(hours=uren)


def _extremen(waarden: np.ndarray, soort: str) -> list[int]:
    """Indexen van lokale maxima ('max') of minima ('min') van een gladde curve."""
    d = np.sign(np.diff(waarden))
    # vlakke stukken overnemen van de vorige richting
    for i in range(1, len(d)):
        if d[i] == 0:
            d[i] = d[i - 1]
    wissel = np.diff(d)
    if soort == "max":
        return [i + 1 for i in np.where(wissel < 0)[0]]
    return [i + 1 for i in np.where(wissel > 0)[0]]


BLIJF_STAPPEN = 6  # 30 minuten: een kort dipje boven de drempel telt niet


def _kruising(
    curve: Curve, van: datetime, tot: datetime, drempel: float, correctie=None
) -> Optional[datetime]:
    """Eerste moment na `van` waarop de KSS boven `drempel` komt en daar minstens 30 min blijft.

    `correctie(uren_na_van)` telt eventueel een (uitdovende) live correctie op.
    """
    i0, i1 = curve.index(van), curve.index(tot)
    t0 = van.timestamp()

    def k(i: int) -> float:
        extra = correctie((curve.tijden[i].timestamp() - t0) / 3600) if correctie else 0.0
        return curve.kss[i] + extra

    for i in range(i0, i1 + 1):
        if not curve.wakker[i] or k(i) < drempel:
            continue
        eind = min(i1, i + BLIJF_STAPPEN)
        if all(k(j) >= drempel for j in range(i, eind + 1)):
            return curve.tijden[i]
    return None


def voorspel_dag(
    episodes: list[Episode],
    dag: date,
    tz: tzinfo,
    params: Parameters = Parameters(),
    kalibratie: Optional[Kalibratie] = None,
    bedtijd_uren: Optional[float] = None,
    met_banden: bool = True,
) -> Dagvoorspelling:
    """Voorspelling voor `dag`. `bedtijd_uren` overschrijft je gewone bedtijd."""
    geschiedenis = [e for e in episodes if e.start.astimezone(tz).date() < dag]
    klok = schat_klokstand(geschiedenis or episodes)

    # Wektijd vandaag: gemeten, of anders je gewoonte.
    vandaag = hoofdslaap_per_dag(episodes).get(dag)
    if vandaag is not None and not vandaag.aangevuld:
        wakker = vandaag.eind.astimezone(tz)
        geschat = False
    else:
        wakker = _lokale_tijd(dag, klok.wakker, tz)
        geschat = True
    bed_uren = klok.inslapen if bedtijd_uren is None else bedtijd_uren
    bedtijd = _lokale_tijd(dag + timedelta(days=1), bed_uren, tz)
    if bedtijd <= wakker + timedelta(hours=8):
        bedtijd = wakker + timedelta(hours=16)

    # Slaapgeschiedenis met gaten opgevuld, plus de slaap van vannacht en komende nacht.
    van = _lokale_tijd(dag - timedelta(days=GESCHIEDENIS_DAGEN), 12, tz)
    gevuld = vul_ontbrekende_nachten(
        [e for e in episodes if e.eind <= wakker],
        dag - timedelta(days=GESCHIEDENIS_DAGEN - 1),
        dag - timedelta(days=1),
        tz,
        (klok.inslapen, klok.wakker),
    )
    nacht = timedelta(hours=klok.wakker - klok.inslapen)
    if geschat:
        gevuld.append(Episode(wakker - nacht, wakker, aangevuld=True))
    # Dutjes overdag tellen mee (ze verlagen de slaapdruk).
    gevuld += [e for e in episodes if e.start >= wakker and e.eind <= bedtijd]
    gevuld.append(Episode(bedtijd, bedtijd + nacht, aangevuld=True))
    gevuld.sort(key=lambda e: e.start)

    correctie = kalibratie.fase_correctie_u if kalibratie else 0.0
    if kalibratie is not None and kalibratie.dip_amplitude is not None and params.dip_amplitude:
        params = replace(params, dip_amplitude=kalibratie.dip_amplitude)
    p = params.voor_midslaap(klok.midslaap, correctie)
    tot = bedtijd + timedelta(hours=2)
    curve = simuleer(gevuld, van, tot, tz, p, kalibratie)

    # Banden: dezelfde dag met de klok sigma eerder/later.
    banden_curves = (
        [
            simuleer(gevuld, van, tot, tz, params.voor_midslaap(klok.midslaap, correctie + d), kalibratie)
            for d in (-klok.onzekerheid_u, klok.onzekerheid_u)
        ]
        if met_banden
        else []
    )

    # --- Herkenningspunten binnen de wakkere periode ---
    i_wakker, i_bed = curve.index(wakker), curve.index(bedtijd)
    inertie_eind = wakker
    for i in range(i_wakker, i_bed):
        if curve.w[i] > INERTIE_GRENS:
            inertie_eind = curve.tijden[i]
            break
    i_start = curve.index(inertie_eind)
    alert = curve.alertheid[i_start:i_bed]
    maxima = [curve.tijden[i_start + i] for i in _extremen(alert, "max")]
    minima = [curve.tijden[i_start + i] for i in _extremen(alert, "min")]
    if not maxima:
        maxima = [curve.tijden[i_start + int(np.argmax(alert))]] if len(alert) else []

    piek = maxima[0] if maxima else None
    dip = next((m for m in minima if piek and m > piek), None)
    tweede = next((m for m in maxima if dip and m > dip), None)
    # De wake maintenance zone hoort bij je klok (1-3 uur voor je GEWONE inslaaptijd),
    # niet bij een geplande of afwijkende bedtijd (Strogatz 1987; Lavie 1986).
    klok_bed = _lokale_tijd(dag + timedelta(days=1), klok.inslapen + correctie, tz)
    wmz = (klok_bed - timedelta(hours=3), klok_bed - timedelta(hours=1))

    # --- Fasen ---
    grenzen: list[tuple[str, datetime, datetime]] = [("slaapinertie", wakker, inertie_eind)]
    if piek:
        grenzen.append(("opstarten", inertie_eind, piek - PIEK_MARGE))
        grenzen.append(("ochtendpiek" if dip else "piek", piek - PIEK_MARGE, piek + PIEK_MARGE))
    if dip:
        grenzen.append(("na de piek", piek + PIEK_MARGE, dip - PIEK_MARGE))
        grenzen.append(("middagdip", dip - PIEK_MARGE, dip + PIEK_MARGE))
        if tweede:
            grenzen.append(("herstel", dip + PIEK_MARGE, tweede - PIEK_MARGE))
            grenzen.append(("tweede piek", tweede - PIEK_MARGE, wmz[0]))
        else:
            grenzen.append(("herstel", dip + PIEK_MARGE, wmz[0]))
    elif piek:
        grenzen.append(("na de piek", piek + PIEK_MARGE, wmz[0]))
    grenzen.append(("tweede adem", wmz[0], min(wmz[1], bedtijd)))
    grenzen.append(("avond", wmz[1], bedtijd))
    grenzen.append(("slaaptijd", bedtijd, tot))

    fasen: list[Fase] = []
    vorige_eind = wakker
    for naam, a, b in grenzen:
        if naam != "slaaptijd":
            b = min(b, bedtijd)  # geen dagfasen na je bedtijd
        else:
            a = bedtijd
        a = max(a, vorige_eind)
        if b - a < MIN_FASE and naam != "slaaptijd":
            continue  # te kort om iets mee te doen; wordt opgenomen in de vorige/volgende fase
        uitleg = UITLEG["ochtendpiek"] if naam == "piek" else UITLEG[naam]
        if fasen and fasen[-1].tot < a:
            vorige = fasen[-1]
            fasen[-1] = Fase(vorige.naam, vorige.van, a, vorige.uitleg)  # gat dichten
        fasen.append(Fase(naam, a, b, uitleg))
        vorige_eind = b

    voorspelling = Dagvoorspelling(
        datum=dag,
        wakker=wakker,
        bedtijd=bedtijd,
        curve=curve,
        klok=klok,
        fasen=fasen,
        piek=piek,
        dip=dip,
        tweede_piek=tweede,
        wmz=wmz,
        wektijd_geschat=geschat,
    )
    voorspelling.band_curves = banden_curves
    if met_banden:
        # Ben je na je bedtijd nog op, dan heb je niet geslapen: aparte curve zonder die nacht.
        zonder_nacht = [e for e in gevuld if e.start < bedtijd]
        voorspelling.doorwaken = simuleer(zonder_nacht, van, bedtijd + timedelta(hours=10), tz, p, kalibratie)
    voorspelling.inertie_eind = inertie_eind
    return voorspelling


@dataclass(frozen=True)
class Nu:
    tijd: datetime
    kss: float
    niveau: str
    fase: Optional[Fase]
    fase_resterend: Optional[timedelta]
    alert_tot: Optional[tuple[datetime, datetime, datetime]]  # (verwacht, vroegst, laatst)
    slaperig_vanaf: Optional[tuple[datetime, datetime, datetime]]
    correctie: float = 0.0  # live correctie uit de camera (KSS-punten)
    alert_vanaf: Optional[datetime] = None


def _band(
    curves_tijden: list[Optional[datetime]], na: datetime, bedtijd: datetime
) -> Optional[tuple[datetime, datetime, datetime]]:
    """(verwacht, vroegst, laatst). Een band die de drempel niet haalt, telt als 'pas na bedtijd'."""
    verwacht = curves_tijden[0]
    if verwacht is None or verwacht < na:
        return None
    rest = [max(t, na) if t is not None else bedtijd for t in curves_tijden]
    return verwacht, min(rest), max(rest)


def analyse_nu(v: Dagvoorspelling, nu: datetime, live_correctie: float = 0.0) -> Nu:
    """Waar sta je nu, en hoe lang duurt het nog? `live_correctie` (KSS) komt uit de camera."""
    curve = v.doorwaken if (v.doorwaken is not None and nu > v.bedtijd) else v.curve
    kss = float(np.clip(curve.kss_op(nu) + live_correctie, 1, 9))
    fase = v.fase_op(nu)
    resterend = fase.tot - nu if fase else None

    if live_correctie:
        # Live-afwijking dooft in ~2 uur uit; daarna geldt weer het model.
        def uitdovend(uren: float) -> float:
            return live_correctie * float(np.exp(-uren / 2.0))

        vanaf_live = max(nu, v.inertie_eind or nu)

        def kruis(drempel):
            basis = _kruising(v.curve, vanaf_live, v.bedtijd, drempel, uitdovend)
            if basis is None:
                return None
            breedte = timedelta(hours=v.klok.onzekerheid_u)
            return basis, max(nu, basis - breedte), min(v.bedtijd, basis + breedte)

        alert_tot, slaperig = kruis(5.0), kruis(7.0)
    else:
        vanaf = max(nu, v.inertie_eind or nu)

        def band(drempel):
            tijden = [_kruising(c, vanaf, v.bedtijd, drempel) for c in [v.curve] + v.band_curves]
            return _band(tijden, nu, v.bedtijd)

        alert_tot, slaperig = band(5.0), band(7.0)

    alert_vanaf = None
    if kss >= 5.0 and v.inertie_eind and nu < v.inertie_eind + timedelta(hours=1):
        i0, i1 = v.curve.index(nu), v.curve.index(v.bedtijd)
        for i in range(i0, i1 + 1):
            if v.curve.kss[i] + live_correctie < 5.0:
                alert_vanaf = v.curve.tijden[i]
                break
    return Nu(nu, kss, kss_niveau(kss), fase, resterend, alert_tot, slaperig, live_correctie, alert_vanaf)


def actieve_dag(nu: datetime, wakker_vandaag: datetime) -> date:
    """Welke dag 'nu' is: voor je wektijd van vandaag hoort het nog bij gisteren (na middernacht op)."""
    return nu.date() if nu >= wakker_vandaag else nu.date() - timedelta(days=1)


__all__ = ["Dagvoorspelling", "Fase", "Nu", "analyse_nu", "voorspel_dag", "STAP"]
