"""Nepgezicht-generator voor tests: 30 beelden per seconde."""

from __future__ import annotations

import random
from typing import Iterator, Optional

from vermoeidheidsmonitor.kenmerken import Gezichtsmeting

FPS = 30
DT = 1.0 / FPS
OPEN_EAR = 0.30
OPEN_KNIPPER = 0.12


def meting(sluiting: float = 0.0, mond: float = 0.1, pitch: float = 0.0, yaw: float = 0.0) -> Gezichtsmeting:
    """Gezicht met ogen voor `sluiting` (0..1) dicht."""
    ear = OPEN_EAR * (1.0 - 0.65 * sluiting)
    knipper = OPEN_KNIPPER + (0.95 - OPEN_KNIPPER) * sluiting
    return Gezichtsmeting(ear=ear, knippermaat=knipper, mond_open=mond, pitch=pitch, yaw=yaw)


def stroom(
    duur_s: float,
    start_t: float = 0.0,
    knipper_per_min: float = 15.0,
    knipperduur_s: float = 0.15,
    half_dicht_fractie: float = 0.0,
    half_dicht: float = 0.85,
    seed: int = 1,
) -> Iterator[tuple[float, Optional[Gezichtsmeting]]]:
    """Genereert (t, meting). Uitgerust: korte knipperingen, verder open ogen.

    `half_dicht_fractie` = deel van de tijd dat de ogen grotendeels dicht hangen
    (zoals bij slaperigheid).
    """
    rnd = random.Random(seed)
    n = int(duur_s * FPS)
    interval = 60.0 / knipper_per_min
    volgende_knipper = start_t + rnd.uniform(0.5, interval)
    knipper_tot = -1.0
    zwaar_tot = -1.0
    for i in range(n):
        t = start_t + i * DT
        if t >= volgende_knipper:
            knipper_tot = t + knipperduur_s
            volgende_knipper = t + interval * rnd.uniform(0.7, 1.3)
        if half_dicht_fractie > 0 and t >= zwaar_tot and rnd.random() < half_dicht_fractie / (FPS * 1.0):
            zwaar_tot = t + 1.0
        if t < knipper_tot:
            s = 1.0
        elif t < zwaar_tot:
            s = half_dicht
        else:
            s = rnd.uniform(0.0, 0.08)
        yield t, meting(s)
