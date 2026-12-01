"""Slaapgegevens inlezen.

Ondersteunde bronnen (automatisch herkend):
  * Apple Gezondheid-export (`export.xml` uit "Exporteer alle gezondheidsgegevens")
  * Health Auto Export (JSON of CSV)
  * Een eigen eenvoudig CSV-bestand met de kolommen `start,eind`
    (bijvoorbeeld `2026-11-30 23:15,2026-12-01 07:05`)

Een map mag ook: dan worden alle herkenbare bestanden erin gelezen.
Tijden zonder tijdzone gelden als lokale tijd.
"""

from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from statistics import median
from typing import Iterable, Optional

# Apple's slaapfasen die "slapen" betekenen (dus niet "in bed" of "wakker").
_SLAAP_WAARDEN = ("asleep", "core", "deep", "rem", "unspecified")
_NIET_SLAAP = ("inbed", "in bed", "awake", "wakker")

SAMENVOEG_GAT = timedelta(minutes=45)  # korte wakkere momenten binnen één nacht
MIN_EPISODE = timedelta(minutes=20)
MIN_HOOFDSLAAP_U = 3.0  # korter = dutje, telt niet als nachtslaap
WEKDAG_VERSCHUIVING_U = 9.0  # midden van de slaap + 9 uur bepaalt bij welke dag hij hoort


@dataclass(frozen=True)
class Episode:
    start: datetime
    eind: datetime
    aangevuld: bool = False  # True = geschat omdat gegevens ontbraken

    @property
    def duur_u(self) -> float:
        # Echte verstreken tijd, ook in de nacht van de zomer-/wintertijdwissel.
        return (self.eind.timestamp() - self.start.timestamp()) / 3600


# ---------------------------------------------------------------------------
# Datum/tijd lezen
_FORMATEN = (
    "%Y-%m-%d %H:%M:%S %z",
    "%Y-%m-%d %H:%M %z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%d-%m-%Y %H:%M",
    "%d-%m-%Y %H:%M:%S",
)


def lees_tijd(tekst: str, tz: tzinfo) -> Optional[datetime]:
    tekst = (tekst or "").strip()
    if not tekst:
        return None
    tekst = re.sub(r"Z$", "+0000", tekst)
    tekst = re.sub(r"([+-]\d{2}):(\d{2})$", r"\1\2", tekst)
    for fmt in _FORMATEN:
        try:
            t = datetime.strptime(tekst, fmt)
        except ValueError:
            continue
        return t.replace(tzinfo=tz) if t.tzinfo is None else t.astimezone(tz)
    return None


def _is_slaap(waarde: str) -> bool:
    w = (waarde or "").lower().replace("hkcategoryvaluesleepanalysis", "")
    if any(n in w for n in _NIET_SLAAP):
        return False
    return any(s in w for s in _SLAAP_WAARDEN) or w == ""


# ---------------------------------------------------------------------------
# Bronnen
def _apple_xml(pad: Path, tz: tzinfo) -> tuple[list[Episode], list[Episode]]:
    """(slaap, in bed). Leest streamend: export.xml kan honderden MB zijn."""
    slaap, bed = [], []
    for _, el in ET.iterparse(pad, events=("end",)):
        if el.tag == "Record" and el.get("type") == "HKCategoryTypeIdentifierSleepAnalysis":
            s, e = lees_tijd(el.get("startDate", ""), tz), lees_tijd(el.get("endDate", ""), tz)
            if s and e and e > s:
                waarde = el.get("value", "")
                if "InBed" in waarde:
                    bed.append(Episode(s, e))
                elif _is_slaap(waarde):
                    slaap.append(Episode(s, e))
        el.clear()
    return slaap, bed


