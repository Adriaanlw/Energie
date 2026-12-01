"""Het hart van het programma: van metingen per beeld naar een toestand.

Bevat geen camera- of schermcode, zodat alles met nepdata te testen is.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median
from typing import Optional

from . import profiel as profiel_mod
from .detectoren import GeeuwDetector, KnikDetector, KnipperDetector, Perclos
from .instellingen import Instellingen
from .kenmerken import Gezichtsmeting, oogsluiting
from .referentie import OogReferentie
from .score import ALERT, ScoreVolger, Signalen, bijdragen, ruwe_score

# Statussen
METEN = "meten"
KALIBREREN = "kalibreren"
GEEN_GEZICHT = "geen gezicht"
HOOFD_GEDRAAID = "hoofd gedraaid"
TE_WEINIG_DATA = "te weinig gegevens"
TE_DONKER = "te donker"


@dataclass
class Toestand:
    t: float
    status: str
    sluiting: Optional[float] = None
    score: Optional[float] = None
    niveau: Optional[str] = None
    signalen: Optional[Signalen] = None
    bijdragen: dict[str, float] = field(default_factory=dict)
    knipper_per_min: Optional[float] = None
    opwarm_resterend: float = 0.0
    gebeurtenissen: list[str] = field(default_factory=list)


class Monitor:
    def __init__(self, instellingen: Instellingen, profiel: Optional[profiel_mod.Profiel] = None):
        self.inst = instellingen
        self.basis_profiel = profiel or profiel_mod.Profiel()
        i = instellingen
        self.referentie = OogReferentie(
            venster_s=i.referentie_venster_s,
            opwarm_s=i.referentie_opwarm_s,
            percentiel=i.referentie_percentiel,
            profiel_uitdoof_s=i.profiel_uitdoof_s,
            profiel_ear=self.basis_profiel.ear_open,
            profiel_knipper=self.basis_profiel.knipper_open,
        )
        self.knipper = KnipperDetector(i.dicht_drempel, i.open_drempel, i.max_knipper_s)
        self.perclos = Perclos(i.perclos_venster_s, i.perclos_drempel)
        self.geeuw = GeeuwDetector(i.geeuw_drempel, i.geeuw_einde_drempel, i.geeuw_min_s)
        self.knik = KnikDetector(
            i.knik_drempel_graden, i.knik_terug_graden, i.knik_min_s, i.knik_max_s, i.knik_mediaan_venster_s
        )
        self.score = ScoreVolger(i.score_tijdconstante_s, i.grens_licht, i.grens_moe, i.hysterese)

        self.gezicht_gezien_s = 0.0
        self._vorige_t: Optional[float] = None
        self._laatst_gezicht: Optional[float] = None
        self._score_t = -1e9
        self._frequentie_t: Optional[float] = None
        self._frisse_frequenties: list[float] = []
        self._laatste: Optional[Toestand] = None
        self.fps: Optional[float] = None  # gemeten beelden per seconde (door de meetlus gezet)

    # ------------------------------------------------------------------
    @property
    def normale_knipperfrequentie(self) -> float:
        return self.basis_profiel.knipper_per_min or self.inst.standaard_knipper_per_min

    def nieuwe_basis(self, profiel: profiel_mod.Profiel) -> None:
        """Nieuw opgeslagen profiel wordt de basis; sessiestatistieken beginnen opnieuw."""
        self.basis_profiel = profiel
        r = self.referentie
        r.profiel_ear = profiel.ear_open
        r.profiel_knipper = profiel.knipper_open
        r.sessie_ear_waarden.clear()
        r.sessie_knipper_waarden.clear()
        r.na_herkalibratie = False
        self.gezicht_gezien_s = 0.0
        self._frisse_frequenties.clear()

    def herkalibreer(self) -> None:
        """'Ik ben nu uitgerust': begin opnieuw met meten van je open ogen."""
        self.referentie.herkalibreer()
        self.score.reset()
        self._score_t = -1e9

    def nieuw_profiel(self) -> Optional[profiel_mod.Profiel]:
        """Profiel inclusief deze sessie, of None als de sessie te kort was."""
        if self.gezicht_gezien_s < self.inst.min_sessie_voor_profiel_s:
            return None
        ear, kn = self.referentie.sessie_samenvatting()
        if ear is None:
            return None
        kpm = median(self._frisse_frequenties) if len(self._frisse_frequenties) >= 3 else None
        return profiel_mod.bijgewerkt(
            self.basis_profiel, ear, kn, kpm, na_herkalibratie=self.referentie.na_herkalibratie
        )

    # ------------------------------------------------------------------
    te_donker: bool = False  # gezet door de meetlus als het camerabeeld te donker is

    def update(self, t: float, meting: Optional[Gezichtsmeting]) -> Toestand:
        gebeurtenissen: list[str] = []

        if meting is None and self._laatst_gezicht is not None and t - self._laatst_gezicht > 60:
            # Even weg geweest (bril gepakt, lenzen in): de referentie mag zich dan direct aanpassen.
            self.referentie.sta_aanpassing_toe()
        if meting is not None:
            if self._vorige_t is not None and self._laatst_gezicht == self._vorige_t:
                self.gezicht_gezien_s += min(t - self._vorige_t, 0.25)
            self._laatst_gezicht = t
        self._vorige_t = t

        ogen_meetbaar = meting is not None and (
            meting.yaw is None or abs(meting.yaw) <= self.inst.max_hoofddraaiing_graden
        )
        # Naar beneden kijken (toetsenbord, telefoon) laat de ogen dichter lijken dan ze zijn.
        # Bij een grote afwijking van je gewone hoofdhouding meten we de ogen even niet.
        houding = self.knik.houding
        if ogen_meetbaar and meting.pitch is not None and houding is not None:
            if abs(meting.pitch - houding) > self.inst.max_hoofdkanteling_graden:
                ogen_meetbaar = False

        sluiting: Optional[float] = None
        if ogen_meetbaar:
            assert meting is not None
            self.referentie.voeg_toe(t, meting.ear, meting.knippermaat)
            ear_open, knipper_open = self.referentie.waarden(t)
            if ear_open is not None:
                sluiting = oogsluiting(
                    meting,
                    ear_open,
                    knipper_open,
                    self.inst.gesloten_ear_verhouding,
                    self.inst.knippermaat_gewicht,
                )

        gebeurtenissen += self.knipper.update(t, sluiting)
        self.perclos.update(t, sluiting)
        gebeurtenissen += self.geeuw.update(t, meting.mond_open if meting else None)
        gebeurtenissen += self.knik.update(t, meting.pitch if meting else None)

        # Status
        if meting is None and self.te_donker:
            status = TE_DONKER
        elif meting is None:
            weg = self._laatst_gezicht is None or t - self._laatst_gezicht >= self.inst.geen_gezicht_s
            status = GEEN_GEZICHT if weg else METEN
        elif not ogen_meetbaar:
            status = HOOFD_GEDRAAID
        elif not self.referentie.klaar():
            status = KALIBREREN
        else:
            status = METEN

        vorige = self._laatste
        toestand = Toestand(
            t=t,
            status=status,
            sluiting=sluiting,
            opwarm_resterend=self.referentie.opwarm_resterend(),
            gebeurtenissen=gebeurtenissen,
        )

        # Score 1x per seconde
        if t - self._score_t >= 1.0:
            self._score_t = t
            self._bereken_score(t, toestand)
        elif vorige is not None:
            toestand.score = vorige.score
            toestand.niveau = vorige.niveau
            toestand.signalen = vorige.signalen
            toestand.bijdragen = vorige.bijdragen
            toestand.knipper_per_min = vorige.knipper_per_min
            if vorige.status == TE_WEINIG_DATA and status == METEN:
                toestand.status = TE_WEINIG_DATA

        self._laatste = toestand
        return toestand

    def _bereken_score(self, t: float, toestand: Toestand) -> None:
        gemeten = self.perclos.gemeten_s()
        perclos = self.perclos.waarde()
        if not self.referentie.klaar() or perclos is None or gemeten < self.inst.perclos_min_meting_s:
            if toestand.status == METEN:
                toestand.status = TE_WEINIG_DATA
            toestand.score = self.score.score
            toestand.niveau = self.score.niveau
            return

        kpm = self.knipper.per_minuut(t, self.inst.perclos_venster_s, gemeten_s=gemeten)
        # Knipperduur is bij een lage beeldsnelheid (donker, trage webcam) onbetrouwbaar.
        betrouwbaar = self.fps is None or self.fps >= self.inst.min_fps_knipperduur
        signalen = Signalen(
            perclos=perclos,
            gem_knipperduur=self.knipper.gemiddelde_duur(t) if betrouwbaar else None,
            knipper_verhouding=kpm / self.normale_knipperfrequentie,
            geeuwen_5min=self.geeuw.aantal(t),
            knikken_5min=self.knik.aantal(t),
            lang_dicht_5min=self.knipper.aantal_lang_dicht(t),
        )
        score = self.score.update(t, ruwe_score(signalen, self.inst.gevoeligheid))

        toestand.signalen = signalen
        toestand.bijdragen = bijdragen(signalen)
        toestand.knipper_per_min = kpm
        toestand.score = score
        toestand.niveau = self.score.niveau

        # Normale knipperfrequentie leren: alleen uit minuten waarin je fris bent.
        if self._frequentie_t is None:
            self._frequentie_t = t
        elif t - self._frequentie_t >= 60.0:
            self._frequentie_t = t
            if self.score.niveau == ALERT and gemeten >= 0.8 * self.inst.perclos_venster_s:
                self._frisse_frequenties.append(kpm)
