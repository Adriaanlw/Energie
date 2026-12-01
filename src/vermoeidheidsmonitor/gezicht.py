"""Gezichtsherkenning met Google MediaPipe Face Landmarker (draait lokaal)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .kenmerken import Gezichtsmeting, meting_uit_punten, punten_naar_pixels


# Gemiddelde helderheid van het beeld (0-255). Daaronder meten we de ogen niet.
# Getest op een kunstmatig donker gemaakte foto met sensorruis: tot helderheid ~6 blijft de
# ooglidmeting goed (fout < 0,015); daaronder loopt de fout snel op. Beeldverbetering
# (CLAHE) is ook getest maar maakte de meting juist iets slechter en zit er daarom niet in.
TE_DONKER = 6.0


def helderheid(beeld_bgr: np.ndarray) -> float:
    return float(cv2.cvtColor(beeld_bgr, cv2.COLOR_BGR2GRAY).mean())


class GezichtsDetector:
    """Gebruik als context manager: `with GezichtsDetector(pad) as d: ...`."""

    def __init__(self, model_pad: Path):
        if not model_pad.exists():
            raise FileNotFoundError(f"Modelbestand ontbreekt: {model_pad}")
        # Pas hier importeren: MediaPipe laden duurt even en is niet nodig voor --rapport.
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        opties = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_pad)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(opties)
        self._laatste_ms = -1
        self.helderheid: float = 255.0

    def __enter__(self) -> "GezichtsDetector":
        return self

    def __exit__(self, *_exc) -> None:
        self.sluit()

    def sluit(self) -> None:
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None

    def verwerk(self, beeld_bgr: np.ndarray, tijd_ms: int) -> tuple[Optional[Gezichtsmeting], Optional[np.ndarray]]:
        """Geeft (meting, punten in pixels) of (None, None) als er geen gezicht is."""
        # MediaPipe eist strikt oplopende tijdstempels.
        tijd_ms = max(int(tijd_ms), self._laatste_ms + 1)
        self._laatste_ms = tijd_ms

        self.helderheid = helderheid(beeld_bgr)
        if self.helderheid < TE_DONKER:
            return None, None  # te donker om oogleden betrouwbaar te zien
        rgb = np.ascontiguousarray(cv2.cvtColor(beeld_bgr, cv2.COLOR_BGR2RGB))
        beeld = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        resultaat = self._landmarker.detect_for_video(beeld, tijd_ms)
        if not resultaat.face_landmarks:
            return None, None

        hoogte, breedte = beeld_bgr.shape[:2]
        punten = punten_naar_pixels(resultaat.face_landmarks[0], breedte, hoogte)
        blendshapes = None
        if resultaat.face_blendshapes:
            blendshapes = {c.category_name: float(c.score) for c in resultaat.face_blendshapes[0]}
        matrix = None
        if resultaat.facial_transformation_matrixes:
            matrix = np.asarray(resultaat.facial_transformation_matrixes[0], dtype=float)
        return meting_uit_punten(punten, blendshapes, matrix), punten
