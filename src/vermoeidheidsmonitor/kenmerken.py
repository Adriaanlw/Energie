"""Meetkundige kenmerken uit de gezichtspunten van MediaPipe.

Alles hier is pure rekenkunde zonder camera of MediaPipe, zodat het goed
te testen is.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np

# Indexen in het MediaPipe Face Mesh-model (478 punten).
# Volgorde per oog: p1 (hoek), p2, p3 (bovenlid), p4 (andere hoek), p5, p6 (onderlid).
RECHTER_OOG = (33, 160, 158, 133, 153, 144)
LINKER_OOG = (362, 385, 387, 263, 373, 380)
# Mondhoeken en binnenkant boven-/onderlip.
MOND = (61, 291, 13, 14)

# Contouren om te tekenen in het venster.
RECHTER_OOG_CONTOUR = (33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7)
LINKER_OOG_CONTOUR = (362, 398, 384, 385, 386, 387, 388, 466, 263, 249, 390, 373, 374, 380, 381, 382)


@dataclass(frozen=True)
class Gezichtsmeting:
    """Eén meting van één camerabeeld."""

    ear: float  # gemiddelde Eye Aspect Ratio van beide ogen
    knippermaat: Optional[float]  # MediaPipe-blendshape 0 (open) .. 1 (dicht)
    mond_open: float  # 0 (dicht) .. 1 (wijd open)
    pitch: Optional[float]  # voor-/achteroverkanteling van het hoofd in graden
    yaw: Optional[float]  # links/rechts draaien van het hoofd in graden


def _afstand(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


def eye_aspect_ratio(punten: np.ndarray, indexen: Sequence[int]) -> float:
    """EAR = (|p2-p6| + |p3-p5|) / (2 * |p1-p4|). Open oog ~0.25-0.35, dicht ~0.1."""
    p1, p2, p3, p4, p5, p6 = (punten[i] for i in indexen)
    breedte = _afstand(p1, p4)
    if breedte < 1e-6:
        return 0.0
    return (_afstand(p2, p6) + _afstand(p3, p5)) / (2.0 * breedte)


def mouth_aspect_ratio(punten: np.ndarray) -> float:
    """Hoogte van de mondopening gedeeld door de mondbreedte."""
    links, rechts, boven, onder = (punten[i] for i in MOND)
    breedte = _afstand(links, rechts)
    if breedte < 1e-6:
        return 0.0
    return _afstand(boven, onder) / breedte


def hoofdhoeken(matrix: np.ndarray) -> tuple[float, float]:
    """(pitch, yaw) in graden uit MediaPipe's 4x4 gezichtstransformatie.

    Recht in de camera kijken geeft ongeveer (0, 0).
    """
    r = np.asarray(matrix, dtype=float)[:3, :3]
    pitch = math.degrees(math.atan2(r[2, 1], r[2, 2]))
    yaw = math.degrees(math.asin(max(-1.0, min(1.0, -r[2, 0]))))
    return pitch, yaw


def punten_naar_pixels(landmarks, breedte: int, hoogte: int) -> np.ndarray:
    """Zet genormaliseerde MediaPipe-punten om naar pixels (x, y).

    Belangrijk: zonder deze schaling kloppen verhoudingen zoals de EAR niet
    bij niet-vierkante camerabeelden.
    """
    return np.array([(p.x * breedte, p.y * hoogte) for p in landmarks], dtype=float)


def meting_uit_punten(
    punten: np.ndarray,
    blendshapes: Optional[dict[str, float]] = None,
    matrix: Optional[np.ndarray] = None,
) -> Gezichtsmeting:
    ear = (eye_aspect_ratio(punten, LINKER_OOG) + eye_aspect_ratio(punten, RECHTER_OOG)) / 2.0

    knippermaat = None
    mond_open = min(1.0, mouth_aspect_ratio(punten) / 0.75)
    if blendshapes:
        if "eyeBlinkLeft" in blendshapes and "eyeBlinkRight" in blendshapes:
            knippermaat = (blendshapes["eyeBlinkLeft"] + blendshapes["eyeBlinkRight"]) / 2.0
        if "jawOpen" in blendshapes:
            mond_open = float(blendshapes["jawOpen"])

    pitch = yaw = None
    if matrix is not None:
        pitch, yaw = hoofdhoeken(matrix)

    return Gezichtsmeting(ear=ear, knippermaat=knippermaat, mond_open=mond_open, pitch=pitch, yaw=yaw)


def beperk(x: float, laag: float = 0.0, hoog: float = 1.0) -> float:
    return max(laag, min(hoog, x))


def oogsluiting(
    meting: Gezichtsmeting,
    ear_open: float,
    knipper_open: Optional[float],
    gesloten_ear_verhouding: float,
    gewicht_knippermaat: float,
) -> float:
    """Hoe ver de ogen dicht zijn: 0 = zo open als normaal voor jou, 1 = dicht.

    Combineert twee onafhankelijke metingen, beide genormaliseerd op jouw
    persoonlijke referentie:
      * de EAR (meetkunde van de ooglidpunten)
      * MediaPipe's eigen knippermaat (blendshape)
    """
    if ear_open <= 1e-6:
        return 0.0
    sluiting_ear = beperk((1.0 - meting.ear / ear_open) / (1.0 - gesloten_ear_verhouding))

    if meting.knippermaat is None or knipper_open is None:
        return sluiting_ear

    bereik = max(1.0 - knipper_open, 0.2)
    sluiting_knipper = beperk((meting.knippermaat - knipper_open) / bereik)
    return gewicht_knippermaat * sluiting_knipper + (1.0 - gewicht_knippermaat) * sluiting_ear
