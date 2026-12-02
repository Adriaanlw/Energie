"""Reactietijdtest van 3 minuten (PVT-B; Basner, Mollicone & Dinges 2011).

De Psychomotor Vigilance Test is de standaard objectieve maat voor de gevolgen van
slaaptekort. Je zelf slaperig voelen (KSS) en echt trager reageren lopen bij
chronisch slaaptekort uit elkaar (Van Dongen e.a. 2003): de PVT laat zien wat je
zelf niet merkt.

Werking: een venster wordt zwart. Na een willekeurige wachttijd (1-4 s) verschijnt
een teller. Druk dan zo snel mogelijk op de spatiebalk. Drie minuten lang.

Uitkomsten (per test, opgeslagen in pvt.csv):
* missers: reacties van 355 ms of trager (PVT-B-grens voor een "lapse")
* valse starts: drukken terwijl er niets te zien is (of sneller dan 100 ms)
* snelheid: gemiddelde van 1/reactietijd (per seconde): hoger = beter
"""

from __future__ import annotations

import csv
import random
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import mean, median
from typing import Optional

from .paden import data_map

DUUR_S = 180
MISSER_MS = 355
VALSE_START_MS = 100
WACHT_MIN_S, WACHT_MAX_S = 1.0, 4.0


def pvt_pad(map_: Optional[Path] = None) -> Path:
    return (map_ or data_map()) / "pvt.csv"


def beoordeel(reactietijden_ms: list[float], valse_starts: int) -> dict:
    geldig = [r for r in reactietijden_ms if r >= VALSE_START_MS]
    valse = valse_starts + sum(1 for r in reactietijden_ms if r < VALSE_START_MS)
    missers = sum(1 for r in geldig if r >= MISSER_MS)
    return {
        "aantal": len(geldig),
        "missers": missers,
        "valse_starts": valse,
        "mediaan_ms": round(median(geldig), 1) if geldig else None,
        "snelheid": round(mean(1000.0 / r for r in geldig), 3) if geldig else None,
    }


