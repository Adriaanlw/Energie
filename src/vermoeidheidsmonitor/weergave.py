"""Het venster: camerabeeld (optioneel) plus een paneel met de score en signalen.

OpenCV kan geen letters met accenten tekenen, dus de tekst in het venster
gebruikt alleen gewone letters.
"""

from __future__ import annotations

from typing import Optional

import cv2
import numpy as np

from .kenmerken import LINKER_OOG_CONTOUR, RECHTER_OOG_CONTOUR
from .monitor import GEEN_GEZICHT, HOOFD_GEDRAAID, KALIBREREN, TE_DONKER, TE_WEINIG_DATA, Toestand
from .score import ALERT, SLAPERIG, ZEER_SLAPERIG, kss_uit_score

VENSTER = "Vermoeidheidsmonitor"
VIDEO_B, VIDEO_H = 640, 360
PANEEL_B = 380
HOOGTE = 480

# BGR-kleuren
WIT = (240, 240, 240)
GRIJS = (150, 150, 150)
DONKER = (32, 32, 32)
ACHTERGROND = (24, 24, 24)
GROEN = (90, 200, 90)
ORANJE = (40, 165, 245)
ROOD = (60, 60, 230)

NIVEAU_KLEUR = {ALERT: GROEN, SLAPERIG: ORANJE, ZEER_SLAPERIG: ROOD}
NIVEAU_TEKST = {ALERT: "Alert", SLAPERIG: "Slaperig", ZEER_SLAPERIG: "Zeer slaperig - pauze!"}
SIGNAAL_NAMEN = {
    "perclos": "ogen (half) dicht",
    "knipperduur": "trage knipperingen",
    "geeuwen": "geeuwen",
    "knikken": "knikkend hoofd",
    "knipperfrequentie": "veel knipperen",
    "lang_dicht": "ogen vielen dicht",
}


def _tekst(img, s: str, x: int, y: int, kleur=WIT, schaal: float = 0.55, dikte: int = 1) -> None:
    cv2.putText(img, s, (x, y), cv2.FONT_HERSHEY_SIMPLEX, schaal, kleur, dikte, cv2.LINE_AA)


def _balk(img, x: int, y: int, b: int, h: int, fractie: float, kleur) -> None:
    cv2.rectangle(img, (x, y), (x + b, y + h), DONKER, -1)
    w = int(round(max(0.0, min(1.0, fractie)) * b))
    if w > 0:
        cv2.rectangle(img, (x, y), (x + w, y + h), kleur, -1)


