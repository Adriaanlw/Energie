"""Webcam openen, met duidelijke foutmeldingen."""

from __future__ import annotations

import sys

import cv2


class CameraFout(RuntimeError):
    pass


def _backend() -> int:
    if sys.platform == "darwin":
        return cv2.CAP_AVFOUNDATION
    if sys.platform == "win32":
        return cv2.CAP_DSHOW  # start veel sneller dan de standaard op Windows
    return cv2.CAP_ANY


def open_camera(index: int, breedte: int = 640, hoogte: int = 480, fps: float = 30.0) -> cv2.VideoCapture:
    """640x480 is genoeg voor de ooglidpunten op laptopafstand en spaart batterij."""
    cap = cv2.VideoCapture(index, _backend())
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        hint = ""
        if sys.platform == "darwin":
            hint = (
                "\nOp een Mac: Systeeminstellingen > Privacy en beveiliging > Camera, "
                "en zet de camera aan voor 'Energie' (of voor Terminal als je het venster vanuit Terminal start)."
            )
        elif sys.platform == "win32":
            hint = "\nOp Windows: Instellingen > Privacy en beveiliging > Camera, en sta bureaubladapps toe."
        raise CameraFout(
            f"Camera {index} kon niet worden geopend. Gebruikt een ander programma (Zoom, Teams) hem misschien?"
            f"{hint}\nProbeer eventueel een ander nummer met --camera 1 (zie --zoek-cameras)."
        )
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, breedte)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, hoogte)
    cap.set(cv2.CAP_PROP_FPS, fps)
    # De eerste beelden ontbreken vaak terwijl de camera opstart (op een Mac soms 1-2 seconden).
    import time

    eind = time.monotonic() + 4.0
    while True:
        ok, _beeld = cap.read()
        if ok and _beeld is not None:
            break
        if time.monotonic() > eind:
            break
        time.sleep(0.1)
    if not ok:
        cap.release()
        raise CameraFout(f"Camera {index} geeft geen beeld. Controleer de cameratoestemming.")
    return cap


def zoek_cameras(maximum: int = 6) -> list[tuple[int, int, int]]:
    gevonden = []
    for i in range(maximum):
        cap = cv2.VideoCapture(i, _backend())
        if cap.isOpened():
            ok, beeld = cap.read()
            if ok and beeld is not None:
                gevonden.append((i, beeld.shape[1], beeld.shape[0]))
        cap.release()
    return gevonden
