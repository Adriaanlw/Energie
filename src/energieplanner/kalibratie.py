"""Het model persoonlijk maken met metingen van de vermoeidheidsmonitor.

De monitor schrijft elke 10 seconden een geschatte KSS weg. Hier vergelijken we
die metingen met wat het model voorspelde, en leren we twee dingen:

1. Fasecorrectie: loopt jouw klok eerder of later dan je slaaptijden doen vermoeden?
   (we proberen verschuivingen van -3 tot +3 uur en kiezen de beste)
2. Schaal en verschuiving: hoe verhouden de model-KSS en jouw gemeten KSS zich?

Met weinig gegevens is zo'n schatting onbetrouwbaar. Daarom wordt hij
'gekrompen' naar de standaard: pas na ongeveer 40 uur meting telt de
correctie volledig mee. Dat voorkomt dat één rare dag alles scheeftrekt.

Live correctie: als je de afgelopen 30 minuten aantoonbaar slaperiger (of
alerter) bent dan voorspeld, schuift de voorspelling voor de komende uren
mee. Het effect dooft uit binnen een paar uur.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from statistics import mean
from typing import Optional

import numpy as np

from .dag import voorspel_dag
from .model import Kalibratie, Parameters
from .slaap import Episode

KWARTIER = timedelta(minutes=15)
MIN_DAGEN = 5
MIN_UREN = 6.0
VOLLEDIG_UREN = 40.0
FASE_OFFSETS = np.arange(-3.0, 3.01, 0.25)


def _kss_uit_score(score: float) -> float:
    punten = ((0.0, 3.0), (35.0, 5.5), (60.0, 7.0), (100.0, 9.0))
    s = max(0.0, min(100.0, score))
    for (x0, y0), (x1, y1) in zip(punten, punten[1:]):
        if s <= x1:
            return y0 + (y1 - y0) * (s - x0) / (x1 - x0)
    return 9.0


def lees_monitor(map_: Path, tz: tzinfo, vanaf: Optional[date] = None) -> list[tuple[datetime, float]]:
    """(tijd, KSS) uit de dagbestanden van de monitor; alleen echte metingen."""
    uit: list[tuple[datetime, float]] = []
    if not map_ or not Path(map_).exists():
        return uit
    for bestand in sorted(Path(map_).glob("*.csv")):
        try:
            d = date.fromisoformat(bestand.stem)
        except ValueError:
            continue
        if vanaf and d < vanaf:
            continue
        with open(bestand, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("status") != "meten":
                    continue
                try:
                    u, m, s = (int(x) for x in r["tijd"].split(":"))
                    kss = float(r["kss"]) if r.get("kss") else _kss_uit_score(float(r["score"]))
                except (KeyError, ValueError):
                    continue
                uit.append((datetime(d.year, d.month, d.day, u, m, s, tzinfo=tz), kss))
    return uit


def per_kwartier(metingen: list[tuple[datetime, float]]) -> list[tuple[datetime, float, int]]:
    """Middelt metingen per kwartier (minder ruis). Alleen kwartieren met >= 5 min data."""
    bakken: dict[datetime, list[float]] = {}
    for t, k in metingen:
        sleutel = t.replace(minute=(t.minute // 15) * 15, second=0, microsecond=0)
        bakken.setdefault(sleutel, []).append(k)
    return [(t + KWARTIER / 2, mean(v), len(v)) for t, v in sorted(bakken.items()) if len(v) >= 30]


@dataclass(frozen=True)
class KalibratieResultaat:
    kalibratie: Optional[Kalibratie]
    dagen: int
    uren: float
    verklaarde_variantie: Optional[float]
    melding: str


def kalibreer(
    episodes: list[Episode], metingen: list[tuple[datetime, float]], tz: tzinfo, params: Parameters = Parameters()
) -> KalibratieResultaat:
    kwartieren = per_kwartier(metingen)
    dagen = sorted({t.date() for t, _, _ in kwartieren})
    uren = len(kwartieren) * 0.25
    if len(dagen) < MIN_DAGEN or uren < MIN_UREN:
        return KalibratieResultaat(
            None,
            len(dagen),
            uren,
            None,
            f"Nog te weinig metingen: {len(dagen)} dagen / {uren:.1f} uur "
            f"(nodig: {MIN_DAGEN} dagen en {MIN_UREN:.0f} uur).",
        )

    # Per offset de modelwaarden op de meetmomenten.
    obs = np.array([k for _, k, _ in kwartieren])
    beste = None
    dips = (0.5, 1.0, 1.5) if params.dip_amplitude else (None,)
    combinaties = [(float(o), dip) for o in FASE_OFFSETS for dip in dips]
    for offset, dip in combinaties:
        kal = Kalibratie(fase_correctie_u=offset, dip_amplitude=dip)
        model = []
        for d in dagen:
            v = voorspel_dag(episodes, d, tz, params, kal, met_banden=False)
            model += [v.curve.kss_op(t) for t, _, _ in kwartieren if t.date() == d]
        x = np.array(model)
        if np.std(x) < 1e-6:
            continue
        b, a = np.polyfit(x, obs, 1)
        b = float(np.clip(b, 0.5, 1.5))
        a = float(np.mean(obs - b * x))
        fout = float(np.sum((obs - (a + b * x)) ** 2))
        if beste is None or fout < beste[0]:
            beste = (fout, offset, a, b, dip)
    if beste is None:
        return KalibratieResultaat(None, len(dagen), uren, None, "Kon geen kalibratie berekenen.")

    fout, offset, a, b, dip = beste
    gewicht = min(1.0, uren / VOLLEDIG_UREN)
    totaal = float(np.sum((obs - obs.mean()) ** 2))
    r2 = 1 - fout / totaal if totaal > 0 else None
    kal = Kalibratie(
        fase_correctie_u=offset * gewicht,
        kss_schaal=1 + (b - 1) * gewicht,
        kss_verschuiving=a * gewicht,
        dip_amplitude=None if dip is None else params.dip_amplitude + (dip - params.dip_amplitude) * gewicht,
        dagen=len(dagen),
        uren=uren,
    )
    tekst = (
        f"Gekalibreerd op {len(dagen)} dagen / {uren:.1f} uur meting. "
        f"Je klok loopt {abs(offset):.2f} uur {'later' if offset > 0 else 'eerder'} dan je slaaptijden "
        f"doen vermoeden (meegewogen voor {gewicht:.0%})."
    )
    if r2 is not None:
        tekst += f" Het model verklaart {max(0.0, r2):.0%} van de schommelingen in je metingen."
    return KalibratieResultaat(kal, len(dagen), uren, r2, tekst)


def live_correctie(
    metingen: list[tuple[datetime, float]], voorspelde_kss, nu: datetime, venster: timedelta = timedelta(minutes=30)
) -> Optional[float]:
    """Gemiddeld verschil (gemeten - voorspeld) in de laatste 30 minuten, of None.

    `voorspelde_kss` is een functie tijd -> KSS. Kleine verschillen (< 0,5) negeren
    we: dat is ruis.
    """
    recent = [(t, k) for t, k in metingen if nu - venster <= t <= nu]
    if len(recent) < 60:  # minder dan ~10 minuten echte meting
        return None
    verschil = mean(k - voorspelde_kss(t) for t, k in recent)
    return verschil if abs(verschil) >= 0.5 else 0.0