def _json_records(obj) -> Iterable[dict]:
    """Zoekt in Health Auto Export-JSON alle records van slaapmetingen."""
    if isinstance(obj, dict):
        naam = str(obj.get("name", "")).lower()
        if "sleep" in naam and isinstance(obj.get("data"), list):
            for r in obj["data"]:
                if isinstance(r, dict):
                    yield r
            return
        for v in obj.values():
            yield from _json_records(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _json_records(v)


def _uit_record(r: dict, tz: tzinfo) -> tuple[Optional[Episode], Optional[Episode]]:
    def get(*namen):
        for n in namen:
            for k, v in r.items():
                if k.lower() == n.lower() and isinstance(v, str):
                    t = lees_tijd(v, tz)
                    if t:
                        return t
        return None

    slaap = bed = None
    s, e = get("sleepStart", "asleepStart"), get("sleepEnd", "asleepEnd")
    if s and e and e > s:
        slaap = Episode(s, e)
    bs, be = get("inBedStart"), get("inBedEnd")
    if bs and be and be > bs:
        bed = Episode(bs, be)
    if slaap is None:
        s, e = get("startDate", "start", "date"), get("endDate", "end")
        waarde = str(r.get("value", r.get("stage", "")))
        if s and e and e > s:
            if "bed" in waarde.lower():
                bed = Episode(s, e)
            elif _is_slaap(waarde):
                slaap = Episode(s, e)
    return slaap, bed


def _json(pad: Path, tz: tzinfo) -> tuple[list[Episode], list[Episode]]:
    slaap, bed = [], []
    for r in _json_records(json.loads(pad.read_text(encoding="utf-8"))):
        s, b = _uit_record(r, tz)
        if s:
            slaap.append(s)
        if b:
            bed.append(b)
    return slaap, bed


def _csv(pad: Path, tz: tzinfo) -> tuple[list[Episode], list[Episode]]:
    tekst = pad.read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(tekst[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rijen = list(csv.DictReader(tekst.splitlines(), dialect=dialect))
    if not rijen:
        return [], []
    kolommen = {k.lower().strip(): k for k in rijen[0].keys() if k}

    def kolom(*opties):
        for o in opties:
            if o in kolommen:
                return kolommen[o]
        return None

    start = kolom("sleep start", "sleepstart", "start", "begin", "start date", "startdate", "slaap start")
    eind = kolom("sleep end", "sleepend", "eind", "einde", "end", "end date", "enddate", "slaap eind")
    waarde = kolom("value", "stage", "sleep stage")
    if not start or not eind:
        return [], []
    slaap, bed = [], []
    for r in rijen:
        s, e = lees_tijd(r.get(start, ""), tz), lees_tijd(r.get(eind, ""), tz)
        if not (s and e and e > s):
            continue
        w = r.get(waarde, "") if waarde else ""
        if "bed" in w.lower():
            bed.append(Episode(s, e))
        elif _is_slaap(w):
            slaap.append(Episode(s, e))
    return slaap, bed


RECENT_DAGEN = 70  # genoeg voor chronotype (8 weken) en slaapschuld; oudere exports overslaan


def _bestanden(pad: Path) -> list[Path]:
    """Alle bestanden in een map (of het bestand zelf). In een map alleen die van de laatste
    ~10 weken: Health Auto Export maakt elke dag nieuwe bestanden, en oude opnieuw lezen
    (of uit iCloud downloaden) kost veel tijd."""
    if not pad.is_dir():
        return [pad]
    grens = datetime.now().timestamp() - RECENT_DAGEN * 86400
    uit = []
    for p in pad.rglob("*"):
        try:
            if p.is_file() and not p.name.startswith(".") and p.stat().st_mtime >= grens:
                uit.append(p)
        except OSError:
            continue
    return sorted(uit)


def _lees_bestand(pad: Path, tz: tzinfo) -> tuple[list[Episode], list[Episode]]:
    suffix = pad.suffix.lower()
    if suffix == ".xml":
        return _apple_xml(pad, tz)
    if suffix == ".json":
        return _json(pad, tz)
    if suffix in (".csv", ".txt"):
        return _csv(pad, tz)
    return [], []


# ---------------------------------------------------------------------------
def voeg_samen(segmenten: list[Episode], gat: timedelta = SAMENVOEG_GAT) -> list[Episode]:
    """Overlappende of dicht op elkaar liggende stukjes slaap -> episodes."""
    uit: list[Episode] = []
    for seg in sorted(segmenten, key=lambda x: x.start):
        if uit and seg.start - uit[-1].eind <= gat:
            if seg.eind > uit[-1].eind:
                uit[-1] = Episode(uit[-1].start, seg.eind)
        else:
            uit.append(seg)
    return [e for e in uit if e.eind - e.start >= MIN_EPISODE]


def laad_slaap(pad: Path, tz: tzinfo) -> list[Episode]:
    """Alle slaapepisodes uit een bestand of map, gesorteerd en samengevoegd."""
    pad = Path(pad).expanduser()
    bestanden = _bestanden(pad)
    slaap: list[Episode] = []
    bed: list[Episode] = []
    for b in bestanden:
        try:
            s, i = _lees_bestand(b, tz)
        except (OSError, ValueError, ET.ParseError, json.JSONDecodeError):
            continue
        slaap += s
        bed += i
    # Nachten met alleen "in bed" (bijv. horloge niet om, alleen iPhone-bedtijd):
    # dan gebruiken we de bedtijden voor die nachten.
    slaap_ep = voeg_samen(slaap)
    dagen = {wekdag(e) for e in slaap_ep}
    extra = [e for e in voeg_samen(bed) if wekdag(e) not in dagen]
    return sorted(slaap_ep + extra, key=lambda x: x.start)


# ---------------------------------------------------------------------------
def midden(e: Episode) -> datetime:
    return e.start + (e.eind - e.start) / 2


def wekdag(e: Episode) -> date:
    """De dag waarbij deze slaap hoort (de dag waarop je eruit wakker wordt).

    Bepaald via het midden van de slaap, niet het eind: een nacht van 23:00-07:00
    (midden 03:00) en een late nacht van 04:00-12:30 horen allebei bij die dag.
    """
    return (midden(e) + timedelta(hours=WEKDAG_VERSCHUIVING_U)).date()


def is_dutje(e: Episode) -> bool:
    return e.duur_u < MIN_HOOFDSLAAP_U


def hoofdslaap_per_dag(episodes: list[Episode]) -> dict[date, Episode]:
    """Per wekdag de langste slaapperiode van minstens 3 uur (dutjes tellen niet mee)."""
    per_dag: dict[date, Episode] = {}
    for e in episodes:
        if is_dutje(e):
            continue
        d = wekdag(e)
        if d not in per_dag or e.duur_u > per_dag[d].duur_u:
            per_dag[d] = e
    return per_dag


def uren_na_middernacht(t: datetime) -> float:
    """23:30 -> -0.5, 07:15 -> 7.25 (rond middernacht doorlopend, -12..+12)."""
    u = t.hour + t.minute / 60 + t.second / 3600
    return u - 24 if u >= 12 else u


def midslaap_uren(e: Episode) -> float:
    """Midden van de slaap in uren na middernacht van de wekdag (kan <0 zijn: 23:30 = -0,5)."""
    d = wekdag(e)
    nul = datetime(d.year, d.month, d.day, tzinfo=e.start.tzinfo)
    return (midden(e).timestamp() - nul.timestamp()) / 3600


def gewoonte(episodes: list[Episode], n: int = 7) -> Optional[tuple[float, float]]:
    """Mediaan (inslapen, wakker worden) van de laatste n nachten, in uren na middernacht.

    Via midden en duur, zodat ook wektijden na 12:00 (laat slapen) goed gaan.
    """
    nachten = [e for _, e in sorted(hoofdslaap_per_dag(episodes).items())[-n:] if not e.aangevuld]
    if not nachten:
        return None
    m = median(midslaap_uren(e) for e in nachten)
    duur = median(e.duur_u for e in nachten)
    return m - duur / 2, m + duur / 2


def vul_ontbrekende_nachten(
    episodes: list[Episode], van: date, tot: date, tz: tzinfo, standaard: tuple[float, float]
) -> list[Episode]:
    """Nachten zonder gegevens (horloge niet om) aanvullen met je gewoonte."""
    per_dag = hoofdslaap_per_dag(episodes)
    gew = gewoonte(episodes) or standaard
    extra = []
    d = van
    while d <= tot:
        if d not in per_dag:
            middernacht = datetime(d.year, d.month, d.day, tzinfo=tz)
            s = middernacht + timedelta(hours=gew[0])
            e = s + timedelta(hours=gew[1] - gew[0])
            if e > s:
                extra.append(Episode(s, e, aangevuld=True))
        d += timedelta(days=1)
    return sorted(episodes + extra, key=lambda x: x.start)


# ---------------------------------------------------------------------------
# Dagtotalen uit Apple Gezondheid: daglicht, beweegminuten, stappen
XML_TYPEN = {
    "daglicht": "HKQuantityTypeIdentifierTimeInDaylight",
    "sport": "HKQuantityTypeIdentifierAppleExerciseTime",
    "stappen": "HKQuantityTypeIdentifierStepCount",
}
JSON_WOORDEN = {"daglicht": "daylight", "sport": "exercise", "stappen": "step"}
HARTSLAG_XML = "HKQuantityTypeIdentifierHeartRate"
MIN_DRAAGUREN = 12  # minder uren met hartslag = horloge te kort gedragen voor daglicht/stappen


def laad_dagtotalen(pad: Path, tz: tzinfo) -> dict[str, dict[date, float]]:
    """Per soort (daglicht/sport in minuten, stappen) het totaal per dag, plus
    "draaguren": het aantal uren van die dag met minstens één hartslagmeting.

    Een Apple Watch meet je hartslag om de paar minuten zolang je hem draagt;
    zo weten we hoe lang het horloge om was. Een dag zonder enige meting
    ontbreekt (= onbekend), en dat is iets anders dan 0.
    Let op bij daglicht: de lichtsensor zit in de voorkant van het horloge;
    een mouw eroverheen geeft te weinig daglicht.
    """
    pad = Path(pad).expanduser()
    uit: dict[str, dict[date, float]] = {k: {} for k in XML_TYPEN}
    uit["draaguren"] = {}
    if not pad.exists():
        return uit
    uren: dict[date, set[int]] = {}
    aantal_hartslag: dict[date, int] = {}
    # Overlappende exports niet dubbel tellen: per (soort, begin, eind) één waarde. Komt dezelfde
    # periode meerdere keren voor (bijv. een halve en een hele export van dezelfde dag, of iPhone
    # en Watch tegelijk), dan nemen we de grootste in plaats van op te tellen.
    waarden: dict[tuple[str, float, float], tuple[date, float]] = {}

    def hartslag(t: Optional[datetime]) -> None:
        if t is not None:
            uren.setdefault(t.date(), set()).add(t.hour)
            aantal_hartslag[t.date()] = aantal_hartslag.get(t.date(), 0) + 1
    bestanden = _bestanden(pad)
    per_type = {v: k for k, v in XML_TYPEN.items()}

    def tel(soort: str, t: Optional[datetime], waarde, eind: Optional[datetime] = None) -> None:
        try:
            m = float(waarde)
        except (TypeError, ValueError):
            return
        if t is None or m < 0:
            return
        sleutel = (soort, t.timestamp(), (eind or t).timestamp())
        oud = waarden.get(sleutel)
        if oud is None or m > oud[1]:
            waarden[sleutel] = (t.date(), m)

    for b in bestanden:
        try:
            if b.suffix.lower() == ".xml":
                for _, el in ET.iterparse(b, events=("end",)):
                    if el.tag == "Record":
                        soort = el.get("type")
                        if soort in per_type:
                            tel(per_type[soort], lees_tijd(el.get("startDate", ""), tz), el.get("value"),
                                lees_tijd(el.get("endDate", ""), tz))
                        elif soort == HARTSLAG_XML:
                            hartslag(lees_tijd(el.get("startDate", ""), tz))
                    el.clear()
            elif b.suffix.lower() == ".json":
                data = json.loads(b.read_text(encoding="utf-8"))
                for soort, woord in JSON_WOORDEN.items():
                    for metriek in _metrieken(data, woord):
                        for r in metriek.get("data", []):
                            if isinstance(r, dict):
                                tel(soort, lees_tijd(str(r.get("date", "")), tz), r.get("qty", r.get("value")))
                for metriek in _metrieken(data, "heart_rate"):
                    for r in metriek.get("data", []):
                        if isinstance(r, dict):
                            hartslag(lees_tijd(str(r.get("date", "")), tz))
        except (OSError, ValueError, ET.ParseError):
            continue
    for (soort, _, _), (dag, m) in waarden.items():
        uit[soort][dag] = uit[soort].get(dag, 0.0) + m
    # Draagtijd alleen als de hartslag per meting is geëxporteerd (niet samengevat per dag).
    uit["draaguren"] = {d: float(len(u)) for d, u in uren.items() if aantal_hartslag.get(d, 0) >= 6}
    return uit


def volledig_gedragen(totalen: dict[str, dict[date, float]], d: date) -> Optional[bool]:
    """True/False als we de draagtijd kennen, None als er geen hartslaggegevens zijn."""
    draag = totalen.get("draaguren", {})
    if not draag:
        return None
    return draag.get(d, 0.0) >= MIN_DRAAGUREN


def laad_daglicht(pad: Path, tz: tzinfo) -> dict[date, float]:
    return laad_dagtotalen(pad, tz)["daglicht"]


def _metrieken(obj, woord: str):
    if isinstance(obj, dict):
        if woord in str(obj.get("name", "")).lower() and isinstance(obj.get("data"), list):
            yield obj
            return
        for v in obj.values():
            yield from _metrieken(v, woord)
    elif isinstance(obj, list):
        for v in obj:
            yield from _metrieken(v, woord)
