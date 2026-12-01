"""Gegevensbronnen automatisch vinden (zodat je niets hoeft in te typen)."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Optional

ICLOUD = Path.home() / "Library" / "Mobile Documents"
KENMERK = b"sleep_analysis"
SF_DATALESS = 0x40000000  # bestand staat alleen in iCloud (nog niet gedownload)
OVERSLAAN = {"Desktop", "Documents", "Bureaublad", "Documenten", ".Trash"}


def _bekende_plekken(basis: Path) -> list[Path]:
    """Waar Health Auto Export zijn bestanden in iCloud Drive meestal zet."""
    plekken = []
    if basis.exists():
        plekken += [p / "Documents" for p in basis.glob("iCloud~*[Hh]ealth*[Ee]xport*")]
        plekken += [basis / "com~apple~CloudDocs" / naam for naam in ("Health Auto Export", "HealthAutoExport")]
    return [p for p in plekken if p.is_dir()]


def _is_alleen_in_icloud(pad: Path) -> bool:
    try:
        return bool(getattr(os.stat(pad), "st_flags", 0) & SF_DATALESS)
    except OSError:
        return True


def _bevat_slaap(pad: Path) -> bool:
    if _is_alleen_in_icloud(pad):
        return False  # niet openen: dat zou een download uit iCloud starten
    try:
        with open(pad, "rb") as f:
            return KENMERK in f.read(512 * 1024)
    except OSError:
        return False


def _beste_map(mappen: dict[Path, int]) -> Optional[Path]:
    return max(mappen, key=mappen.get) if mappen else None


def zoek_health_auto_export(
    basis: Path = ICLOUD, max_diepte: int = 4, max_seconden: float = 10.0, alleen_bekend: bool = False
) -> Optional[Path]:
    """Zoekt de map waarin Health Auto Export slaapgegevens zet (in Finder: iCloud Drive > Health Auto Export).

    Eerst op de bekende plekken. Daarna (behalve met `alleen_bekend`) beperkt door iCloud Drive:
    hooguit `max_diepte` mappen diep, niet in Bureaublad/Documenten, geen bestanden die
    alleen in iCloud staan, en hooguit `max_seconden`.
    """
    for plek in _bekende_plekken(basis):
        tellingen: dict[Path, int] = {}
        for wortel, mappen, bestanden in os.walk(plek):
            for b in bestanden:
                if b.endswith(".json") and _bevat_slaap(Path(wortel) / b):
                    tellingen[Path(wortel)] = tellingen.get(Path(wortel), 0) + 1
        if tellingen:
            return _beste_map(tellingen)
    if alleen_bekend or not basis.exists():
        return None

    eind = time.monotonic() + max_seconden
    tellingen = {}
    basisdiepte = len(basis.parts)
    for wortel, mappen, bestanden in os.walk(basis):
        if time.monotonic() > eind:
            break
        diepte = len(Path(wortel).parts) - basisdiepte
        mappen[:] = [m for m in mappen if m not in OVERSLAAN and not m.startswith(".")] if diepte < max_diepte else []
        for b in bestanden:
            if b.endswith(".json") and _bevat_slaap(Path(wortel) / b):
                tellingen[Path(wortel)] = tellingen.get(Path(wortel), 0) + 1
    return _beste_map(tellingen)


def kies_map_dialoog(vraag: str) -> Optional[Path]:
    """Laat de gebruiker een map kiezen met het gewone Mac-venster (vooraan, in dit programma)."""
    if sys.platform != "darwin":
        return None
    try:
        import AppKit  # type: ignore

        paneel = AppKit.NSOpenPanel.openPanel()
        paneel.setCanChooseDirectories_(True)
        paneel.setCanChooseFiles_(True)  # ook export.xml mag
        paneel.setAllowsMultipleSelection_(False)
        paneel.setMessage_(vraag)
        AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        if paneel.runModal() == AppKit.NSModalResponseOK:
            return Path(paneel.URLs()[0].path())
        return None
    except Exception:
        import subprocess

        r = subprocess.run(
            ["osascript", "-e", f'POSIX path of (choose folder with prompt "{vraag}")'],
            capture_output=True,
            text=True,
        )
        return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
