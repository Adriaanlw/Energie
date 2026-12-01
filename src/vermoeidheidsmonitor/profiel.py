"""Opslaan van je persoonlijke referentie tussen sessies."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

VERSIE = 1


@dataclass
class Profiel:
    ear_open: Optional[float] = None
    knipper_open: Optional[float] = None
    knipper_per_min: Optional[float] = None
    sessies: int = 0
    versie: int = VERSIE


def _geldig(x, laag: float, hoog: float) -> Optional[float]:
    if isinstance(x, (int, float)) and not isinstance(x, bool) and laag <= float(x) <= hoog:
        return float(x)
    return None


def laad(pad: Path) -> Profiel:
    """Laadt het profiel. Een kapot bestand wordt bewaard als .kapot en genegeerd."""
    if not pad.exists():
        return Profiel()
    try:
        data = json.loads(pad.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("geen object")
        return Profiel(
            ear_open=_geldig(data.get("ear_open"), 0.05, 1.0),
            knipper_open=_geldig(data.get("knipper_open"), 0.0, 0.9),
            knipper_per_min=_geldig(data.get("knipper_per_min"), 1.0, 60.0),
            sessies=int(data.get("sessies", 0)) if isinstance(data.get("sessies"), int) else 0,
        )
    except (OSError, ValueError, json.JSONDecodeError):
        try:
            pad.replace(pad.with_suffix(".kapot"))
        except OSError:
            pass
        return Profiel()


def opslaan(pad: Path, profiel: Profiel) -> None:
    """Atomisch schrijven: een crash halverwege laat nooit een half bestand achter."""
    pad.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=pad.parent, prefix=".profiel-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(profiel), f, indent=2)
        os.replace(tmp, pad)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _meng(oud: Optional[float], nieuw: Optional[float], hoger_is_opener: bool) -> Optional[float]:
    """Langzaam bijwerken; een 'vermoeidere' waarde trekt maar half zo hard."""
    if nieuw is None:
        return oud
    if oud is None:
        return nieuw
    opener = nieuw >= oud if hoger_is_opener else nieuw <= oud
    gewicht = 0.3 if opener else 0.15
    return (1 - gewicht) * oud + gewicht * nieuw


def bijgewerkt(
    oud: Profiel,
    sessie_ear: Optional[float],
    sessie_knipper: Optional[float],
    sessie_knipper_per_min: Optional[float],
    na_herkalibratie: bool,
) -> Profiel:
    if na_herkalibratie:
        # Gebruiker heeft aangegeven nu uitgerust te zijn: die meting telt volledig.
        return Profiel(
            ear_open=sessie_ear if sessie_ear is not None else oud.ear_open,
            knipper_open=sessie_knipper if sessie_knipper is not None else oud.knipper_open,
            knipper_per_min=_meng(oud.knipper_per_min, sessie_knipper_per_min, True),
            sessies=oud.sessies + 1,
        )
    kpm = oud.knipper_per_min
    if sessie_knipper_per_min is not None:
        kpm = sessie_knipper_per_min if kpm is None else 0.8 * kpm + 0.2 * sessie_knipper_per_min
    return Profiel(
        ear_open=_meng(oud.ear_open, sessie_ear, hoger_is_opener=True),
        knipper_open=_meng(oud.knipper_open, sessie_knipper, hoger_is_opener=False),
        knipper_per_min=kpm,
        sessies=oud.sessies + 1,
    )
