"""Waar het programma zijn gegevens bewaart (alleen lokaal op je computer)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAAM = "Vermoeidheidsmonitor"


def data_map() -> Path:
    eigen = os.environ.get("VERMOEIDHEID_DATA")
    if eigen:
        return Path(eigen).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAAM
    if sys.platform == "win32":
        basis = os.environ.get("APPDATA")
        return (Path(basis) if basis else Path.home() / "AppData" / "Roaming") / APP_NAAM
    basis = os.environ.get("XDG_DATA_HOME")
    return (Path(basis) if basis else Path.home() / ".local" / "share") / APP_NAAM.lower()


def profiel_pad(map_: Path, bril: bool = False) -> Path:
    """Met en zonder bril zien je ogen er voor de camera anders uit: aparte profielen."""
    return map_ / ("profiel_bril.json" if bril else "profiel.json")


def logboek_map(map_: Path) -> Path:
    return map_ / "logboek"


def model_pad() -> Path:
    return Path(__file__).resolve().parent / "modellen" / "face_landmarker.task"