def _video_vlak(
    beeld: Optional[np.ndarray], punten: Optional[np.ndarray], toon_video: bool
) -> np.ndarray:
    vlak = np.full((HOOGTE, VIDEO_B, 3), ACHTERGROND, dtype=np.uint8)
    if beeld is None:
        return vlak
    h, w = beeld.shape[:2]
    schaal = min(VIDEO_B / w, HOOGTE / h)
    nb, nh = int(w * schaal), int(h * schaal)
    ox, oy = (VIDEO_B - nb) // 2, (HOOGTE - nh) // 2

    if toon_video:
        klein = cv2.resize(cv2.flip(beeld, 1), (nb, nh), interpolation=cv2.INTER_AREA)
        vlak[oy : oy + nh, ox : ox + nb] = klein
    else:
        _tekst(vlak, "Camerabeeld verborgen (toets V)", 150, HOOGTE // 2, GRIJS)

    if punten is not None:
        for contour in (LINKER_OOG_CONTOUR, RECHTER_OOG_CONTOUR):
            pts = np.array(
                [((w - punten[i][0]) * schaal + ox, punten[i][1] * schaal + oy) for i in contour], dtype=np.int32
            )
            cv2.polylines(vlak, [pts], True, (255, 220, 120), 1, cv2.LINE_AA)
    return vlak


def teken(
    beeld: Optional[np.ndarray],
    punten: Optional[np.ndarray],
    toestand: Optional[Toestand],
    toon_video: bool,
    gepauzeerd: bool,
    melding: Optional[str] = None,
) -> np.ndarray:
    video = _video_vlak(beeld, punten, toon_video)
    p = np.full((HOOGTE, PANEEL_B, 3), ACHTERGROND, dtype=np.uint8)
    x = 20
    _tekst(p, "Vermoeidheidsmonitor", x, 35, WIT, 0.7, 2)

    y = 75
    if gepauzeerd:
        _tekst(p, "GEPAUZEERD (toets P)", x, y, ORANJE, 0.65, 2)
    elif toestand is None:
        _tekst(p, "Bezig met starten...", x, y, GRIJS, 0.6)
    elif toestand.status == GEEN_GEZICHT:
        _tekst(p, "Geen gezicht in beeld", x, y, ORANJE, 0.65, 2)
    elif toestand.status == KALIBREREN:
        _tekst(p, f"Kalibreren... nog {toestand.opwarm_resterend:.0f} s", x, y, ORANJE, 0.65, 2)
        _tekst(p, "Kijk gewoon naar je scherm.", x, y + 25, GRIJS, 0.5)
    elif toestand.status == TE_DONKER:
        _tekst(p, "Te donker om te meten", x, y, ORANJE, 0.65, 2)
        _tekst(p, "Doe een lamp aan of zet het scherm lichter.", x, y + 25, GRIJS, 0.5)
    elif toestand.status == HOOFD_GEDRAAID:
        _tekst(p, "Hoofd te ver gedraaid", x, y, ORANJE, 0.65, 2)
    elif toestand.status == TE_WEINIG_DATA:
        _tekst(p, "Verzamelt gegevens...", x, y, GRIJS, 0.65, 2)

    if toestand is not None and toestand.score is not None and toestand.niveau is not None:
        kleur = NIVEAU_KLEUR.get(toestand.niveau, WIT)
        y = 125
        _tekst(p, NIVEAU_TEKST.get(toestand.niveau, toestand.niveau), x, y, kleur, 0.8, 2)
        _balk(p, x, y + 12, PANEEL_B - 2 * x, 18, toestand.score / 100, kleur)
        _tekst(p, f"score {toestand.score:.0f} / 100   (KSS ~{kss_uit_score(toestand.score):.0f})", x, y + 52, GRIJS, 0.5)

    y = 205
    if toestand is not None:
        if toestand.sluiting is not None:
            _tekst(p, "Ogen dicht nu", x, y, GRIJS, 0.5)
            _balk(p, x + 125, y - 11, PANEEL_B - 2 * x - 125, 12, toestand.sluiting, (200, 170, 90))
        y += 28
        s = toestand.signalen
        if s is not None:
            regels = [f"Ogen dicht (PERCLOS): {s.perclos * 100:.1f}%"]
            if toestand.knipper_per_min is not None:
                duur = f", gem. {s.gem_knipperduur:.2f} s" if s.gem_knipperduur else ""
                regels.append(f"Knipperen: {toestand.knipper_per_min:.0f}/min{duur}")
            regels.append(f"Geeuwen (5 min): {s.geeuwen_5min}")
            regels.append(f"Knikken (5 min): {s.knikken_5min}")
            regels.append(f"Ogen lang dicht (5 min): {s.lang_dicht_5min}")
            for r in regels:
                _tekst(p, r, x, y, WIT, 0.5)
                y += 24
        if toestand.bijdragen:
            hoofd = max(toestand.bijdragen, key=toestand.bijdragen.get)
            if toestand.bijdragen[hoofd] > 0.02:
                _tekst(p, f"Vooral: {SIGNAAL_NAMEN.get(hoofd, hoofd)}", x, y + 6, GRIJS, 0.5)

    if melding:
        _tekst(p, melding, x, HOOGTE - 75, ORANJE, 0.5)
    _tekst(p, "Q stop   P pauze   V video", x, HOOGTE - 42, GRIJS, 0.45)
    _tekst(p, "K ik ben nu uitgerust (opnieuw meten)", x, HOOGTE - 20, GRIJS, 0.45)
    return np.hstack([video, p])
