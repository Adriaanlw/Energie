"""`vermoeidheidsmonitor`: het programma met venster (camerabeeld + score).

Voor dagelijks gebruik is er de achtergronddienst `energie` (zie achtergrond.py),
die vanzelf start en alleen in de menubalk zichtbaar is.
"""

from __future__ import annotations

import argparse
import signal
import sys
import time
from datetime import date
from pathlib import Path
from typing import Optional

from . import __version__
from .instellingen import GEVOELIGHEDEN, Instellingen
from .paden import data_map, logboek_map


def maak_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vermoeidheidsmonitor",
        description="Ziet via je webcam hoe slaperig je bent. Alles blijft op je eigen computer.",
    )
    p.add_argument("--camera", type=int, default=0, help="nummer van de camera (standaard 0)")
    p.add_argument("--geen-venster", action="store_true", help="zonder venster draaien (zie ook: energie)")
    p.add_argument("--verberg-video", action="store_true", help="start met verborgen camerabeeld")
    p.add_argument("--gevoeligheid", choices=list(GEVOELIGHEDEN), default="normaal")
    p.add_argument("--max-fps", type=float, default=30.0, help="maximaal aantal beelden per seconde")
    p.add_argument("--geen-geluid", action="store_true", help="meldingen zonder geluid")
    p.add_argument("--geen-meldingen", action="store_true", help="geen systeemmeldingen")
    p.add_argument("--opnieuw-kalibreren", action="store_true", help="vergeet je opgeslagen referentie")
    p.add_argument("--rapport", nargs="?", const="vandaag", metavar="JJJJ-MM-DD", help="dagrapport tonen")
    p.add_argument("--zoek-cameras", action="store_true", help="laat zien welke camera's er zijn")
    p.add_argument("--data-map", type=Path, help="eigen map voor profiel en logboek")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def maak_meetlus(args: argparse.Namespace):
    from .kern import Meetlus
    from .meldingen import Melder

    map_ = args.data_map or data_map()
    map_.mkdir(parents=True, exist_ok=True)
    inst = Instellingen(gevoeligheid=GEVOELIGHEDEN[args.gevoeligheid])
    melder = None
    if not args.geen_meldingen:
        melder = Melder(inst.melding_moe_pauze_s, inst.melding_lang_dicht_pauze_s, geluid=not args.geen_geluid)
    lus = Meetlus(map_, inst, args.camera, args.max_fps, melder, args.opnieuw_kalibreren)
    if lus.profiel_geladen:
        print("Persoonlijk profiel geladen.")
    else:
        print(f"Nog geen profiel: de eerste {inst.referentie_opwarm_s:.0f} seconden wordt er gekalibreerd.")
    print(f"Gegevens worden lokaal bewaard in: {map_}")
    return lus


def _status_regel(toestand) -> str:
    if toestand is None:
        return "starten..."
    if toestand.score is None:
        extra = f" (nog {toestand.opwarm_resterend:.0f} s)" if toestand.opwarm_resterend > 0 else ""
        return f"{toestand.status}{extra}"
    s = toestand.signalen
    perclos = f"{s.perclos * 100:.1f}%" if s else "-"
    return f"{toestand.niveau}: score {toestand.score:.0f}/100 | ogen dicht {perclos} | status {toestand.status}"


def draai(args: argparse.Namespace) -> int:
    from .besturing import stuur
    from .camera import CameraFout, open_camera

    # Draait de achtergronddienst? Die heeft de camera: pauzeer hem zolang dit venster open is.
    # Steeds 2 minuten, telkens verlengd: valt dit venster onverwacht weg, dan gaat de dienst
    # vanzelf weer verder.
    gepauzeerde_dienst = stuur(PAUZE_OPDRACHT) is not None
    if gepauzeerde_dienst:
        print("De achtergronddienst is gepauzeerd zolang dit venster open is.")
        time.sleep(1.0)
    if hasattr(signal, "SIGHUP"):  # Terminal-venster dicht: netjes afsluiten
        signal.signal(signal.SIGHUP, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))

    # Vooraf controleren of de camera werkt, zodat de fout duidelijk is.
    try:
        open_camera(args.camera).release()
    except CameraFout as fout:
        print(f"\nFOUT: {fout}", file=sys.stderr)
        if gepauzeerde_dienst:
            stuur("hervat venster")
        return 2

    lus = maak_meetlus(args)
    try:
        if args.geen_venster:
            return _zonder_venster(lus)
        return _met_venster(lus, toon_video=not args.verberg_video)
    except KeyboardInterrupt:
        return 0
    finally:
        lus.sluit()
        if gepauzeerde_dienst:
            stuur("hervat venster")
        print("\nGestopt. Bekijk je dag met: vermoeidheidsmonitor --rapport")