def bewaar(uitslag: dict, map_: Optional[Path] = None) -> None:
    pad = pvt_pad(map_)
    pad.parent.mkdir(parents=True, exist_ok=True)
    nieuw = not pad.exists()
    with open(pad, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nieuw:
            w.writerow(["tijd", "aantal", "missers", "valse_starts", "mediaan_ms", "snelheid"])
        w.writerow(
            [
                datetime.now().astimezone().isoformat(timespec="seconds"),
                uitslag["aantal"],
                uitslag["missers"],
                uitslag["valse_starts"],
                uitslag["mediaan_ms"] if uitslag["mediaan_ms"] is not None else "",
                uitslag["snelheid"] if uitslag["snelheid"] is not None else "",
            ]
        )


def lees_pvt(map_: Optional[Path] = None) -> list[tuple[datetime, dict]]:
    pad = pvt_pad(map_)
    if not pad.exists():
        return []
    uit = []
    with open(pad, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                uit.append((datetime.fromisoformat(r["tijd"]), {"missers": int(r["missers"]),
                                                               "snelheid": float(r["snelheid"] or 0)}))
            except (KeyError, ValueError):
                continue
    return uit


def alle_uitslagen(map_: Optional[Path] = None) -> list[dict]:
    """Alle tests, nieuwste eerst, zoals ze in pvt.csv staan."""
    pad = pvt_pad(map_)
    if not pad.exists():
        return []
    with open(pad, newline="", encoding="utf-8") as f:
        rijen = [r for r in csv.DictReader(f) if r.get("tijd")]
    return list(reversed(rijen))


def verwijder(tijd: Optional[str], map_: Optional[Path] = None) -> int:
    """Verwijder één test (op tijd) of, met tijd=None, allemaal. Geeft het aantal verwijderd."""
    pad = pvt_pad(map_)
    if not pad.exists():
        return 0
    with open(pad, newline="", encoding="utf-8") as f:
        lezer = csv.DictReader(f)
        velden = lezer.fieldnames or ["tijd"]
        rijen = list(lezer)
    blijft = [] if tijd is None else [r for r in rijen if r.get("tijd") != tijd]
    tmp = pad.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=velden)
        w.writeheader()
        w.writerows(blijft)
    tmp.replace(pad)
    return len(rijen) - len(blijft)


def voer_uit() -> Optional[dict]:
    """Toont de test in een venster. Geeft de uitslag, of None als hij werd afgebroken."""
    import tkinter as tk

    root = tk.Tk()
    root.title("Reactietest (3 minuten)")
    root.configure(bg="black")
    root.geometry("640x400")
    root.attributes("-topmost", True)
    tekst = tk.Label(root, text="", fg="white", bg="black", font=("Helvetica", 22), justify="center")
    tekst.place(relx=0.5, rely=0.5, anchor="center")
    teller = tk.Label(root, text="", fg="#ff4040", bg="black", font=("Menlo", 64, "bold"))

    toestand = {"bezig": False, "stimulus_t": None, "eind": None, "volgende": None}
    tijden: list[float] = []
    valse = [0]
    afgebroken = [False]

    def plan_volgende():
        wacht = random.uniform(WACHT_MIN_S, WACHT_MAX_S)
        toestand["volgende"] = root.after(int(wacht * 1000), toon_stimulus)

    def toon_stimulus():
        if time.monotonic() >= toestand["eind"]:
            return klaar()
        toestand["stimulus_t"] = time.perf_counter()
        teller.place(relx=0.5, rely=0.5, anchor="center")
        tik()

    def tik():
        if toestand["stimulus_t"] is None:
            return
        ms = (time.perf_counter() - toestand["stimulus_t"]) * 1000
        teller.config(text=f"{ms:4.0f}")
        if ms > 30000:  # half minuut niets: telt als misser, door
            reactie(None)
            return
        root.after(15, tik)

    def reactie(_event):
        if not toestand["bezig"]:
            if _event is not None:
                begin()
            return
        if toestand["stimulus_t"] is None:
            valse[0] += 1
            return
        tijden.append((time.perf_counter() - toestand["stimulus_t"]) * 1000)
        toestand["stimulus_t"] = None
        teller.place_forget()
        plan_volgende()

    def begin():
        toestand["bezig"] = True
        toestand["eind"] = time.monotonic() + DUUR_S
        tekst.config(text="")
        plan_volgende()

    def klaar():
        toestand["bezig"] = False
        root.quit()

    def stop(_event=None):
        afgebroken[0] = True
        root.quit()

    tekst.config(
        text="Reactietest (3 minuten)\n\nDruk zo snel mogelijk op de SPATIEBALK\n"
        "zodra er een rood getal verschijnt.\n\nDruk op de spatiebalk om te beginnen.\n(Esc = stoppen)"
    )
    root.bind("<space>", reactie)
    root.bind("<Escape>", stop)
    root.protocol("WM_DELETE_WINDOW", stop)
    root.focus_force()
    root.mainloop()
    root.destroy()
    if afgebroken[0] or len(tijden) < 20:
        return None
    return beoordeel(tijden, valse[0])


def main() -> int:
    uitslag = voer_uit()
    if uitslag is None:
        print("Test afgebroken (of te kort); er is niets opgeslagen.")
        return 1
    bewaar(uitslag)
    print(
        f"Klaar: {uitslag['missers']} missers (>= {MISSER_MS} ms), {uitslag['valse_starts']} valse starts, "
        f"mediaan {uitslag['mediaan_ms']} ms."
    )
    try:
        from .meldingen import systeemmelding

        oordeel = "goed" if uitslag["missers"] <= 2 else "wat trager dan goed" if uitslag["missers"] <= 5 else "duidelijk trager"
        systeemmelding("Reactietest klaar", f"{uitslag['missers']} missers: {oordeel}. Opgeslagen.", False)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
