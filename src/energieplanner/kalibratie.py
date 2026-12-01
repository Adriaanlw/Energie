"""Het model persoonlijk maken met de camera en met je eigen inschatting.

Twee soorten metingen
---------------------
1. **Zelfinschatting** (menu "Hoe slaperig voel ik me?", of
   `energieplanner voel 4`): de KSS is per definitie een zelfrapportage, dus dit
   is het beste ijkpunt. Een paar keer per week op wisselende momenten is genoeg.
2. **Camera** (elke 10 seconden). Oogsignalen stijgen vooral vanaf KSS 6-7
   (Ingre e.a. 2006; Åkerstedt e.a. 2010). Een lage camerawaarde betekent dus
   "geen tekenen van slaperigheid" en niet "precies KSS 3". Die lage waarden
   behandelen we als een bovengrens ("hoogstens ~4,5"), niet als exacte waarde.
   Anders zou het model ten onrechte steeds alerter worden.

Wat er geleerd wordt
--------------------
* klokverschuiving (-3 tot +3 uur) en diepte van de middagdip: uit beide bronnen,
  maar alleen als er genoeg informatieve metingen zijn (zelfinschattingen of
  momenten waarop de camera echt slaperigheid zag);
* schaal en verschuiving van de KSS: alleen uit zelfinschattingen.

Met weinig gegevens wordt alles 'gekrompen' naar de standaard.

Live correctie
--------------
* Zie de camera de afgelopen 30 minuten duidelijk slaperigheid (KSS >= 5,5) die
  hoger is dan voorspeld, dan schuift de voorspelling mee.
* Heb je het afgelopen uur zelf een inschatting gegeven, dan telt die.
* De camera maakt de voorspelling nooit alerter (zie hierboven).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from statistics import mean
from typing import Callable, Optional

import numpy as np

from .dag import voorspel_dag
from .model import Kalibratie, Parameters
from .slaap import Episode

KWARTIER = timedelta(minutes=15)
FASE_OFFSETS = np.arange(-3.0, 3.01, 0.25)
CAMERA_ZIET_VANAF = 5.5
CENSUUR_GRENS = CAMERA_ZIET_VANAF  # camera-KSS hieronder = alleen "hoogstens dit", geen exacte waarde
MIN_INFORMATIEF = 12  # kwartieren met slaperigheid of zelfinschattingen
VOLLEDIG_BIJ = 40  # zoveel informatieve metingen -> correctie telt volledig
# Opeenvolgende camerakwartieren lijken sterk op elkaar (geen onafhankelijke metingen).
# Daarom telt de camera per dag hooguit zoveel als 2 eigen inschattingen.
CAMERA_MAX_PER_DAG = 2.0
# Voorkennis (zoals in een Bayesiaanse schatting): een klok wijkt meestal hooguit
# ~1,5 uur af van wat je slaaptijden zeggen, en de middagdip ligt dicht bij de standaard.
# Zonder dit kan ruis in een paar afgeronde KSS-scores een rare uitkomst geven.
VOORKENNIS_GEWICHT = 2.0
FASE_SPREIDING_U = 1.5


def _kss_uit_score(score: float) -> float:
    from vermoeidheidsmonitor.score import kss_uit_score

    return kss_uit_score(score)


# ---------------------------------------------------------------------------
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
                    kss = float(r["kss"]) if r.get("kss") else _kss_uit_score(float(r["score"]))
                    if r.get("iso"):
                        t = datetime.fromisoformat(r["iso"]).astimezone(tz)
                    else:
                        u, m, s = (int(x) for x in r["tijd"].split(":"))
                        t = datetime(d.year, d.month, d.day, u, m, s, tzinfo=tz)
                except (KeyError, ValueError, TypeError):
                    continue
                uit.append((t, kss))
    return uit


def zelf_pad(map_: Path) -> Path:
    return map_ / "zelfinschatting.csv"


def voeg_zelfinschatting_toe(map_: Path, t: datetime, kss: int) -> None:
    if not 1 <= kss <= 9:
        raise ValueError("KSS moet tussen 1 en 9 liggen")
    pad = zelf_pad(map_)
    pad.parent.mkdir(parents=True, exist_ok=True)
    nieuw = not pad.exists()
    with open(pad, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nieuw:
            w.writerow(["tijd", "kss"])
        w.writerow([t.isoformat(timespec="seconds"), kss])


def lees_zelfinschattingen(map_: Path, tz: tzinfo) -> list[tuple[datetime, float]]:
    pad = zelf_pad(map_)
    if not pad.exists():
        return []
    uit = []
    with open(pad, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                t = datetime.fromisoformat(r["tijd"])
                t = t.replace(tzinfo=tz) if t.tzinfo is None else t.astimezone(tz)
                uit.append((t, float(r["kss"])))
            except (KeyError, ValueError):
                continue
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


def _verlies(
    pred: np.ndarray,
    cam: np.ndarray,
    zelf_pred: np.ndarray,
    zelf: np.ndarray,
    a: float,
    b: float,
    cam_gewicht: Optional[np.ndarray] = None,
) -> float:
    p_cam = a + b * pred
    gecensureerd = cam < CENSUUR_GRENS
    fout_cam = np.where(gecensureerd, np.maximum(0.0, p_cam - CENSUUR_GRENS), p_cam - cam)
    g = np.full(len(cam), 0.25) if cam_gewicht is None else cam_gewicht
    fout_zelf = (a + b * zelf_pred) - zelf
    return float(np.sum(g * fout_cam**2) + np.sum(fout_zelf**2))


def _camera_gewichten(kwartieren: list[tuple[datetime, float, int]], tz: tzinfo) -> np.ndarray:
    per_dag: dict[date, int] = {}
    for t, _, _ in kwartieren:
        per_dag[t.astimezone(tz).date()] = per_dag.get(t.astimezone(tz).date(), 0) + 1
    return np.array([CAMERA_MAX_PER_DAG / per_dag[t.astimezone(tz).date()] for t, _, _ in kwartieren])


def kalibreer(
    episodes: list[Episode],
    metingen: list[tuple[datetime, float]],
    tz: tzinfo,
    params: Parameters = Parameters(),
    zelfinschattingen: Optional[list[tuple[datetime, float]]] = None,
) -> KalibratieResultaat:
    zelf = zelfinschattingen or []
    kwartieren = per_kwartier(metingen)
    informatief_cam = sum(1 for _, k, _ in kwartieren if k >= CAMERA_ZIET_VANAF)
    informatief = informatief_cam + len(zelf)
    alle_tijden = [t for t, _, _ in kwartieren] + [t for t, _ in zelf]
    dagen = sorted({t.astimezone(tz).date() for t in alle_tijden})
    uren = len(kwartieren) * 0.25
    if informatief < MIN_INFORMATIEF or len(dagen) < 3:
        return KalibratieResultaat(
            None,
            len(dagen),
            uren,
            None,
            f"Nog te weinig bruikbare metingen: {len(zelf)} eigen inschattingen en {informatief_cam} kwartieren "
            f"waarin de camera slaperigheid zag (samen minstens {MIN_INFORMATIEF} nodig, over 3+ dagen). "
            "Tip: geef een paar keer per dag aan hoe slaperig je je voelt (menu 'Hoe slaperig voel ik me?').",
        )

    cam = np.array([k for _, k, _ in kwartieren])
    cam_g = _camera_gewichten(kwartieren, tz)
    zelf_k = np.array([k for _, k in zelf])
    a_dip = params.dip_amplitude
    dips = (a_dip * 0.5, a_dip, a_dip * 1.5) if a_dip else (None,)
    schaal_leren = len(zelf) >= 10

    beste = None
    for offset in FASE_OFFSETS:
        for dip in dips:
            kal = Kalibratie(fase_correctie_u=float(offset), dip_amplitude=dip)
            curves = {d: voorspel_dag(episodes, d, tz, params, kal, met_banden=False).curve for d in dagen}
            pred = np.array([curves[t.astimezone(tz).date()].kss_op(t) for t, _, _ in kwartieren])
            zp = np.array([curves[t.astimezone(tz).date()].kss_op(t) for t, _ in zelf])
            a, b = 0.0, 1.0
            if schaal_leren and np.std(zp) > 1e-6:
                b, a = np.polyfit(zp, zelf_k, 1)
                b = float(np.clip(b, 0.8, 1.25))
                a = float(np.mean(zelf_k - b * zp))
            fout = _verlies(pred, cam, zp, zelf_k, a, b, cam_g)
            fout += VOORKENNIS_GEWICHT * (((b - 1) / 0.2) ** 2 + (a / 1.5) ** 2)
            fout += VOORKENNIS_GEWICHT * (offset / FASE_SPREIDING_U) ** 2
            if dip is not None and a_dip:
                fout += VOORKENNIS_GEWICHT * ((dip - a_dip) / a_dip) ** 2
            if beste is None or fout < beste[0] - 1e-9:
                beste = (fout, float(offset), dip, a, b, zp)

    fout, offset, dip, a, b, zp = beste
    gewicht = min(1.0, informatief / VOLLEDIG_BIJ)
    gewicht_schaal = min(1.0, len(zelf) / VOLLEDIG_BIJ)  # a en b komen alleen uit eigen inschattingen
    r2 = None
    if len(zelf) >= 5 and np.var(zelf_k) > 0:
        r2 = 1 - float(np.sum((a + b * zp - zelf_k) ** 2)) / float(np.sum((zelf_k - zelf_k.mean()) ** 2))
    kal = Kalibratie(
        fase_correctie_u=offset * gewicht,
        kss_schaal=1 + (b - 1) * gewicht_schaal,
        kss_verschuiving=a * gewicht_schaal,
        dip_amplitude=None if dip is None else a_dip + (dip - a_dip) * gewicht,
        dagen=len(dagen),
        uren=uren,
    )
    tekst = (
        f"Gekalibreerd op {len(zelf)} eigen inschattingen en {uren:.1f} uur camera over {len(dagen)} dagen. "
        f"Je klok loopt ongeveer {abs(offset) * 60:.0f} minuten {'later' if offset > 0 else 'eerder'} "
        f"dan je slaaptijden doen vermoeden (meegewogen voor {gewicht:.0%})."
    )
    if r2 is not None:
        tekst += f" Het model verklaart {max(0.0, r2):.0%} van de verschillen in je eigen inschattingen."
    return KalibratieResultaat(kal, len(dagen), uren, r2, tekst)


def live_correctie(
    metingen: list[tuple[datetime, float]],
    voorspelde_kss: Callable[[datetime], float],
    nu: datetime,
    zelfinschattingen: Optional[list[tuple[datetime, float]]] = None,
    venster: timedelta = timedelta(minutes=30),
) -> Optional[float]:
    """KSS-correctie voor de komende uren, of None als er niets bekend is.

    Een eigen inschatting van het afgelopen uur gaat voor. Anders telt de
    camera alleen als die duidelijk slaperigheid ziet die hoger is dan voorspeld.
    """
    for t, k in sorted(zelfinschattingen or [], reverse=True):
        if nu - timedelta(hours=3) <= t <= nu:
            # Telt het sterkst direct na je inschatting en dooft dan geleidelijk uit.
            verschil = (k - voorspelde_kss(t)) * float(np.exp(-(nu - t).total_seconds() / 7200))
            return verschil if abs(verschil) >= 0.5 else 0.0
    recent = [(t, k) for t, k in metingen if nu - venster <= t <= nu]
    if len(recent) < 60:  # minder dan ~10 minuten echte meting
        return None
    gemeten = mean(k for _, k in recent)
    if gemeten < CAMERA_ZIET_VANAF:
        return 0.0
    verschil = mean(k - voorspelde_kss(t) for t, k in recent)
    return verschil if verschil >= 0.5 else 0.0
