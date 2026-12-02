"""Wekplan voor de komende weken: je natuurlijke ritme, behalve waar je agenda iets anders vraagt.

Idee
----
* Zonder verplichtingen is het doel je natuurlijke wektijd: het midden van je
  slaap volgens je chronotype (MSFsc) plus de helft van je slaapbehoefte
  (die we schatten met het weekgemiddelde, zodat beide gecorrigeerd zijn).
* Heb je ergens vroeg een verplichting, dan moet je die dag uiterlijk om
  (begin - voorbereidingstijd) op.
* Je klok kan per dag maar beperkt verschuiven. Daarom plant de planner
  vooruit: moet je over twee weken om 7:00 op terwijl je nu om 9:00 opstaat,
  dan begint hij een paar dagen vooraf met elke dag een half uur eerder.
  Na een drukke periode schuift hij weer terug naar je natuurlijke tijd,
  hooguit een uur per dag later.
* Zo voorkomt hij ook een te groot verschil tussen werk- en vrije dagen
  (sociale jetlag).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

from .agenda import Verplichting
from .chronotype import tijd_tekst

VERVROEGEN_PER_DAG = 0.5  # comfortabel met ochtendlicht; 1 uur kan, maar is zwaar
VERLATEN_PER_DAG = 1.0


@dataclass(frozen=True)
class PlanDag:
    datum: date
    wektijd: float  # uren na middernacht
    bedtijd: float  # lichten uit, uren na middernacht van de avond ervoor (23:00 = -1)
    verplichting: Optional[Verplichting]
    reden: str


def natuurlijke_wektijd(msfsc: Optional[float], slaapbehoefte_u: float, gewoonte_wakker: float) -> float:
    if msfsc is None:
        return gewoonte_wakker
    return msfsc + slaapbehoefte_u / 2


def maak_wekplan(
    start: date,
    dagen: int,
    natuurlijk: float,
    eerste_verplichting: dict[date, Verplichting],
    voorbereiding_min: int = 60,
    slaapbehoefte_u: float = 8.0,
    inslaaptijd_min: int = 15,
    huidige_wektijd: Optional[float] = None,
    uiterlijk: Optional[dict[date, tuple[float, str]]] = None,
) -> list[PlanDag]:
    """uiterlijk: per dag de laatste gezonde wektijd (en waarom), ook op vrije dagen."""
    datums = [start + timedelta(days=i) for i in range(dagen)]
    uiterlijk = uiterlijk or {}
    doel = [min(natuurlijk, uiterlijk[d][0]) if d in uiterlijk else natuurlijk for d in datums]
    nodig: list[Optional[float]] = []
    for d in datums:
        v = eerste_verplichting.get(d)
        if v is None:
            nodig.append(None)
        else:
            # Uren na middernacht van díe dag (ook als de afspraak na middernacht valt).
            middernacht = datetime(d.year, d.month, d.day, tzinfo=v.start.tzinfo)
            nodig.append((v.start - middernacht).total_seconds() / 3600 - voorbereiding_min / 60)

    # Achteruit: op tijd beginnen met vervroegen voor een vroege verplichting.
    plan = list(doel)
    volgende: Optional[float] = None
    for i in range(len(datums) - 1, -1, -1):
        w = doel[i]
        if nodig[i] is not None:
            w = min(w, nodig[i])
        if volgende is not None:
            w = min(w, volgende + VERVROEGEN_PER_DAG)
        plan[i] = w
        volgende = w

    # Vooruit: niet meer dan een uur per dag later, en vanaf de huidige wektijd.
    vorige = huidige_wektijd
    for i in range(len(datums)):
        if vorige is not None:
            plan[i] = min(plan[i], vorige + VERLATEN_PER_DAG)
        vorige = plan[i]

    def bindend(j: int) -> bool:
        return nodig[j] is not None and abs(plan[j] - nodig[j]) < 1e-6

    uit = []
    for i, d in enumerate(datums):
        w = plan[i]
        v = eerste_verplichting.get(d)
        if bindend(i):
            reden = f"{v.titel} om {v.start:%H:%M}" if v.titel != "werkdag" else "werkdag (je gewone tijd)"
        elif doel[i] < natuurlijk - 1e-6 and abs(w - doel[i]) < 1e-6:
            reden = uiterlijk[d][1]
        elif w < doel[i] - 1e-6:
            komend = next((j for j in range(i + 1, len(datums)) if bindend(j)), None)
            if komend is not None and all(plan[k] >= plan[k + 1] - 1e-6 for k in range(i, komend)):
                vk = eerste_verplichting[datums[komend]]
                if vk.titel == "werkdag" and (datums[komend] - d).days <= 2:
                    reden = "vrij, maar niet te laat: dan blijft je ritme stabiel"
                else:
                    reden = f"geleidelijk eerder, voor {vk.titel} op {datums[komend]:%d-%m} om {vk.start:%H:%M}"
            else:
                reden = "geleidelijk terug naar je natuurlijke ritme"
        else:
            reden = f"natuurlijke wektijd ({tijd_tekst(natuurlijk)})"
        if huidige_wektijd is not None and i == 0 and w < huidige_wektijd - VERVROEGEN_PER_DAG - 1e-6:
            reden += " · grote stap: neem direct fel licht"
        bed = w - slaapbehoefte_u - inslaaptijd_min / 60
        uit.append(PlanDag(d, w, bed, v, reden))
    return uit
