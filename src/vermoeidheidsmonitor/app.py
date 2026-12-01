"""Opstarten, de hoofdlus en de opdrachtregelopties."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path
from typing import Optional

from . import __version__
from . import profiel as profiel_mod
from .instellingen import GEVOELIGHEDEN, Instellingen
from .paden import data_map, logboek_map, model_pad, profiel_pad


def maak_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vermoeidheidsmonitor",
        description="Ziet via je webcam of je moe wordt. Alles blijft op je eigen computer.",
    )
    p.add_argument("--camera", type=int, default=0, help="nummer van de camera (standaard 0)")
    p.add_argument("--geen-venster", action="store_true", help="draai op de achtergrond zonder venster")
    p.add_argument("--verberg-video", action="store_true", help="start met verborgen camerabeeld")
    p.add_argument("--bril", action="store_true", help="aanbevolen als je een bril draagt")
    p.add_argument(
        "--gevoeligheid", choices=list(GEVOELIGHEDEN), default="normaal", help="hoe snel je als moe geldt"
    )
    p.add_argument("--max-fps", type=float, default=30.0, help="maximaal aantal beelden per seconde (standaard 30)")
    p.add_argument("--geen-geluid", action="store_true", help="meldingen zonder geluid")
    p.add_argument("--geen-meldingen", action="store_true", help="geen systeemmeldingen tonen")
    p.add_argument("--opnieuw-kalibreren", action="store_true", help="vergeet je opgeslagen referentie")
    p.add_argument(
        "--rapport", nargs="?", const="vandaag", metavar="JJJJ-MM-DD", help="toon het dagrapport en stop"
    )
    p.add_argument("--zoek-cameras", action="store_true", help="laat zien welke camera's er zijn en stop")
    p.add_argument("--data-map", type=Path, help="eigen map voor profiel en logboek")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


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
    import cv2

    from .camera import CameraFout, open_camera
    from .gezicht import GezichtsDetector
    from .logboek import Logboek
    from .meldingen import Melder
    from .monitor import Monitor
    from .weergave import VENSTER, teken

    map_ = args.data_map or data_map()
    map_.mkdir(parents=True, exist_ok=True)
    ppad = profiel_pad(map_, bril=args.bril)

    inst = Instellingen(bril=args.bril, gevoeligheid=GEVOELIGHEDEN[args.gevoeligheid])
    profiel = profiel_mod.Profiel() if args.opnieuw_kalibreren else profiel_mod.laad(ppad)
    monitor = Monitor(inst, profiel)
    if args.opnieuw_kalibreren:
        monitor.referentie.na_herkalibratie = True

    melder = None
    if not args.geen_meldingen:
        melder = Melder(inst.melding_moe_pauze_s, inst.melding_lang_dicht_pauze_s, geluid=not args.geen_geluid)
    logboek = Logboek(logboek_map(map_))

    if profiel.ear_open is not None and not args.opnieuw_kalibreren:
        soort = "met bril" if args.bril else "zonder bril"
        print(f"Persoonlijk profiel {soort} geladen ({profiel.sessies} eerdere sessies).")
    else:
        print(f"Nog geen profiel: de eerste {inst.referentie_opwarm_s:.0f} seconden wordt er gekalibreerd.")
    print(f"Gegevens worden lokaal bewaard in: {map_}")

    try:
        cap = open_camera(args.camera)
    except CameraFout as fout:
        print(f"\nFOUT: {fout}", file=sys.stderr)
        return 2

    toon_venster = not args.geen_venster
    toon_video = not args.verberg_video
    gepauzeerd = False
    toestand = None
    min_interval = 1.0 / max(1.0, args.max_fps)
    start = time.monotonic()
    vorige_verwerking = -1e9
    vorige_log = start
    vorige_opslag = start
    vorige_print = start
    fps_teller, fps_start = 0, start
    traag_gemeld = False
    melding_tekst: Optional[str] = None
    melding_tot = 0.0
    mislukte_reads = 0

    if toon_venster:
        cv2.namedWindow(VENSTER, cv2.WINDOW_AUTOSIZE)
    else:
        print("Draait zonder venster. Stoppen met Ctrl+C.")

    def sla_profiel_op() -> None:
        nieuw = monitor.nieuw_profiel()
        if nieuw is not None:
            try:
                profiel_mod.opslaan(ppad, nieuw)
            except OSError as e:
                print(f"Kon profiel niet opslaan: {e}", file=sys.stderr)

    try:
        with GezichtsDetector(model_pad()) as detector:
            while True:
                ok, beeld = cap.read()
                nu = time.monotonic()
                if not ok or beeld is None:
                    mislukte_reads += 1
                    if mislukte_reads > 50:
                        print("\nDe camera geeft geen beeld meer.", file=sys.stderr)
                        return 3
                    time.sleep(0.02)
                    continue
                mislukte_reads = 0

                punten = None
                if not gepauzeerd and nu - vorige_verwerking >= min_interval:
                    vorige_verwerking = nu
                    meting, punten = detector.verwerk(beeld, int((nu - start) * 1000))
                    toestand = monitor.update(nu - start, meting)
                    fps_teller += 1

                    if melder is not None:
                        aantal_voor = len(melder.verstuurd)
                        melder.verwerk(nu - start, toestand.niveau, toestand.gebeurtenissen)
                        if len(melder.verstuurd) > aantal_voor:
                            melding_tekst = melder.verstuurd[-1][1]
                            melding_tot = nu + 60

                    if nu - vorige_log >= inst.logboek_interval_s:
                        vorige_log = nu
                        logboek.schrijf(toestand)
                    if nu - vorige_opslag >= inst.profiel_opslaan_interval_s:
                        vorige_opslag = nu
                        sla_profiel_op()

                # Snelheid controleren (te traag = knipperingen worden gemist)
                if nu - fps_start >= 10.0:
                    fps = fps_teller / (nu - fps_start)
                    if fps < 8 and not gepauzeerd and not traag_gemeld:
                        print(
                            f"\nLet op: maar {fps:.1f} beelden per seconde verwerkt. Korte knipperingen "
                            "kunnen gemist worden. Sluit zware programma's of verbeter de verlichting.",
                            file=sys.stderr,
                        )
                        traag_gemeld = True
                    fps_teller, fps_start = 0, nu

                if toon_venster:
                    tekst = melding_tekst if nu < melding_tot else None
                    cv2.imshow(VENSTER, teken(beeld, punten, toestand, toon_video, gepauzeerd, tekst))
                    toets = cv2.waitKey(1) & 0xFF
                    if toets in (ord("q"), ord("Q"), 27):
                        break
                    if toets in (ord("p"), ord("P")):
                        gepauzeerd = not gepauzeerd
                    elif toets in (ord("v"), ord("V")):
                        toon_video = not toon_video
                    elif toets in (ord("k"), ord("K")):
                        monitor.herkalibreer()
                        melding_tekst, melding_tot = "Opnieuw meten gestart", nu + 5
                    if cv2.getWindowProperty(VENSTER, cv2.WND_PROP_VISIBLE) < 1:
                        break
                elif nu - vorige_print >= 10.0:
                    vorige_print = nu
                    print(time.strftime("%H:%M:%S"), _status_regel(toestand), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        sla_profiel_op()
        logboek.sluit()
        cap.release()
        if toon_venster:
            cv2.destroyAllWindows()
    print("\nGestopt. Bekijk je dag met: vermoeidheidsmonitor --rapport")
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
