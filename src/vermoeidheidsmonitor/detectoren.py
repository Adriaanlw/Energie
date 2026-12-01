"""Detectoren voor knipperen, PERCLOS, geeuwen en knikken.

Elke detector krijgt per camerabeeld een tijd (seconden) en een waarde, of
`None` als er geen (betrouwbaar) gezicht in beeld is. Bij `None` wordt een
lopende gebeurtenis afgebroken in plaats van verkeerd geteld.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Optional

from .referentie import RollendVenster

# Maximale tijd tussen twee beelden die nog als "doorlopend" meetelt.
MAX_STAP_S = 0.25


@dataclass(frozen=True)
class Knipper:
    start: float
    duur: float


class KnipperDetector:
    """Herkent knipperingen en 'ogen lang dicht' met hysterese."""

    def __init__(self, dicht: float, open_: float, max_knipper_s: float, bewaar_s: float = 600.0):
        self.dicht = dicht
        self.open = open_
        self.max_knipper_s = max_knipper_s
        self.bewaar_s = bewaar_s
        self.knipperingen: deque[Knipper] = deque()
        self.lang_dicht: deque[float] = deque()  # starttijden
        self._dicht_sinds: Optional[float] = None
        self._lang_gemeld = False
        self._vorige_t: Optional[float] = None

    @property
    def is_dicht(self) -> bool:
        return self._dicht_sinds is not None

    def update(self, t: float, sluiting: Optional[float]) -> list[str]:
        """Geeft gebeurtenissen terug: 'knipper' en/of 'lang_dicht'."""
        gebeurtenissen: list[str] = []
        onderbroken = self._vorige_t is not None and t - self._vorige_t > MAX_STAP_S
        if sluiting is None or onderbroken:
            self._dicht_sinds = None
            self._lang_gemeld = False
        self._vorige_t = None if sluiting is None else t
        if sluiting is None:
            return gebeurtenissen

        if self._dicht_sinds is None:
            if sluiting >= self.dicht:
                self._dicht_sinds = t
                self._lang_gemeld = False
        else:
            duur = t - self._dicht_sinds
            if sluiting <= self.open:
                if duur <= self.max_knipper_s:
                    self.knipperingen.append(Knipper(self._dicht_sinds, max(duur, 1 / 60)))
                    gebeurtenissen.append("knipper")
                self._dicht_sinds = None
            elif duur > self.max_knipper_s and not self._lang_gemeld:
                self.lang_dicht.append(self._dicht_sinds)
                self._lang_gemeld = True
                gebeurtenissen.append("lang_dicht")

        grens = t - self.bewaar_s
        while self.knipperingen and self.knipperingen[0].start < grens:
            self.knipperingen.popleft()
        while self.lang_dicht and self.lang_dicht[0] < grens:
            self.lang_dicht.popleft()
        return gebeurtenissen

    def _recent(self, t: float, venster_s: float) -> list[Knipper]:
        return [k for k in self.knipperingen if k.start >= t - venster_s]

    def per_minuut(self, t: float, venster_s: float = 60.0, gemeten_s: Optional[float] = None) -> float:
        """Knipperingen per minuut; `gemeten_s` corrigeert voor tijd zonder gezicht."""
        duur = venster_s if gemeten_s is None else max(gemeten_s, 1.0)
        return len(self._recent(t, venster_s)) * 60.0 / duur

    def gemiddelde_duur(self, t: float, venster_s: float = 120.0) -> Optional[float]:
        recent = self._recent(t, venster_s)
        if len(recent) < 3:
            return None
        return sum(k.duur for k in recent) / len(recent)

    def aantal_lang_dicht(self, t: float, venster_s: float = 300.0) -> int:
        return sum(1 for s in self.lang_dicht if s >= t - venster_s)


class Perclos:
    """Tijdgewogen fractie van de tijd dat de ogen >= 80% dicht zijn."""

    def __init__(self, venster_s: float, drempel: float):
        self.venster_s = venster_s
        self.drempel = drempel
        self._data: deque[tuple[float, float, bool]] = deque()  # (t, dt, dicht)
        self._vorige_t: Optional[float] = None
        self._vorige_dicht = False

    def update(self, t: float, sluiting: Optional[float]) -> None:
        if sluiting is None:
            self._vorige_t = None
        else:
            if self._vorige_t is not None:
                dt = t - self._vorige_t
                if 0 < dt <= MAX_STAP_S:
                    self._data.append((t, dt, self._vorige_dicht))
            self._vorige_t = t
            self._vorige_dicht = sluiting >= self.drempel
        grens = t - self.venster_s
        while self._data and self._data[0][0] < grens:
            self._data.popleft()

    def gemeten_s(self) -> float:
        return sum(dt for _, dt, _ in self._data)

    def waarde(self) -> Optional[float]:
        totaal = self.gemeten_s()
        if totaal <= 0:
            return None
        return sum(dt for _, dt, d in self._data if d) / totaal


class GeeuwDetector:
    def __init__(self, drempel: float, einde: float, min_s: float, bewaar_s: float = 900.0):
        self.drempel = drempel
        self.einde = einde
        self.min_s = min_s
        self.bewaar_s = bewaar_s
        self.geeuwen: deque[float] = deque()
        self._open_sinds: Optional[float] = None
        self._geteld = False
        self._vorige_t: Optional[float] = None

    def update(self, t: float, mond_open: Optional[float]) -> list[str]:
        gebeurtenissen: list[str] = []
        onderbroken = self._vorige_t is not None and t - self._vorige_t > MAX_STAP_S
        if mond_open is None or onderbroken:
            self._open_sinds = None
            self._geteld = False
        self._vorige_t = None if mond_open is None else t
        if mond_open is None:
            return gebeurtenissen

        if self._open_sinds is None:
            if mond_open >= self.drempel:
                self._open_sinds = t
                self._geteld = False
        elif mond_open <= self.einde:
            self._open_sinds = None
        elif not self._geteld and t - self._open_sinds >= self.min_s:
            self.geeuwen.append(self._open_sinds)
            self._geteld = True
            gebeurtenissen.append("geeuw")

        while self.geeuwen and self.geeuwen[0] < t - self.bewaar_s:
            self.geeuwen.popleft()
        return gebeurtenissen

    def aantal(self, t: float, venster_s: float = 300.0) -> int:
        return sum(1 for s in self.geeuwen if s >= t - venster_s)


class KnikDetector:
    """Hoofd zakt snel weg (of schiet omhoog) en komt binnen enkele seconden terug.

    De uitslag wordt gemeten t.o.v. de mediaan van de laatste 30 s, zodat
    een andere zithouding geen knik oplevert. Beide richtingen tellen, omdat
    de richting per camerastand kan verschillen.
    """

    def __init__(
        self,
        drempel: float,
        terug: float,
        min_s: float,
        max_s: float,
        mediaan_venster_s: float,
        bewaar_s: float = 900.0,
    ):
        self.drempel = drempel
        self.terug = terug
        self.min_s = min_s
        self.max_s = max_s
        self.bewaar_s = bewaar_s
        self.knikken: deque[float] = deque()
        self._houding = RollendVenster(mediaan_venster_s)
        # Lange termijn (15 min, 1 waarde per seconde): je gewone "naar het scherm kijken"-houding.
        self._houding_lang = RollendVenster(15 * 60)
        self._lang_t = -1e9
        self._lang_mediaan: Optional[float] = None
        self._mediaan: Optional[float] = None
        self._mediaan_t = -1e9
        self._uitslag_sinds: Optional[float] = None
        self._vorige_t: Optional[float] = None

    def update(self, t: float, pitch: Optional[float]) -> list[str]:
        gebeurtenissen: list[str] = []
        onderbroken = self._vorige_t is not None and t - self._vorige_t > 1.0
        if pitch is None or onderbroken:
            self._uitslag_sinds = None
        self._vorige_t = None if pitch is None else t
        if pitch is None:
            return gebeurtenissen

        self._houding.voeg_toe(t, pitch)
        if t - self._lang_t >= 1.0:
            self._lang_t = t
            self._houding_lang.voeg_toe(t, pitch)
            if len(self._houding_lang) % 10 == 0 or self._lang_mediaan is None:
                self._lang_mediaan = self._houding_lang.mediaan()
        if t - self._mediaan_t >= 0.5:
            self._mediaan = self._houding.mediaan()
            self._mediaan_t = t
        if self._mediaan is None or self._houding.duur() < 5.0:
            return gebeurtenissen

        afwijking = abs(pitch - self._mediaan)
        if self._uitslag_sinds is None:
            if afwijking >= self.drempel:
                self._uitslag_sinds = t
        elif afwijking <= self.terug:
            duur = t - self._uitslag_sinds
            if self.min_s <= duur <= self.max_s:
                self.knikken.append(self._uitslag_sinds)
                gebeurtenissen.append("knik")
            # Langer dan max_s weg geweest = andere houding, geen knik.
            self._uitslag_sinds = None

        while self.knikken and self.knikken[0] < t - self.bewaar_s:
            self.knikken.popleft()
        return gebeurtenissen

    def aantal(self, t: float, venster_s: float = 300.0) -> int:
        return sum(1 for s in self.knikken if s >= t - venster_s)

    @property
    def houding(self) -> Optional[float]:
        """Je gewone hoofdhouding: mediaan over het laatste kwartier (of 30 s in het begin), of None.

        Een lange termijn, zodat een minuut naar je telefoon kijken je 'gewone' houding niet verschuift.
        """
        if self._houding_lang.duur() >= 60 and self._lang_mediaan is not None:
            return self._lang_mediaan
        return self._mediaan if self._houding.duur() >= 5.0 else None
