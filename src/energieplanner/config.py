"""Instellingen van de energieplanner (één JSON-bestand)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from .model import Kalibratie


def data_map() -> Path:
    eigen = os.environ.get("ENERGIEPLANNER_DATA")
    if eigen:
        return Path(eigen).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Energieplanner"
    if sys.platform == "win32":
        basis = os.environ.get("APPDATA")
        return (Path(basis) if basis else Path.home() / "AppData" / "Roaming") / "Energieplanner"
    basis = os.environ.get("XDG_DATA_HOME")
    return (Path(basis) if basis else Path.home() / ".local" / "share") / "energieplanner"


@dataclass
class Instellingen:
    slaapbron: Optional[str] = None  # bestand of map met slaapgegevens
    monitor_logboek: Optional[str] = None  # map met CSV's van de vermoeidheidsmonitor
    plaats: str = "Groningen"
    breedte: float = 53.22
    lengte: float = 6.57
    tijdzone: str = "Europe/Amsterdam"
    slaapbehoefte_u: Optional[float] = None  # None = leren uit vrije dagen (anders 8)
    inslaaptijd_min: int = 15
    vrije_dagen: list[int] = field(default_factory=lambda: [5, 6])  # 0=ma ... 6=zo
    wektijd: Optional[str] = None  # vast wekmoment "07:00"; None = je gewoonte
    middagdip: bool = True
    # Agenda: "helder" (je agenda in Helder, alleen lezen), "mac" (Apple Agenda: alleen de
    # agenda's in agenda_kalenders), een iCal-link/.ics-pad, of None
    agenda: Optional[str] = None
    agenda_kalenders: list[str] = field(default_factory=list)  # "mac": alleen deze; leeg = géén
    helder_url: Optional[str] = None  # https://xxxx.supabase.co (zoals in Helder > Gegevens)
    helder_sleutel: Optional[str] = None  # de publishable/anon key (bedoeld om in een app te staan)
    helder_email: Optional[str] = None
    helder_spaces: list[str] = field(default_factory=list)  # leeg = alle spaces in Helder
    helder_spaces_uit: list[str] = field(default_factory=list)  # deze spaces nooit (bijv. diensten van een ander)
    agenda_negeer: list[str] = field(default_factory=lambda: ["verjaardag", "herinnering"])
    voorbereiding_min: int = 60  # tijd tussen opstaan en je eerste afspraak (incl. reizen)
    herinneringen: bool = True  # meldingen voor licht, koffie, dimmen, bedtijd en fasen
    menubalk: str = "bolletje+cijfer"  # "bolletje", "bolletje+cijfer", "cijfer"; + ",tijd" = hoe lang nog
    wekker_op_vrije_dagen: Optional[bool] = None  # uit de vragenlijst: dan telt alleen vakantie als 'vrij'
    vragenlijst: dict = field(default_factory=dict)  # MEQ-antwoorden en score (oud: rMEQ)
    kalibratie: dict = field(default_factory=dict)

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tijdzone)

    @property
    def kalibratie_obj(self) -> Optional[Kalibratie]:
        if not self.kalibratie:
            return None
        velden = Kalibratie.__dataclass_fields__
        try:
            return Kalibratie(**{k: v for k, v in self.kalibratie.items() if k in velden})
        except TypeError:
            return None


def pad(map_: Optional[Path] = None) -> Path:
    return (map_ or data_map()) / "instellingen.json"


def laad(map_: Optional[Path] = None) -> Instellingen:
    p = pad(map_)
    if not p.exists():
        return Instellingen()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        bekend = Instellingen.__dataclass_fields__
        return Instellingen(**{k: v for k, v in data.items() if k in bekend})
    except (OSError, ValueError, TypeError):
        return Instellingen()


def opslaan(inst: Instellingen, map_: Optional[Path] = None) -> Path:
    p = pad(map_)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(asdict(inst), f, indent=2, ensure_ascii=False)
    os.replace(tmp, p)
    return p


def uur_uit_tekst(tekst: str) -> float:
    """'07:30' -> 7.5, '12:30' -> 12.5, '23:15' -> -0.75 (avond telt als 'gisteravond')."""
    try:
        u, m = tekst.strip().split(":")
        waarde = int(u) + int(m) / 60
    except ValueError:
        raise ValueError(f"ongeldige tijd '{tekst}', gebruik UU:MM, bijv. 07:30") from None
    if not 0 <= waarde < 24 or not 0 <= int(m) < 60:
        raise ValueError(f"ongeldige tijd '{tekst}', gebruik UU:MM, bijv. 07:30")
    return waarde - 24 if waarde >= 18 else waarde


_SLOT = __import__("threading").Lock()


def wijzig(aanpassing, map_: Optional[Path] = None) -> Instellingen:
    """Instellingen veilig aanpassen: laden, aanpassen en opslaan in één keer.

    Zo kan een wijziging uit het menu nooit worden overschreven door de
    wekelijkse kalibratie die tegelijk op de achtergrond loopt (en andersom).
    """
    with _SLOT:
        inst = laad(map_)
        aanpassing(inst)
        opslaan(inst, map_)
        return inst
