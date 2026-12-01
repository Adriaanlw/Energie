"""De meetlus: camera -> gezicht -> monitor -> logboek/meldingen.

Wordt gebruikt door zowel het venster als de achtergronddienst. De lus is
bestand tegen een camera die even weg is (laptop dicht, ander programma):
dan wacht hij en probeert het later opnieuw.
"""

from __future__ import annotations

import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import numpy as np

from . import profiel as profiel_mod
from .instellingen import Instellingen
from .logboek import Logboek
from .meldingen import Melder
from .monitor import METEN, Monitor, Toestand
from .paden import logboek_map, model_pad, profiel_pad
from .score import kss_uit_score

CAMERA_OPNIEUW_S = 30.0


@dataclass
class Frame:
    beeld: Optional[np.ndarray]
    punten: Optional[np.ndarray]
    toestand: Optional[Toestand]


class Meetlus:
    def __init__(
        self,
        map_: Path,
        inst: Instellingen,
        camera: int = 0,
        max_fps: float = 30.0,
        melder: Optional[Melder] = None,
        opnieuw_kalibreren: bool = False,
    ):
        self.map = map_
        self.inst = inst
        self.camera_index = camera
        self.min_interval = 1.0 / max(1.0, max_fps)
        self.melder = melder
        self.ppad = profiel_pad(map_)
        profiel = profiel_mod.Profiel() if opnieuw_kalibreren else profiel_mod.laad(self.ppad)
        self.profiel_geladen = profiel.ear_open is not None
        self.monitor = Monitor(inst, profiel)
        if opnieuw_kalibreren:
            self.monitor.referentie.na_herkalibratie = True
        self.logboek = Logboek(logboek_map(map_))

        self._cap = None
        self._detector = None
        self._camera_fout_t = -1e9
        self.camera_fout: Optional[str] = None
        self._start = time.monotonic()
        self._vorige_verwerking = -1e9
        self._vorige_log = self._start
        self._vorige_opslag = self._start
        self._slot = threading.Lock()
        self.gepauzeerd_tot: Optional[float] = None  # monotonic; inf = tot hervatten
        self.toestand: Optional[Toestand] = None
        # (wandklok, KSS) van echte metingen, voor de live correctie van de planner
        self.recente_kss: deque[tuple[datetime, float]] = deque(maxlen=30 * 60 * 2)
        self.laatste_melding: Optional[tuple[float, str]] = None

    # ------------------------------------------------------------------
    @property
    def gepauzeerd(self) -> bool:
        return self.gepauzeerd_tot is not None and time.monotonic() < self.gepauzeerd_tot

    def pauzeer(self, minuten: Optional[float]) -> None:
        with self._slot:
            self.gepauzeerd_tot = float("inf") if minuten is None else time.monotonic() + minuten * 60
            self._sluit_camera()

    def hervat(self) -> None:
        with self._slot:
            self.gepauzeerd_tot = None

    def herkalibreer(self) -> None:
        with self._slot:
            self.monitor.herkalibreer()

    def gemeten_kss(self, venster_s: float = 120.0) -> Optional[float]:
        """Gemiddelde gemeten KSS over de laatste 2 minuten, of None."""
        grens = datetime.now().astimezone() - timedelta(seconds=venster_s)
        recent = [k for t, k in list(self.recente_kss) if t >= grens]
        return sum(recent) / len(recent) if len(recent) >= 30 else None

    # ------------------------------------------------------------------
    def _open_camera(self) -> bool:
        from .camera import CameraFout, open_camera

        if self._cap is not None:
            return True
        if time.monotonic() - self._camera_fout_t < CAMERA_OPNIEUW_S:
            return False
        try:
            self._cap = open_camera(self.camera_index)
            self.camera_fout = None
            return True
        except CameraFout as e:
            self.camera_fout = str(e)
            self._camera_fout_t = time.monotonic()
            return False

    def _sluit_camera(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def _detector_klaar(self):
        if self._detector is None:
            from .gezicht import GezichtsDetector

            self._detector = GezichtsDetector(model_pad())
        return self._detector

    def stap(self) -> Frame:
        """Leest één camerabeeld en verwerkt het (als het tijd is)."""
        with self._slot:
            if self.gepauzeerd:
                self._sluit_camera()
                return Frame(None, None, self.toestand)
            if self.gepauzeerd_tot is not None:  # pauze voorbij
                self.gepauzeerd_tot = None
            if not self._open_camera():
                return Frame(None, None, self.toestand)
            ok, beeld = self._cap.read()
            if not ok or beeld is None:
                self._sluit_camera()
                self._camera_fout_t = time.monotonic() - CAMERA_OPNIEUW_S + 5
                return Frame(None, None, self.toestand)

            nu = time.monotonic()
            punten = None
            if nu - self._vorige_verwerking >= self.min_interval:
                self._vorige_verwerking = nu
                meting, punten = self._detector_klaar().verwerk(beeld, int((nu - self._start) * 1000))
                t = nu - self._start
                self.toestand = self.monitor.update(t, meting)
                if self.toestand.status == METEN and self.toestand.score is not None:
                    self.recente_kss.append((datetime.now().astimezone(), kss_uit_score(self.toestand.score)))
                if self.melder is not None:
                    n = len(self.melder.verstuurd)
                    self.melder.verwerk(t, self.toestand.niveau, self.toestand.gebeurtenissen)
                    if len(self.melder.verstuurd) > n:
                        self.laatste_melding = (nu, self.melder.verstuurd[-1][1])
                if nu - self._vorige_log >= self.inst.logboek_interval_s:
                    self._vorige_log = nu
                    self.logboek.schrijf(self.toestand)
                if nu - self._vorige_opslag >= self.inst.profiel_opslaan_interval_s:
                    self._vorige_opslag = nu
                    self.sla_profiel_op()
            return Frame(beeld, punten, self.toestand)

    def sla_profiel_op(self) -> None:
        nieuw = self.monitor.nieuw_profiel()
        if nieuw is not None:
            try:
                profiel_mod.opslaan(self.ppad, nieuw)
            except OSError as e:
                print(f"Kon profiel niet opslaan: {e}", file=sys.stderr)

    def sluit(self) -> None:
        with self._slot:
            self.sla_profiel_op()
            self.logboek.sluit()
            self._sluit_camera()
            if self._detector is not None:
                self._detector.sluit()
                self._detector = None
