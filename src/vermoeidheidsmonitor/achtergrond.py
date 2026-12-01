"""`energie`: de achtergronddienst die altijd draait.

* meet continu je slaperigheid via de camera (15 beelden per seconde),
* toont je niveau subtiel in de menubalk (Mac),
* stuurt herinneringen van de energieplanner (licht, koffie, dimmen, bedtijd, fasen),
* start vanzelf bij het inloggen (`energie autostart aan`).

Opdrachten:
    energie                   dienst starten (doet de autostart ook)
    energie status            waar sta je nu
    energie pauze [minuten]   camera vrijgeven (bijv. voor een videogesprek)
    energie hervat
    energie herkalibreer      'ik ben nu uitgerust': ogen opnieuw meten
    energie stop
    energie autostart aan|uit
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from .besturing import Server, stuur
from .instellingen import Instellingen
from .paden import data_map

NIVEAU_STIP = {"alert": "🟢", "redelijk alert": "🟡", "slaperig": "🟠", "zeer slaperig": "🔴"}
LOG_MAX = 5 * 1024 * 1024


def _tijd(t) -> str:
    if t is None:
        return "--:--"
    if isinstance(t, str):
        return t[11:16]
    return f"{t:%H:%M}"


class Dienst:
    def __init__(self, map_: Path):
        from .kern import Meetlus
        from .meldingen import Melder

        inst = Instellingen()
        self.melder = Melder(inst.melding_moe_pauze_s, inst.melding_lang_dicht_pauze_s, geluid=True)
        self.lus = Meetlus(map_, inst, camera=0, max_fps=15.0, melder=self.melder)
        self.stop_event = threading.Event()
        self.status: dict = {}
        self.planner = None
        try:
            from energieplanner.dienst import Planner

            self.planner = Planner()
        except Exception as e:
            print(f"Energieplanner niet beschikbaar: {e}", file=sys.stderr)

    # -- besturing ---------------------------------------------------------
    def verwerk(self, regel: str) -> dict:
        delen = regel.split()
        opdracht = delen[0].lower() if delen else "status"
        if opdracht == "status":
            return self.status
        if opdracht == "pauze":
            minuten = float(delen[1]) if len(delen) > 1 else None
            self.lus.pauzeer(minuten)
            self._ververs_status()
            return {"ok": True, "gepauzeerd": True}
        if opdracht == "hervat":
            self.lus.hervat()
            return {"ok": True}
        if opdracht == "herkalibreer":
            self.lus.herkalibreer()
            return {"ok": True}
        if opdracht == "stop":
            self.stop_event.set()
            return {"ok": True}
        return {"fout": f"onbekende opdracht: {opdracht}"}

    # -- werk --------------------------------------------------------------
    def _ververs_status(self) -> None:
        t = self.lus.toestand
        nu = datetime.now().astimezone()
        status = {
            "tijd": nu.isoformat(timespec="seconds"),
            "gepauzeerd": self.lus.gepauzeerd,
            "camera_fout": self.lus.camera_fout,
            "monitor_status": t.status if t else None,
        }
        gemeten = self.lus.gemeten_kss()
        if self.planner is not None:
            try:
                status.update(self.planner.status(nu, list(self.lus.recente_kss), gemeten))
            except Exception as e:
                status["planner_fout"] = str(e)
        elif gemeten is not None:
            from energieplanner.model import kss_niveau

            status.update({"kss": round(gemeten, 1), "niveau": kss_niveau(gemeten), "bron": "camera"})
        self.status = status

    def _herinneringen(self) -> None:
        if self.planner is None:
            return
        from .meldingen import systeemmelding

        try:
            for titel, tekst in self.planner.herinneringen(datetime.now().astimezone()):
                print(f"[{titel}] {tekst}", flush=True)
                threading.Thread(target=systeemmelding, args=(titel, tekst, False), daemon=True).start()
        except Exception as e:
            print(f"Herinneringen mislukt: {e}", file=sys.stderr)

    def werk(self) -> None:
        vorige_status = 0.0
        vorige_herinnering = 0.0
        try:
            while not self.stop_event.is_set():
                try:
                    frame = self.lus.stap()
                except Exception as e:  # camera/model-fout: even wachten en opnieuw
                    print(f"Meetfout: {e}", file=sys.stderr)
                    frame = None
                    time.sleep(5)
                if frame is None or frame.beeld is None:
                    time.sleep(0.5)
                nu = time.monotonic()
                if nu - vorige_status >= 15:
                    vorige_status = nu
                    self._ververs_status()
                if nu - vorige_herinnering >= 60:
                    vorige_herinnering = nu
                    self._herinneringen()
        finally:
            self.lus.sluit()


# ---------------------------------------------------------------------------
def _menubalk(dienst: Dienst) -> bool:
    """Toont het niveau in de Mac-menubalk. False als dat niet kan (geen Mac / geen rumps)."""
    if sys.platform != "darwin":
        return False
    try:
        import rumps  # type: ignore
    except ImportError:
        return False

    class App(rumps.App):
        def __init__(self):
            super().__init__("Energie", title="○", quit_button=None)
            self.r_nu = rumps.MenuItem("Bezig met starten...")
            self.r_fase = rumps.MenuItem("")
            self.r_uitleg = rumps.MenuItem("")
            self.r_alert = rumps.MenuItem("")
            self.r_bed = rumps.MenuItem("")
            self.menu = [
                self.r_nu,
                self.r_fase,
                self.r_uitleg,
                self.r_alert,
                self.r_bed,
                None,
                rumps.MenuItem("Pauzeer 30 minuten", callback=lambda _: dienst.lus.pauzeer(30)),
                rumps.MenuItem("Pauzeer 2 uur", callback=lambda _: dienst.lus.pauzeer(120)),
                rumps.MenuItem("Hervat", callback=lambda _: dienst.lus.hervat()),
                rumps.MenuItem("Ik ben nu uitgerust (opnieuw meten)", callback=lambda _: dienst.lus.herkalibreer()),
                None,
                rumps.MenuItem("Dagoverzicht en advies...", callback=self.overzicht),
                rumps.MenuItem("Stoppen", callback=self.stoppen),
            ]
            self.timer = rumps.Timer(self.ververs, 5)
            self.timer.start()

        def ververs(self, _):
            s = dienst.status
            if dienst.stop_event.is_set():
                rumps.quit_application()
                return
            if s.get("gepauzeerd"):
                self.title = "⏸"
                self.r_nu.title = "Gepauzeerd (camera vrij)"
            elif s.get("kss") is not None:
                stip = NIVEAU_STIP.get(s.get("niveau"), "○")
                self.title = f"{stip} {s['kss']:.0f}"
                bron = "gemeten" if s.get("bron") == "camera" else "voorspeld"
                self.r_nu.title = f"Nu: {s.get('niveau')} - KSS {s['kss']:.1f} ({bron})"
            else:
                self.title = "○"
                self.r_nu.title = s.get("camera_fout") and "Camera niet beschikbaar" or "Nog geen gegevens"
            self.r_fase.title = f"Fase: {s['fase']} tot {_tijd(s.get('fase_tot'))}" if s.get("fase") else ""
            self.r_uitleg.title = s.get("fase_uitleg") or ""
            at = s.get("alert_tot")
            self.r_alert.title = f"Alert tot ~{_tijd(at[0])} ({_tijd(at[1])}-{_tijd(at[2])})" if at else ""
            self.r_bed.title = f"Bedtijd vanavond ~{_tijd(s.get('bedtijd'))}" if s.get("bedtijd") else ""

        def overzicht(self, _):
            pad = data_map() / "overzicht.txt"
            uitvoer = subprocess.run(
                [sys.executable, "-m", "energieplanner", "vandaag"], capture_output=True, text=True, timeout=120
            ).stdout
            uitvoer += "\n\n" + subprocess.run(
                [sys.executable, "-m", "energieplanner", "advies"], capture_output=True, text=True, timeout=120
            ).stdout
            pad.write_text(uitvoer, encoding="utf-8")
            subprocess.Popen(["open", "-e", str(pad)])

        def stoppen(self, _):
            dienst.stop_event.set()
            rumps.quit_application()

    App().run()
    return True


def _log_naar_bestand(map_: Path) -> None:
    if sys.stdout is not None and sys.stdout.isatty():
        return
    pad = map_ / "achtergrond.log"
    try:
        if pad.exists() and pad.stat().st_size > LOG_MAX:
            pad.unlink()
        f = open(pad, "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = f
        print(f"\n--- gestart {datetime.now():%Y-%m-%d %H:%M:%S} ---")
    except OSError:
        pass


def start_dienst() -> int:
    map_ = data_map()
    map_.mkdir(parents=True, exist_ok=True)
    dienst_ref: dict = {}
    server = Server(lambda r: dienst_ref["d"].verwerk(r) if "d" in dienst_ref else {"fout": "start nog"})
    if not server.start():
        print("De dienst draait al. Gebruik 'energie status', 'energie pauze' of 'energie stop'.")
        return 0
    _log_naar_bestand(map_)
    dienst = Dienst(map_)
    dienst_ref["d"] = dienst
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, lambda *_: dienst.stop_event.set())
        except (ValueError, OSError):
            pass
    werker = threading.Thread(target=dienst.werk, daemon=True)
    werker.start()
    try:
        if not _menubalk(dienst):
            while not dienst.stop_event.is_set():
                dienst.stop_event.wait(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        dienst.stop_event.set()
        werker.join(timeout=10)
        server.stop()
    return 0


# ---------------------------------------------------------------------------
def _programma() -> list[str]:
    """Het commando dat de dienst start (zelfde Python-omgeving)."""
    if sys.platform == "win32":
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        exe = str(pythonw if pythonw.exists() else sys.executable)
    else:
        exe = sys.executable
    return [exe, "-m", "vermoeidheidsmonitor.achtergrond"]


def autostart(aan: bool) -> int:
    if sys.platform == "darwin":
        app = Path.home() / "Applications" / "Energie.app"
        if aan:
            app.parent.mkdir(parents=True, exist_ok=True)
            cmd = " ".join(shlex.quote(c) for c in _programma()) + " >/dev/null 2>&1"
            script = f'do shell script "{cmd.replace(chr(34), chr(92) + chr(34))}"'
            subprocess.run(["osacompile", "-o", str(app), "-e", script], check=True)
            # Geen icoon in het Dock: alleen de menubalk.
            subprocess.run(
                ["plutil", "-insert", "LSUIElement", "-bool", "true", str(app / "Contents" / "Info.plist")],
                check=False,
            )
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    'tell application "System Events" to make login item at end with properties '
                    f'{{path:"{app}", hidden:true}}',
                ],
                check=False,
            )
            subprocess.Popen(["open", str(app)])
            print(f"Autostart aan: {app} start bij het inloggen en draait nu.")
            print("De eerste keer vraagt macOS om cameratoegang voor 'Energie': klik op Sta toe.")
        else:
            subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to delete login item "Energie"'], check=False
            )
            print("Autostart uit. (Energie.app staat nog in ~/Applications; verwijder die gerust.)")
        return 0
    if sys.platform == "win32":
        opstart = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        vbs = opstart / "Energie.vbs"
        if aan:
            prog = _programma()
            regel = " ".join(f'""{p}""' if " " in p or "\\" in p else p for p in prog)
            vbs.write_text(f'CreateObject("WScript.Shell").Run "{regel}", 0, False\n', encoding="utf-8")
            subprocess.Popen(["wscript", str(vbs)])
            print(f"Autostart aan: {vbs}")
        else:
            vbs.unlink(missing_ok=True)
            print("Autostart uit.")
        return 0
    print("Autostart wordt op dit systeem niet ondersteund; start 'energie' zelf (bijv. via je sessie-instellingen).")
    return 1


def main(argv: Optional[list[str]] = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return start_dienst()
    opdracht = argv[0].lower()
    if opdracht == "autostart":
        return autostart(len(argv) < 2 or argv[1].lower() in ("aan", "on"))
    if opdracht in ("status", "pauze", "hervat", "herkalibreer", "stop"):
        antwoord = stuur(" ".join(argv))
        if antwoord is None:
            print("De dienst draait niet. Start hem met: energie")
            return 1
        if opdracht == "status":
            if not antwoord:
                print("Nog geen status (net gestart).")
            for k, v in antwoord.items():
                print(f"{k}: {v}")
        else:
            print("Gedaan." if antwoord.get("ok") else antwoord)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