PAUZE_OPDRACHT = "pauze 2 venster"


class _Verlenger:
    """Verlengt elke minuut de pauze van de achtergronddienst."""

    def __init__(self):
        self.vorige = time.monotonic()

    def tik(self) -> None:
        if time.monotonic() - self.vorige >= 60:
            self.vorige = time.monotonic()
            from .besturing import stuur

            stuur(PAUZE_OPDRACHT, timeout=1.0)


def _zonder_venster(lus) -> int:
    print("Draait zonder venster. Stoppen met Ctrl+C.")
    vorige = time.monotonic()
    verlenger = _Verlenger()
    while True:
        verlenger.tik()
        frame = lus.stap()
        if frame.beeld is None:
            time.sleep(0.5)
        if time.monotonic() - vorige >= 10:
            vorige = time.monotonic()
            print(time.strftime("%H:%M:%S"), _status_regel(lus.toestand), flush=True)


def _met_venster(lus, toon_video: bool) -> int:
    import cv2

    from .weergave import VENSTER, teken

    cv2.namedWindow(VENSTER, cv2.WINDOW_AUTOSIZE)
    gepauzeerd = False
    melding: Optional[str] = None
    melding_tot = 0.0
    laatste_beeld = None
    verlenger = _Verlenger()
    while True:
        verlenger.tik()
        frame = lus.stap()
        if frame.beeld is not None:
            laatste_beeld = frame.beeld
        elif not gepauzeerd:
            time.sleep(0.05)
        if lus.laatste_melding and lus.laatste_melding[0] > melding_tot - 60:
            melding, melding_tot = lus.laatste_melding[1], lus.laatste_melding[0] + 60
        tekst = melding if time.monotonic() < melding_tot else None
        if lus.camera_fout and frame.beeld is None:
            tekst = "Camera niet beschikbaar, probeert opnieuw..."
        cv2.imshow(VENSTER, teken(laatste_beeld, frame.punten, frame.toestand, toon_video, gepauzeerd, tekst))
        toets = cv2.waitKey(1 if not gepauzeerd else 100) & 0xFF
        if toets in (ord("q"), ord("Q"), 27):
            return 0
        if toets in (ord("p"), ord("P")):
            gepauzeerd = not gepauzeerd
            lus.pauzeer(None) if gepauzeerd else lus.hervat()
        elif toets in (ord("v"), ord("V")):
            toon_video = not toon_video
        elif toets in (ord("k"), ord("K")):
            lus.herkalibreer()
            melding, melding_tot = "Opnieuw meten gestart", time.monotonic() + 5
        if cv2.getWindowProperty(VENSTER, cv2.WND_PROP_VISIBLE) < 1:
            return 0


def main(argv: Optional[list[str]] = None) -> int:
    args = maak_parser().parse_args(argv)

    if args.rapport is not None:
        from .rapport import maak_rapport

        datum = date.today().isoformat() if args.rapport == "vandaag" else args.rapport
        print(maak_rapport(logboek_map(args.data_map or data_map()), datum))
        return 0

    if args.zoek_cameras:
        from .camera import zoek_cameras

        gevonden = zoek_cameras()
        if not gevonden:
            print("Geen camera gevonden. Controleer de cameratoestemming.")
            return 1
        for i, b, h in gevonden:
            print(f"Camera {i}: {b}x{h}")
        return 0

    return draai(args)


if __name__ == "__main__":
    sys.exit(main())
