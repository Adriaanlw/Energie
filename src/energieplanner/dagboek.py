"""Kleine dagboekjes: cafeïne en dutjes (met één klik in het menu of dashboard).

Cafeïne
-------
Hoeveel cafeïne er ongeveer in zit (gemiddelden; het verschilt per merk en bereiding):
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from pathlib import Path
from typing import Optional

from .slaap import Episode

# mg cafeïne per portie (EFSA/Voedingscentrum, afgerond)
CAFEINE_MG = {
    "koffie": ("kop koffie", 90),
    "espresso": ("espresso", 65),
    "dubbele espresso": ("dubbele espresso", 130),
    "cappuccino": ("cappuccino of latte", 75),
    "zwarte thee": ("kop zwarte thee", 45),
    "groene thee": ("kop groene thee", 30),
    "cola": ("blikje cola (330 ml)", 35),
    "energiedrank": ("energiedrank (250 ml)", 80),
    "pure chocola": ("pure chocola (25 g)", 20),
    "melkchocola": ("melkchocola (25 g)", 5),
}
HALFWAARDETIJD_U = 5.0  # gemiddeld ~5 uur (spreiding 2-10 uur tussen mensen)
SLAAPGRENS_MG = 50.0  # vanaf ongeveer deze hoeveelheid bij bedtijd: merkbaar effect op slaap


def _pad(map_: Path, naam: str) -> Path:
    return map_ / naam


def log_cafeine(map_: Path, t: datetime, soort: str, aantal: float = 1.0) -> float:
    if soort not in CAFEINE_MG:
        raise ValueError(f"onbekend: {soort}. Kies uit: {', '.join(CAFEINE_MG)}")
    mg = CAFEINE_MG[soort][1] * aantal
    pad = _pad(map_, "cafeine.csv")
    nieuw = not pad.exists()
    pad.parent.mkdir(parents=True, exist_ok=True)
    with open(pad, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nieuw:
            w.writerow(["tijd", "soort", "mg"])
        w.writerow([t.isoformat(timespec="minutes"), soort, f"{mg:.0f}"])
    return mg


def lees_cafeine(map_: Path, tz: tzinfo) -> list[tuple[datetime, float]]:
    pad = _pad(map_, "cafeine.csv")
    if not pad.exists():
        return []
    uit = []
    with open(pad, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                t = datetime.fromisoformat(r["tijd"])
                uit.append((t.replace(tzinfo=tz) if t.tzinfo is None else t.astimezone(tz), float(r["mg"])))
            except (KeyError, ValueError):
                continue
    return uit


def cafeine_in_lichaam(inname: list[tuple[datetime, float]], t: datetime) -> float:
    """Geschatte mg cafeïne in je lichaam op moment t (afbraak met halfwaardetijd ~5 uur)."""
    totaal = 0.0
    for moment, mg in inname:
        uren = (t - moment).total_seconds() / 3600
        if 0 <= uren < 48:
            totaal += mg * 0.5 ** (uren / HALFWAARDETIJD_U)
    return totaal


@dataclass(frozen=True)
class CafeineOordeel:
    nu_mg: float
    bij_bedtijd_mg: float
    tekst: str


def beoordeel_cafeine(inname: list[tuple[datetime, float]], nu: datetime, bedtijd: datetime) -> CafeineOordeel:
    nu_mg = cafeine_in_lichaam(inname, nu)
    bed_mg = cafeine_in_lichaam(inname, bedtijd)
    if bed_mg >= SLAAPGRENS_MG:
        tekst = f"Bij bedtijd zit er naar schatting nog ~{bed_mg:.0f} mg cafeïne in je lichaam; dat kan je slaap verstoren."
    elif nu_mg >= 40:
        tekst = f"Nu ~{nu_mg:.0f} mg cafeïne in je lichaam; bij bedtijd naar schatting weinig (~{bed_mg:.0f} mg)."
    else:
        tekst = "Weinig of geen cafeïne in je lichaam."
    return CafeineOordeel(nu_mg, bed_mg, tekst)


# ---------------------------------------------------------------------------
def log_dutje(map_: Path, einde: datetime, minuten: int) -> None:
    """Een dutje dat net voorbij is (Apple Watch meet dutjes meestal niet)."""
    pad = _pad(map_, "dutjes.csv")
    nieuw = not pad.exists()
    pad.parent.mkdir(parents=True, exist_ok=True)
    with open(pad, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nieuw:
            w.writerow(["start", "eind"])
        start = einde - timedelta(minutes=minuten)
        w.writerow([start.isoformat(timespec="minutes"), einde.isoformat(timespec="minutes")])


# Inslaaptijd bij een dutje: bij gezonde, uitgeruste volwassenen meestal 5-15 minuten (hoe
# slaperiger, hoe sneller). We nemen 10 minuten, en nooit meer dan 40% van de tijd die je lag.
DUTJE_INSLAAP_MIN = 10.0


def start_dutje(map_: Path, t: datetime) -> None:
    """'Ik ga een dutje doen': onthoudt het begin."""
    map_.mkdir(parents=True, exist_ok=True)
    _pad(map_, "dutje_bezig.txt").write_text(t.isoformat(timespec="minutes"), encoding="utf-8")


def dutje_bezig(map_: Path) -> Optional[datetime]:
    pad = _pad(map_, "dutje_bezig.txt")
    try:
        return datetime.fromisoformat(pad.read_text(encoding="utf-8").strip()) if pad.exists() else None
    except ValueError:
        return None


def stop_dutje(map_: Path, t: datetime) -> Optional[int]:
    """'Ik ben wakker': slaat het dutje op. Geeft de geschatte slaapminuten (of None)."""
    begin = dutje_bezig(map_)
    _pad(map_, "dutje_bezig.txt").unlink(missing_ok=True)
    if begin is None:
        return None
    gelegen = (t - begin).total_seconds() / 60
    if gelegen < 5 or gelegen > 4 * 60:
        return None  # vergeten te stoppen of per ongeluk: niet opslaan
    geslapen = gelegen - min(DUTJE_INSLAAP_MIN, 0.4 * gelegen)
    log_dutje(map_, t, int(round(geslapen)))
    return int(round(geslapen))


def dutje_achteraf(map_: Path, einde: datetime, gelegen_min: float) -> Optional[int]:
    """'Ik heb een dutje gedaan': je lag zo lang (bijv. een timer van 60 minuten).

    Net als bij start/stop gaat er de inslaaptijd af. Geeft de geschatte slaapminuten.
    """
    if gelegen_min < 5 or gelegen_min > 4 * 60:
        return None
    geslapen = gelegen_min - min(DUTJE_INSLAAP_MIN, 0.4 * gelegen_min)
    log_dutje(map_, einde, int(round(geslapen)))
    return int(round(geslapen))


def lees_dutjes(map_: Path, tz: tzinfo) -> list[Episode]:
    pad = _pad(map_, "dutjes.csv")
    if not pad.exists():
        return []
    uit = []
    with open(pad, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                s, e = datetime.fromisoformat(r["start"]), datetime.fromisoformat(r["eind"])
            except (KeyError, ValueError):
                continue
            s = s.replace(tzinfo=tz) if s.tzinfo is None else s
            e = e.replace(tzinfo=tz) if e.tzinfo is None else e
            if e > s:
                uit.append(Episode(s, e))
    return uit


def cafeine_rond(inname: list[tuple[datetime, float]], t: Optional[datetime]) -> Optional[float]:
    """mg cafeïne in je lichaam rond een meting (om reactietests eerlijk te vergelijken)."""
    return None if t is None else cafeine_in_lichaam(inname, t)
