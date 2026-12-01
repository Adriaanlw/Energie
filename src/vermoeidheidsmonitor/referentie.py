"""Persoonlijke referentie: hoe zien JOUW ogen eruit als ze open zijn?

Waarom dit ook werkt als je bij de start al moe bent
----------------------------------------------------
We meten niet "hoe je eruitziet als je uitgerust bent", maar hoe ver je ogen
open gaan op de meest open momenten (het 90e percentiel). Ook iemand die moe
is, heeft tussen het knipperen en wegzakken door nog steeds momenten waarop
de ogen gewoon helemaal open zijn. Moeheid zie je vooral in HOE VAAK en HOE
LANG de ogen (half) dicht zijn, niet in de maximale opening.

Daarnaast wordt de referentie opgeslagen en over meerdere dagen langzaam
bijgewerkt. Een vermoeide sessie mag de opgeslagen waarde maar half zo hard
omlaag trekken als een frisse sessie omhoog. Na een paar dagen weegt één
vermoeide start dus nauwelijks nog mee.
"""

from __future__ import annotations

from collections import deque
from typing import Optional

import numpy as np


class RollendVenster:
    """Houdt (tijd, waarde)-paren bij over de laatste `venster_s` seconden."""

    def __init__(self, venster_s: float):
        self.venster_s = venster_s
        self._data: deque[tuple[float, float]] = deque()

    def voeg_toe(self, t: float, waarde: float) -> None:
        self._data.append((t, waarde))
        grens = t - self.venster_s
        while self._data and self._data[0][0] < grens:
            self._data.popleft()

    def wis(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)

    def duur(self) -> float:
        if len(self._data) < 2:
            return 0.0
        return self._data[-1][0] - self._data[0][0]

    def percentiel(self, p: float) -> Optional[float]:
        if not self._data:
            return None
        return float(np.percentile([w for _, w in self._data], p))

    def mediaan(self) -> Optional[float]:
        return self.percentiel(50.0)


def _combineer(
    sessie: Optional[float], profiel: Optional[float], hoger_is_opener: bool, gewicht: float = 1.0
) -> Optional[float]:
    """Sessiewaarde, maar een "vermoeidere" sessiewaarde telt in het begin maar half mee.

    `gewicht` (1 -> 0) laat het profiel uitdoven: na een paar minuten meten
    vertrouwen we volledig op wat de camera nu ziet. Zo past het zich vanzelf
    aan als je een bril, lenzen of een vieze bril draagt.
    """
    if sessie is None:
        return profiel
    if profiel is None:
        return sessie
    sessie_is_opener = sessie >= profiel if hoger_is_opener else sessie <= profiel
    if sessie_is_opener:
        return sessie
    return sessie + (profiel - sessie) * 0.5 * max(0.0, min(1.0, gewicht))


MAX_DALING = 0.9  # binnen een half uur hooguit 10% lager (bril op/af past zich daarna aan)


