"""Gegevensbronnen automatisch vinden (zodat je niets hoeft in te typen)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

ICLOUD = Path.home() / "Library" / "Mobile Documents"
KENMERK = b"sleep_analysis"


def zoek_health_auto_export(basis: Path = ICLOUD, max_diepte: int = 5) -> Optional[Path]:
    """Zoekt in iCloud Drive naar de map waarin Health Auto Export slaapgegevens zet.

    Health Auto Export bewaart zijn exports in iCloud Drive (in Finder: iCloud Drive >
    Health Auto Export). Op de Mac staat dat ergens onder ~/Library/Mobile Documents.
    We zoeken de map met de meeste JSON-bestanden waarin 'sleep_analysis' voorkomt.
    """
    if not basis.exists():
        return None
    tellingen: dict[Path, int] = {}
    basisdiepte = len(basis.parts)
    try:
        for pad in basis.rglob("*.json"):
            if len(pad.parts) - basisdiepte > max_diepte:
                continue
            try:
                with open(pad, "rb") as f:
                    if KENMERK in f.read(512 * 1024):
                        tellingen[pad.parent] = tellingen.get(pad.parent, 0) + 1
            except OSError:
                continue
    except OSError:
        return None
    if not tellingen:
        return None
    return max(tellingen, key=tellingen.get)


def kies_map_dialoog(vraag: str) -> Optional[Path]:
    """Laat de gebruiker een map kiezen met het gewone Mac-venster."""
    if sys.platform != "darwin":
        return None
    import subprocess

    r = subprocess.run(
        ["osascript", "-e", f'POSIX path of (choose folder with prompt "{vraag}")'],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return Path(r.stdout.strip())
