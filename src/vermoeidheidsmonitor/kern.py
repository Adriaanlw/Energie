"""De meetlus: camera -> gezicht -> monitor -> logboek/meldingen.

Wordt gebruikt door zowel het venster als de achtergronddienst. De lus is
bestand tegen een camera die even weg is (laptop dicht, ander programma):
dan wacht hij en probeert het later opnieuw.

Besturing (pauze, hervatten, opnieuw meten) gaat via eenvoudige vlaggen die
de lus zelf oppakt. Zo kan een klik in het menu nooit blijven hangen op een
camera die even niet reageert.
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
RUST_NA_GEEN_GEZICHT_S = 10 * 60  # zo lang niemand in beeld: camera uit
RUST_CONTROLES_S = (120, 240, 480, 900)  # zonder invoerdetectie: steeds minder vaak kijken
RUST_KIJK_S = 8.0
KSS_MONSTER_S = 10.0  # één KSS-waarde per 10 seconden bewaren (zoals het logboek)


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
        rusten_als_weg: bool = False,
    ):
        self.map = map_
        self.inst = inst
        self.camera_index = camera
        self.min_interval = 1.0 / max(1.0, max_fps)
        self.max_fps = max_fps
        self.melder = melder
        self.rusten_als_weg = rusten_als_weg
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
        self._vorige_kss_monster = -1e9
        self._basis_dag = datetime.now().date()
        # Besturing via vlaggen (geen slot: de lus pakt ze zelf op).
        self.gepauzeerd_tot: Optional[float] = None  # monotonic; inf = tot hervatten
        self.pauze_reden: Optional[str] = None
        self._herkalibreer_gevraagd = threading.Event()
        # Scherm vergrendeld / slaapt: los van een pauze die jij zelf zet.
        self.scherm_vergrendeld = False
        self.scherm_slaapt = False
        self._was_uit = False
        # Rusten als er lang niemand in beeld is.
        self._laatst_gezicht = time.monotonic()
        self._rust_tot: Optional[float] = None
        self._rust_stap = 0
        self.rust = False
        # Optioneel (Mac): seconden sinds de laatste toets/muisbeweging; zo weten we wanneer je terug bent.
        self.seconden_sinds_invoer = None

        self.toestand: Optional[Toestand] = None
        # (wandklok, KSS) van echte metingen, één per 10 s, voor de live correctie (1 uur).
        self.recente_kss: deque[tuple[datetime, float]] = deque(maxlen=360)
        self.laatste_melding: Optional[tuple[float, str]] = None
        # Gemeten beeldsnelheid
        self._fps_tijden: deque[float] = deque(maxlen=60)

    # ------------------------------------------------------------------
    @property
    def gepauzeerd(self) -> bool:
        tot = self.gepauzeerd_tot
        return tot is not None and time.monotonic() < tot

    @property
    def camera_uit(self) -> bool:
        return self.gepauzeerd or self.scherm_vergrendeld or self.scherm_slaapt

    @property
    def fps(self) -> Optional[float]:
        t = list(self._fps_tijden)
        if len(t) < 10 or t[-1] <= t[0]:
            return None
        return (len(t) - 1) / (t[-1] - t[0])

    def pauzeer(self, minuten: Optional[float], reden: Optional[str] = None) -> None:
        nieuw = float("inf") if minuten is None else time.monotonic() + minuten * 60
        oud = self.gepauzeerd_tot
        # Een tijdelijke pauze van het venster mag een langere pauze van jezelf niet inkorten.
        if reden == "venster" and oud is not None and oud > nieuw and self.pauze_reden != "venster":
            return
        self.gepauzeerd_tot = nieuw
        self.pauze_reden = reden
        self._was_uit = True  # na de pauze direct weer meten, ook als de lus de pauze niet 'zag'

    def hervat(self, alleen_reden: Optional[str] = None) -> None:
        """Hervat; met `alleen_reden` alleen als de pauze die reden had (bijv. 'venster')."""
        if alleen_reden is not None and self.pauze_reden != alleen_reden:
            return
        self.gepauzeerd_tot = None
        self.pauze_reden = None

    def herkalibreer(self) -> None:
        self._herkalibreer_gevraagd.set()

    def gemeten_kss(self, venster_s: float = 120.0) -> Optional[float]:
        """Gemiddelde gemeten KSS over de laatste 2 minuten, of None."""
        grens = datetime.now().astimezone() - timedelta(seconds=venster_s)
        recent = [k for t, k in list(self.recente_kss) if t >= grens]
        return sum(recent) / len(recent) if len(recent) >= 6 else None

    # ------------------------------------------------------------------
    def _open_camera(self) -> bool:
        from .camera import CameraFout, open_camera

        if self._cap is not None:
            return True
        if time.monotonic() - self._camera_fout_t < CAMERA_OPNIEUW_S:
            return False
        try:
            self._cap = open_camera(self.camera_index, fps=self.max_fps)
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

    def _rust_beheer(self, nu: float) -> bool:
        """True = camera nu niet gebruiken (niemand in beeld, we rusten)."""
        if not self.rusten_als_weg:
            return False
        if self._rust_tot is not None:
            invoer = None
            if self.seconden_sinds_invoer is not None:
                try:
                    invoer = self.seconden_sinds_invoer()
                except Exception:
                    invoer = None
            if invoer is not None:
                if invoer > 5:  # nog steeds niemand aan de computer
                    return True
            elif nu < self._rust_tot:
                return True
            # Even kijken of er iemand is.
            self._rust_tot = None
            self._laatst_gezicht = nu - RUST_NA_GEEN_GEZICHT_S + RUST_KIJK_S
        if nu - self._laatst_gezicht >= RUST_NA_GEEN_GEZICHT_S:
            self._sluit_camera()
            wacht = RUST_CONTROLES_S[min(self._rust_stap, len(RUST_CONTROLES_S) - 1)]
            self._rust_stap += 1
            self._rust_tot = nu + wacht
            self.rust = True
            return True
        return False

    def _weer_aan(self, nu: float) -> None:
        """Na een pauze of vergrendeld scherm: direct weer meten (niet eerst rusten)."""
        self._laatst_gezicht = nu
        self._rust_tot = None
        self._rust_stap = 0
        self.rust = False

    def stap(self) -> Frame:
        """Leest één camerabeeld en verwerkt het (als het tijd is)."""
        nu = time.monotonic()
        if self._herkalibreer_gevraagd.is_set():
            self._herkalibreer_gevraagd.clear()
            self.monitor.herkalibreer()
        tot = self.gepauzeerd_tot  # één keer lezen: een pauze die nu binnenkomt niet wegpoetsen
        verlopen = tot is not None and nu >= tot
        if (tot is not None and not verlopen) or self.scherm_vergrendeld or self.scherm_slaapt:
            self._sluit_camera()
            self._was_uit = True
            return Frame(None, None, self.toestand)
        if verlopen and self.gepauzeerd_tot is tot:
            self.gepauzeerd_tot = None
            self.pauze_reden = None
        if self._was_uit:
            self._was_uit = False
            self._weer_aan(nu)
        if self._rust_beheer(nu):
            return Frame(None, None, self.toestand)
        if not self._open_camera():
            return Frame(None, None, self.toestand)
        ok, beeld = self._cap.read()
        if not ok or beeld is None:
            # Eén gemist beeld is normaal; pas na een reeks de camera opnieuw openen.
            self._gemist = getattr(self, "_gemist", 0) + 1
            if self._gemist < 30:
                time.sleep(0.05)
                return Frame(None, None, self.toestand)
            self._gemist = 0
            self._sluit_camera()
            self._camera_fout_t = time.monotonic() - CAMERA_OPNIEUW_S + 5
            return Frame(None, None, self.toestand)

        self._gemist = 0
        nu = time.monotonic()
        punten = None
        if nu - self._vorige_verwerking >= self.min_interval:
            self._vorige_verwerking = nu
            self._fps_tijden.append(nu)
            detector = self._detector_klaar()
            meting, punten = detector.verwerk(beeld, int((nu - self._start) * 1000))
            from .gezicht import TE_DONKER

            self.monitor.te_donker = detector.helderheid < TE_DONKER
            if meting is not None:
                self._laatst_gezicht = nu
                self._rust_stap = 0
                self.rust = False
            t = nu - self._start
            self.monitor.fps = self.fps
            self.toestand = self.monitor.update(t, meting)
            meet = self.toestand.status == METEN and self.toestand.score is not None
            if meet and nu - self._vorige_kss_monster >= KSS_MONSTER_S:
                self._vorige_kss_monster = nu
                self.recente_kss.append((datetime.now().astimezone(), kss_uit_score(self.toestand.score)))
            if self.melder is not None:
                n = len(self.melder.verstuurd)
                # Alleen melden op basis van een echte, actuele meting (niet als je weg bent).
                self.melder.verwerk(t, self.toestand.niveau if meet else None, self.toestand.gebeurtenissen)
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
                # De dienst draait wekenlang: begin elke dag een nieuwe 'sessie' met het
                # opgeslagen profiel als basis, zodat het ook zonder herstart blijft leren.
                vandaag = datetime.now().date()
                if vandaag != self._basis_dag:
                    self._basis_dag = vandaag
                    self.monitor.nieuwe_basis(nieuw)
            except OSError as e:
                print(f"Kon profiel niet opslaan: {e}", file=sys.stderr)

    def sluit(self) -> None:
        self.sla_profiel_op()
        self.logboek.sluit()
        self._sluit_camera()
        if self._detector is not None:
            self._detector.sluit()
            self._detector = None