class OogReferentie:
    MIN_METINGEN = 30

    def __init__(
        self,
        venster_s: float = 120.0,
        opwarm_s: float = 30.0,
        percentiel: float = 90.0,
        profiel_ear: Optional[float] = None,
        profiel_knipper: Optional[float] = None,
        profiel_uitdoof_s: float = 180.0,
    ):
        self.profiel_uitdoof_s = profiel_uitdoof_s
        self._start_t: Optional[float] = None
        self.opwarm_s = opwarm_s
        self.percentiel = percentiel
        self.profiel_ear = profiel_ear
        self.profiel_knipper = profiel_knipper
        self._ear = RollendVenster(venster_s)
        self._knipper = RollendVenster(venster_s)
        self._cache_t = -1e9
        self._cache: tuple[Optional[float], Optional[float]] = (None, None)
        # Hoogste open-oog-referentie van het laatste half uur: de referentie mag binnen een
        # sessie maar langzaam dalen, zodat langzaam zwaarder wordende oogleden zichtbaar blijven.
        self._hoogste = RollendVenster(30 * 60)
        # Referentiewaarden van deze sessie, voor het profiel (begrensd: de dienst draait wekenlang).
        self.sessie_ear_waarden: deque[float] = deque(maxlen=7200)
        self.sessie_knipper_waarden: deque[float] = deque(maxlen=7200)
        self.na_herkalibratie = False

    def voeg_toe(self, t: float, ear: float, knippermaat: Optional[float]) -> None:
        if self._start_t is None:
            self._start_t = t
        self._ear.voeg_toe(t, ear)
        if knippermaat is not None:
            self._knipper.voeg_toe(t, knippermaat)

    def sta_aanpassing_toe(self) -> None:
        """Na een onderbreking mag de referentie meteen omlaag (andere bril, lenzen)."""
        self._hoogste.wis()

    def herkalibreer(self) -> None:
        """Gebruiker zegt: 'ik ben nu uitgerust, meet opnieuw'."""
        self._ear.wis()
        self._knipper.wis()
        self.profiel_ear = None
        self.profiel_knipper = None
        self.sessie_ear_waarden.clear()
        self.sessie_knipper_waarden.clear()
        self._cache_t = -1e9
        self._start_t = None
        self._hoogste.wis()
        self.na_herkalibratie = True

    VOORLOPIG_S = 5.0

    def _sessie_klaar(self) -> bool:
        return len(self._ear) >= self.MIN_METINGEN and self._ear.duur() >= self.opwarm_s

    def _sessie_voorlopig(self) -> bool:
        """Na 5 s is er al een bruikbare schatting, zodat het verzamelen van
        gegevens voor de score niet hoeft te wachten tot de kalibratie klaar is."""
        return len(self._ear) >= self.MIN_METINGEN and self._ear.duur() >= self.VOORLOPIG_S

    def klaar(self) -> bool:
        return self.profiel_ear is not None or self._sessie_klaar()

    def opwarm_resterend(self) -> float:
        if self.klaar():
            return 0.0
        return max(0.0, self.opwarm_s - self._ear.duur())

    def waarden(self, t: float) -> tuple[Optional[float], Optional[float]]:
        """(ear_open, knipper_open). Max. 2x per seconde herberekend."""
        if t - self._cache_t < 0.5:
            return self._cache
        sessie_ear = sessie_knipper = None
        if self._sessie_voorlopig():
            sessie_ear = self._ear.percentiel(self.percentiel)
            if len(self._knipper) >= self.MIN_METINGEN:
                sessie_knipper = self._knipper.percentiel(100.0 - self.percentiel)
            if self._sessie_klaar():
                # Alleen volledig gekalibreerde waarden tellen mee voor het profiel.
                if sessie_ear is not None:
                    self.sessie_ear_waarden.append(sessie_ear)
                if sessie_knipper is not None:
                    self.sessie_knipper_waarden.append(sessie_knipper)
        verstreken = 0.0 if self._start_t is None else t - self._start_t
        gewicht = 1.0 - verstreken / self.profiel_uitdoof_s if self.profiel_uitdoof_s > 0 else 0.0
        ear = _combineer(sessie_ear, self.profiel_ear, hoger_is_opener=True, gewicht=gewicht)
        if ear is not None and sessie_ear is not None:
            self._hoogste.voeg_toe(t, ear)
            hoogste = self._hoogste.percentiel(100.0)
            if hoogste is not None:
                ear = max(ear, MAX_DALING * hoogste)
        knipper = _combineer(sessie_knipper, self.profiel_knipper, hoger_is_opener=False, gewicht=gewicht)
        self._cache = (ear, knipper)
        self._cache_t = t
        return self._cache

    def sessie_samenvatting(self) -> tuple[Optional[float], Optional[float]]:
        """Representatieve open-oog-waarden van deze hele sessie (mediaan)."""
        ear = float(np.median(self.sessie_ear_waarden)) if self.sessie_ear_waarden else None
        kn = float(np.median(self.sessie_knipper_waarden)) if self.sessie_knipper_waarden else None
        return ear, kn
