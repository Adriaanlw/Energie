"""Dagrapport uit het logboek: per half uur je gemiddelde vermoeidheid."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Optional

BALK_BREEDTE = 30


def _float(x: str) -> Optional[float]:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _duur_tekst(seconden: int) -> str:
    if seconden < 60:
        return "minder dan 1 minuut"
    uren, minuten = divmod(seconden // 60, 60)
    return f"{uren} uur en {minuten} minuten" if uren else f"{minuten} minuten"


def maak_rapport(map_: Path, datum: str) -> str:
    pad = map_ / f"{datum}.csv"
    if not pad.exists():
        beschikbaar = sorted(p.stem for p in map_.glob("*.csv")) if map_.exists() else []
        tekst = f"Geen logboek gevonden voor {datum}."
        if beschikbaar:
            tekst += "\nBeschikbare dagen: " + ", ".join(beschikbaar[-10:])
        return tekst

    per_blok: dict[str, list[float]] = defaultdict(list)
    geeuwen_max: dict[str, int] = defaultdict(int)
    gemeten_regels = 0
    with open(pad, newline="", encoding="utf-8") as f:
        for rij in csv.DictReader(f):
            tijd = rij.get("tijd") or ""
            if len(tijd) < 5:
                continue
            uur, minuut = tijd[:2], int(tijd[3:5]) if tijd[3:5].isdigit() else 0
            blok = f"{uur}:{'00' if minuut < 30 else '30'}"
            score = _float(rij.get("score", ""))
            if score is not None:
                gemeten_regels += 1
                per_blok[blok].append(score)
            g = _float(rij.get("geeuwen_5min", ""))
            if g is not None:
                geeuwen_max[blok] = max(geeuwen_max[blok], int(g))

    if not per_blok:
        return f"Logboek {datum}: nog geen metingen met een score."

    regels = [f"Vermoeidheid op {datum}", "", "Tijd    Score  " + " " * BALK_BREEDTE + "  Niveau"]
    for blok in sorted(per_blok):
        gem = sum(per_blok[blok]) / len(per_blok[blok])
        n = round(gem / 100 * BALK_BREEDTE)
        niveau = "zeer slaperig" if gem >= 60 else "slaperig" if gem >= 35 else "alert"
        balk = "#" * n + "." * (BALK_BREEDTE - n)
        extra = f"  ({geeuwen_max[blok]}x gegeeuwd)" if geeuwen_max.get(blok) else ""
        regels.append(f"{blok}   {gem:5.1f}  {balk}  {niveau}{extra}")

    alle = [s for lijst in per_blok.values() for s in lijst]
    hoogste_blok = max(per_blok, key=lambda b: sum(per_blok[b]) / len(per_blok[b]))
    regels += [
        "",
        f"Gemeten tijd met score: ongeveer {_duur_tekst(gemeten_regels * 10)}.",
        f"Gemiddelde score: {sum(alle) / len(alle):.1f}",
        f"Slaperigste half uur: {hoogste_blok}",
    ]
    return "\n".join(regels)
