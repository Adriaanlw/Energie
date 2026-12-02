"""`energie`: de achtergronddienst die altijd draait.

* meet continu je slaperigheid via de camera (15 beelden per seconde, 640x480),
  en laat de camera rusten als je weg bent of je scherm vergrendeld is,
* toont je niveau als bolletje in de menubalk (Mac),
* stuurt herinneringen van de energieplanner (licht, koffie, dimmen, bedtijd, fasen),
* maakt de energieplanner elke week vanzelf persoonlijker (kalibratie),
* start vanzelf bij het inloggen (`energie autostart aan`).

Opdrachten:
    energie                   dienst starten
    energie status            waar sta je nu
    energie camera            heeft Energie toestemming voor de camera? (met logboek)
    energie pauze [minuten]   camera vrijgeven (bijv. voor een videogesprek)
    energie hervat
    energie herkalibreer      'ik ben nu uitgerust': ogen opnieuw meten
    energie stop
    energie autostart aan|uit
"""

from __future__ import annotations

import os
import plistlib
import shlex
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .besturing import Server, stuur
from .instellingen import Instellingen
from .paden import data_map

NIVEAU_STIP = {"alert": "🟢", "neutraal": "🟡", "slaperig": "🟠", "zeer slaperig": "🔴"}
LOG_MAX = 5 * 1024 * 1024
KALIBREER_ELKE = timedelta(days=7)
APP_ID = "nl.energie.app"


def _tijd(t) -> str:
    if t is None:
        return "--:--"
    if isinstance(t, str):
        return t[11:16]
    return f"{t:%H:%M}"


def _log_draaien(pad: Path) -> None:
    """Houdt het logbestand klein (de dienst draait wekenlang). Niets doen in een terminal."""
    if sys.__stdout__ is not None and sys.__stdout__.isatty():
        return
    try:
        if pad.exists() and pad.stat().st_size > LOG_MAX:
            pad.replace(pad.with_suffix(".log.1"))
            oud = sys.stdout
            f = open(pad, "a", buffering=1, encoding="utf-8")
            sys.stdout = sys.stderr = f
            if oud not in (None, sys.__stdout__, sys.__stderr__):
                try:
                    oud.close()
                except OSError:
                    pass
    except OSError:
        pass


def _op_batterij() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        uit = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
        return "Battery Power" in uit
    except (OSError, subprocess.SubprocessError):
        return False


def _seconden_sinds_invoer() -> Optional[float]:
    """Seconden sinds de laatste toets of muisbeweging (Mac), of None als onbekend."""
    if sys.platform != "darwin":
        return None
    try:
        import Quartz  # type: ignore

        return float(
            Quartz.CGEventSourceSecondsSinceLastEventType(
                Quartz.kCGEventSourceStateCombinedSessionState, Quartz.kCGAnyInputEventType
            )
        )
    except Exception:
        pass
    try:
        uit = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True, timeout=5).stdout
        for regel in uit.splitlines():
            if "HIDIdleTime" in regel:
                return int(regel.split("=")[-1].strip()) / 1e9
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


class Dienst:
    def __init__(self, map_: Path):
        from .kern import Meetlus
        from .meldingen import Melder

        inst = Instellingen()
        self.map = map_
        self.melder = Melder(inst.melding_moe_pauze_s, inst.melding_lang_dicht_pauze_s, geluid=True)
        self.lus = Meetlus(map_, inst, camera=0, max_fps=15.0, melder=self.melder, rusten_als_weg=True)
        if sys.platform == "darwin":
            self.lus.seconden_sinds_invoer = _seconden_sinds_invoer
        self.stop_event = threading.Event()
        self.status: dict = {}
        self.planner = None
        self.dashboard = None
        try:
            from energieplanner.dienst import Planner

            self.planner = Planner()
        except Exception as e:
            print(f"Energieplanner niet beschikbaar: {e}", file=sys.stderr)
        if self.planner is not None:
            from .dashboard import start_op_achtergrond

            self.dashboard = start_op_achtergrond(
                self.planner, lambda: self.status,
                {"/api/pvt": lambda _: (subprocess.Popen([sys.executable, "-m", "vermoeidheidsmonitor.pvt"]),
                                        {"ok": True, "tekst": "Reactietest geopend."})[1]},
            )

    # -- besturing ---------------------------------------------------------
    def verwerk(self, regel: str) -> dict:
        """Opdrachten via de lokale poort. Antwoordt direct (geen zware berekeningen)."""
        delen = regel.split()
        opdracht = delen[0].lower() if delen else "status"
        if opdracht == "status":
            return self.status
        if opdracht == "pauze":
            minuten = float(delen[1]) if len(delen) > 1 else None
            reden = delen[2] if len(delen) > 2 else None
            self.lus.pauzeer(minuten, reden)
            return {"ok": True, "gepauzeerd": True}
        if opdracht == "hervat":
            self.lus.hervat(alleen_reden=delen[1] if len(delen) > 1 else None)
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
        nu = self._nu()
        status = {
            "tijd": nu.isoformat(timespec="seconds"),
            "gepauzeerd": self.lus.camera_uit,
            "wacht_op_camera": _camera_status() == 0,
            "camera_toestemming": _camera_status(),
            "fps": round(self.lus.fps, 1) if self.lus.fps else None,
            "rust": self.lus.rust,
            "camera_fout": self.lus.camera_fout,
            "monitor_status": t.status if t else None,
        }
        gemeten = self.lus.gemeten_kss()
        toestemming = _camera_status()
        if toestemming in (0, 1, 2):
            status["camera_tekst"] = "geen toestemming voor de camera"
        elif self.lus.camera_uit:
            status["camera_tekst"] = "uit (gepauzeerd of scherm vergrendeld)"
        elif t is not None and t.status == "te donker":
            status["camera_tekst"] = "te donker om te meten"
        elif self.lus.rust or (t is not None and t.status == "geen gezicht"):
            status["camera_tekst"] = "je bent niet in beeld"
        elif self.lus.camera_fout:
            status["camera_tekst"] = "niet beschikbaar"
        elif gemeten is not None and gemeten < 5.5:
            status["camera_tekst"] = "geen tekenen van slaperigheid"
        elif t is not None and t.status in ("kalibreren", "te weinig gegevens"):
            status["camera_tekst"] = "bezig met inmeten"
        if self.planner is not None:
            try:
                status.update(self.planner.status(nu, list(self.lus.recente_kss), gemeten))
            except Exception as e:
                status["planner_fout"] = str(e)
        elif gemeten is not None:
            from energieplanner.model import kss_niveau

            status.update({"kss": round(gemeten, 1), "niveau": kss_niveau(gemeten), "bron": "camera"})
        self.status = status

    def _nu(self) -> datetime:
        # Altijd met de echte tijdzone (niet een vaste afwijking), i.v.m. zomer-/wintertijd.
        if self.planner is not None:
            return datetime.now(self.planner.inst.tz)
        return datetime.now().astimezone()

    def _herinneringen(self) -> None:
        if self.planner is None:
            return
        from .meldingen import systeemmelding

        try:
            for titel, tekst in self.planner.herinneringen(self._nu()):
                print(f"[{titel}] {tekst}", flush=True)
                threading.Thread(target=systeemmelding, args=(titel, tekst, False), daemon=True).start()
        except Exception as e:
            print(f"Herinneringen mislukt: {e}", file=sys.stderr)

    def _automatisch(self) -> None:
        """Eens per dag: slaapbron zoeken als die nog niet is ingesteld, en wekelijks kalibreren."""
        if self.planner is None:
            return
        from energieplanner import config as cfg

        from .meldingen import systeemmelding

        inst = cfg.laad(self.planner.map)
        if not inst.slaapbron:
            from energieplanner.bronnen import zoek_health_auto_export

            # Op de achtergrond alleen op de bekende plekken kijken (geen toestemmingsvragen).
            gevonden = zoek_health_auto_export(alleen_bekend=True)
            if gevonden:
                cfg.wijzig(lambda i: setattr(i, "slaapbron", str(gevonden)), self.planner.map)
                systeemmelding("Slaapgegevens gevonden", f"Ik gebruik voortaan: {gevonden.name}", False)
        laatst = inst.kalibratie.get("datum") if inst.kalibratie else None
        if laatst is None or datetime.now() - datetime.fromisoformat(laatst) >= KALIBREER_ELKE:
            try:
                self._kalibreer(inst)
            except Exception as e:
                print(f"Kalibratie mislukt: {e}", file=sys.stderr)

    def _kalibreer(self, inst) -> None:
        from energieplanner import config as cfg
        from energieplanner.dienst import bouw_context
        from energieplanner.kalibratie import kalibreer, lees_monitor, lees_zelfinschattingen

        from .meldingen import systeemmelding
        from .paden import logboek_map

        ctx = bouw_context(inst, self.planner.map)
        res = kalibreer(
            ctx.episodes,
            lees_monitor(logboek_map(self.map), inst.tz),
            inst.tz,
            ctx.params,
            lees_zelfinschattingen(self.planner.map, inst.tz),
        )
        print(res.melding, flush=True)
        if res.kalibratie is not None:
            nieuw = {**res.kalibratie.__dict__, "datum": datetime.now().isoformat(timespec="seconds")}
            # Opnieuw laden vlak voor opslaan: tussentijdse wijzigingen uit het menu blijven behouden.
            cfg.wijzig(lambda i: setattr(i, "kalibratie", nieuw), self.planner.map)
            systeemmelding("Je dagcurve is persoonlijker gemaakt",
                           "De voorspelling is aangepast aan jouw metingen van de afgelopen tijd.", False)

    def werk(self) -> None:
        vorige_status = vorige_herinnering = vorige_log = vorige_batterij = 0.0
        vorige_auto = time.monotonic() - 23.5 * 3600  # eerste keer na ~30 min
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
                if nu - vorige_batterij >= 300:
                    vorige_batterij = nu
                    # Op batterij 10 beelden per seconde (zuiniger), aan de lader 15.
                    self.lus.min_interval = 1 / 10 if _op_batterij() else 1 / 15
                if nu - vorige_log >= 3600:
                    vorige_log = nu
                    _log_draaien(self.map / "achtergrond.log")
                if nu - vorige_auto >= 24 * 3600:
                    vorige_auto = nu
                    threading.Thread(target=self._automatisch_veilig, daemon=True).start()
        finally:
            self.lus.sluit()

    def _automatisch_veilig(self) -> None:
        try:
            self._automatisch()
        except Exception as e:
            print(f"Automatische taak mislukt: {e}", file=sys.stderr)


# ---------------------------------------------------------------------------
CAMERA_STATUS_TEKST = {0: "nog niet gevraagd", 1: "beperkt (beheerd)", 2: "geweigerd", 3: "toegestaan",
                       None: "onbekend (kan het niet nagaan)"}


_CAMERA_FOUT_GEMELD: list = []


def _av_capture_device():
    """AVCaptureDevice rechtstreeks uit macOS laden.

    Bewust niet via het pakket pyobjc-framework-AVFoundation: dat laadt ook CoreMedia, en
    dat faalt op sommige Macs ('Library not loaded: libswiftCoreMedia.dylib'). Zo is
    alleen pyobjc-core nodig (zit al bij de menubalk).
    """
    import objc  # type: ignore

    objc.loadBundle("AVFoundation", {}, bundle_path="/System/Library/Frameworks/AVFoundation.framework")
    try:
        objc.registerMetaDataForSelector(
            b"AVCaptureDevice",
            b"requestAccessForMediaType:completionHandler:",
            {"arguments": {3: {"callable": {"retval": {"type": b"v"},
                                            "arguments": {0: {"type": b"^v"}, 1: {"type": b"Z"}}}}}},
        )
    except Exception:
        pass
    return objc.lookUpClass("AVCaptureDevice")


AV_MEDIA_TYPE_VIDEO = "vide"  # waarde van AVMediaTypeVideo


def _camera_status() -> Optional[int]:
    """0 = nog niet gevraagd, 1 = beperkt, 2 = geweigerd, 3 = toegestaan; None = onbekend."""
    if sys.platform != "darwin":
        return None
    try:
        return int(_av_capture_device().authorizationStatusForMediaType_(AV_MEDIA_TYPE_VIDEO))
    except Exception as e:
        if not _CAMERA_FOUT_GEMELD:
            _CAMERA_FOUT_GEMELD.append(1)
            print(f"Camera-status niet op te vragen: {e}", file=sys.stderr)
        return None


def _vraag_camera_toegang() -> None:
    """Vraag cameratoestemming op de hoofdthread (anders kan OpenCV er niet op wachten)."""
    status = _camera_status()
    print(f"Camera-toestemming bij start: {CAMERA_STATUS_TEKST.get(status, status)}")
    if status == 0:
        try:
            _av_capture_device().requestAccessForMediaType_completionHandler_(
                AV_MEDIA_TYPE_VIDEO, lambda ok: print(f"Camera-toestemming gegeven: {bool(ok)}")
            )
        except Exception as e:
            print(f"Camera-toestemming vragen mislukt: {e}")
    if status is not None:
        # OpenCV mag dan zelf niet meer vragen (dat kan niet vanuit de meet-thread).
        # Weten we de status niet, dan laten we OpenCV het wel proberen: liever een vraag te veel.
        os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")


def _menubalk(dienst: Dienst) -> bool:
    """Toont het niveau in de Mac-menubalk. False als dat niet kan (geen Mac / geen rumps)."""
    if sys.platform != "darwin":
        return False
    try:
        import rumps  # type: ignore
    except ImportError:
        return False

    from energieplanner import config as cfg
    from energieplanner.kalibratie import voeg_zelfinschatting_toe
    from energieplanner.model import KSS_OMSCHRIJVING

    from .meldingen import systeemmelding

    def planner_map() -> Path:
        return dienst.planner.map if dienst.planner else cfg.data_map()

    def titel(s: dict) -> str:
        """Wat er in de menubalk staat (instelbaar in het dashboard)."""
        stijl = (dienst.planner.inst.menubalk if dienst.planner else "bolletje+cijfer") or "bolletje+cijfer"
        stip = NIVEAU_STIP.get(s.get("niveau"), "○")
        getal = f"{s['kss']:.0f}"
        delen = {"bolletje": [stip], "cijfer": [getal]}.get(stijl.split(",")[0], [stip, getal])
        at = s.get("alert_tot")
        if "tijd" in stijl and at and not s.get("slaapt_volgens_planning"):
            try:
                rest = datetime.fromisoformat(str(at[0])) - datetime.now().astimezone()
                minuten = max(0, int(rest.total_seconds() // 60))
                delen.append(f"{minuten // 60}:{minuten % 60:02d}")
            except (TypeError, ValueError):
                pass
        return " ".join(delen)

    def melding(titel: str, tekst: str) -> None:
        threading.Thread(target=systeemmelding, args=(titel, tekst, False), daemon=True).start()

    def toon(item, tekst: str) -> None:
        item.title = tekst or " "
        try:
            item._menuitem.setHidden_(not tekst)
        except Exception:
            pass

    class App(rumps.App):
        def __init__(self):
            super().__init__("Energie", title="○", quit_button=None)
            # Elke regel een eigen naam: rumps gebruikt de titel als sleutel, en dubbele
            # (lege) titels zouden anders stilletjes wegvallen.
            self.r_nu = rumps.MenuItem("Bezig met starten…")
            self.r_fase = rumps.MenuItem("fase")
            # Menuregels worden niet afgebroken: lange uitleg over meerdere regels verdelen.
            self.r_uitleg = rumps.MenuItem("uitleg")
            self.r_uitleg2 = rumps.MenuItem("uitleg2")
            self.r_uitleg3 = rumps.MenuItem("uitleg3")
            self.r_alert = rumps.MenuItem("alert")
            self.r_bed = rumps.MenuItem("bed")
            self.r_camera = rumps.MenuItem("Camera-toegang openen…", callback=self.camera_instellingen)
            self.r_dashboard = rumps.MenuItem("Dashboard openen…", callback=self.open_dashboard)
            voel = rumps.MenuItem("Hoe slaperig voel ik me?")
            for k in range(1, 10):
                voel.add(rumps.MenuItem(f"{k} - {KSS_OMSCHRIJVING[k]}", callback=self.maak_voel(k)))
            inst_menu = rumps.MenuItem("Instellingen")
            inst_menu.add(rumps.MenuItem("Kies map met slaapgegevens…", callback=self.kies_slaap))
            inst_menu.add(rumps.MenuItem("Agenda kiezen…", callback=self.koppel_agenda))
            self.r_herinner = rumps.MenuItem("Herinneringen", callback=self.wissel_herinneringen)
            inst_menu.add(self.r_herinner)
            koffie = rumps.MenuItem("Cafeïne genoteerd")
            from energieplanner.dagboek import CAFEINE_MG

            for soort, (naam, _mg) in CAFEINE_MG.items():
                koffie.add(rumps.MenuItem(naam, callback=self.maak_koffie(soort)))
            dutje = self.r_dutje = rumps.MenuItem("Ik ga een dutje doen", callback=self.dutje)
            achteraf = rumps.MenuItem("Dutje gedaan (hoe lang lag je?)")
            for m in (20, 30, 45, 60, 90, 120):
                achteraf.add(rumps.MenuItem(f"{m} minuten gelegen", callback=self.maak_dutje_achteraf(m)))
            self.menu = [
                self.r_dashboard,
                None,
                self.r_nu,
                self.r_fase,
                self.r_uitleg,
                self.r_uitleg2,
                self.r_uitleg3,
                self.r_alert,
                self.r_bed,
                self.r_camera,
                None,
                voel,
                koffie,
                dutje,
                achteraf,
                rumps.MenuItem("Pauzeer 30 minuten", callback=lambda _: dienst.lus.pauzeer(30)),
                rumps.MenuItem("Pauzeer 2 uur", callback=lambda _: dienst.lus.pauzeer(120)),
                rumps.MenuItem("Hervat", callback=lambda _: dienst.lus.hervat()),
                rumps.MenuItem("Ik ben nu uitgerust (opnieuw meten)", callback=lambda _: dienst.lus.herkalibreer()),
                None,
                rumps.MenuItem("Reactietest (3 minuten)…", callback=self.reactietest),
                rumps.MenuItem("Dagoverzicht en advies…", callback=self.overzicht),
                inst_menu,
                rumps.MenuItem("Hoe werkt het?", callback=self.uitleg),
                rumps.MenuItem("Stoppen", callback=self.stoppen),
            ]
            self.timer = rumps.Timer(self.ververs, 5)
            self.timer.start()
            self._welkom_gedaan = False

        def open_dashboard(self, _):
            from .dashboard import open_in_browser

            open_in_browser()

        def maak_koffie(self, soort: str):
            def klik(_):
                from energieplanner.dagboek import log_cafeine

                inst = cfg.laad(planner_map())
                mg = log_cafeine(planner_map(), datetime.now(inst.tz), soort)
                melding("Genoteerd", f"~{mg:.0f} mg cafeïne")

            return klik

        def dutje(self, _):
            from energieplanner.dagboek import dutje_bezig, start_dutje, stop_dutje

            inst = cfg.laad(planner_map())
            nu = datetime.now(inst.tz)
            if dutje_bezig(planner_map()) is None:
                start_dutje(planner_map(), nu)
                dienst.lus.pauzeer(240, "dutje")  # camera uit tijdens je dutje
                self.r_dutje.title = "Ik ben wakker (dutje stoppen)"
                return
            minuten = stop_dutje(planner_map(), nu)
            dienst.lus.hervat(alleen_reden="dutje")
            self.r_dutje.title = "Ik ga een dutje doen"
            if dienst.planner:
                dienst.planner._laatste_poging = datetime.min
            if minuten:
                melding("Dutje opgeslagen", f"~{minuten} minuten geslapen; je energiecurve wordt bijgewerkt.")

        def maak_dutje_achteraf(self, m: int):
            def klik(_):
                from energieplanner.dagboek import dutje_achteraf

                inst = cfg.laad(planner_map())
                minuten = dutje_achteraf(planner_map(), datetime.now(inst.tz), m)
                if dienst.planner:
                    dienst.planner._laatste_poging = datetime.min
                if minuten:
                    melding("Dutje opgeslagen", f"{m} minuten gelegen, ~{minuten} minuten geslapen.")

            return klik

        def maak_voel(self, k: int):
            def klik(_):
                inst = cfg.laad(planner_map())
                voeg_zelfinschatting_toe(planner_map(), datetime.now(inst.tz), k)
                melding("Genoteerd", f"KSS {k}: {KSS_OMSCHRIJVING[k]}. Dank je!")

            return klik

        def ververs(self, _):
            if not self._welkom_gedaan:
                self._welkom_gedaan = True
                self.welkom()
            s = dienst.status
            if dienst.stop_event.is_set():
                rumps.quit_application()
                return
            if s.get("gepauzeerd"):
                self.title = "⏸"
                toon(self.r_nu, "Gepauzeerd (camera uit)")
            elif s.get("monitor_status") == "te donker" and s.get("bron") != "camera":
                self.title = NIVEAU_STIP.get(s.get("niveau"), "○")
                toon(self.r_nu, f"Te donker voor de camera; voorspeld: {s.get('niveau') or '-'}")
            elif s.get("wacht_op_camera") and s.get("kss") is None:
                self.title = "○"
                toon(self.r_nu, "Wacht op toestemming voor de camera…")
            elif s.get("kss") is not None:
                self.title = titel(s)
                bron = "gemeten" if s.get("bron") == "camera" else "voorspeld"
                cam = f" · camera: {s['camera_tekst']}" if s.get("camera_tekst") and bron == "voorspeld" else ""
                toon(self.r_nu, f"Nu: {s.get('niveau')} (KSS {s['kss']:.0f}, {bron}){cam}")
            else:
                self.title = "○"
                toon(self.r_nu, "Camera niet beschikbaar" if s.get("camera_fout") else "Nog geen gegevens")
            if s.get("slaapt_volgens_planning"):
                toon(self.r_fase, f"Na je bedtijd ({_tijd(s.get('bedtijd'))}): tijd om te slapen")
            else:
                toon(self.r_fase, f"Fase: {s['fase']} tot {_tijd(s.get('fase_tot'))}" if s.get("fase") else "")
            import textwrap

            regels = textwrap.wrap(s.get("fase_uitleg") or "", 55)
            if len(regels) > 3:
                regels = regels[:2] + [textwrap.shorten(" ".join(regels[2:]), 55, placeholder="…")]
            for item, regel in zip((self.r_uitleg, self.r_uitleg2, self.r_uitleg3), regels + ["", "", ""]):
                toon(item, ("   " if item is not self.r_uitleg else "") + regel if regel else "")
            at = s.get("alert_tot")
            if at:
                alert = f"Alert tot ~{_tijd(at[0])} (tussen {_tijd(at[1])} en {_tijd(at[2])})"
            elif s.get("kss") is not None and s["kss"] < 5 and s.get("bedtijd") and not s.get("slaapt_volgens_planning"):
                alert = f"Alert tot je bedtijd (~{_tijd(s['bedtijd'])})"
            else:
                alert = ""
            toon(self.r_alert, alert)
            toon(self.r_bed, f"Lichten uit vanavond ~{_tijd(s.get('bedtijd'))}"
                 if s.get("bedtijd") and not s.get("slaapt_volgens_planning") else "")
            cam_status = _camera_status()
            geweigerd = cam_status in (0, 1, 2)
            toon(self.r_camera, "⚠️ Camera toestaan…" if geweigerd else "")
            if s.get("camera_fout") and not geweigerd and s.get("kss") is None:
                toon(self.r_nu, "Camera niet beschikbaar (laptop dicht of in gebruik?)")
            inst = dienst.planner.inst if dienst.planner else None
            self.r_herinner.state = 1 if (inst is None or inst.herinneringen) else 0

        def welkom(self):
            vlag = data_map() / "welkom_gedaan"
            if vlag.exists():
                return
            rumps.alert(
                "Welkom bij Energie",
                "Het bolletje rechtsboven laat zien hoe alert je bent:\n"
                "🟢 alert   🟡 neutraal   🟠 slaperig   🔴 zeer slaperig\n\n"
                "De camera meet hoe lang je ogen dicht zijn en hoe je knippert. Er wordt nooit beeld "
                "opgeslagen of verstuurd; alleen getallen, op deze Mac.\n\n"
                "Bril, lenzen of een vieze bril: het past zich binnen een paar minuten vanzelf aan.",
            )
            systeemmelding("Werkt dit?", "Als je deze melding ziet, werken de meldingen.", False)
            if not cfg.laad(planner_map()).slaapbron:
                self.kies_slaap(None, uitleg=True)
            rumps.alert("Dashboard", "In het dashboard zie je je energie van vandaag, kies je welke agenda "
                        "bepaalt hoe laat je op moet (bijvoorbeeld Helder), en vul je de vragenlijst in.")
            self.open_dashboard(None)
            try:
                vlag.write_text("ja", encoding="utf-8")
            except OSError:
                pass

        def kies_slaap(self, _, uitleg: bool = False):
            from energieplanner.bronnen import kies_map_dialoog, zoek_health_auto_export

            gevonden = zoek_health_auto_export(max_seconden=10)
            if gevonden and rumps.alert(
                "Slaapgegevens", f"Ik vond Health Auto Export-gegevens in:\n{gevonden}\n\nDeze gebruiken?",
                ok="Ja", cancel="Andere map kiezen",
            ) == 1:
                kies = gevonden
            else:
                if uitleg:
                    rumps.alert("Slaapgegevens", "Kies de map waarin Health Auto Export je gegevens zet "
                                "(in Finder: iCloud Drive > Health Auto Export), of de map met export.xml.")
                kies = kies_map_dialoog("Kies de map met je slaapgegevens")
            if kies:
                cfg.wijzig(lambda i: setattr(i, "slaapbron", str(kies)), planner_map())
                melding("Slaapgegevens", f"Ingesteld: {kies}")

        def koppel_agenda(self, _):
            from energieplanner.agenda import agenda_toegang

            # Agenda's kies je in het dashboard (Helder, of alleen bepaalde Apple-agenda's).
            # Voor Apple Agenda is eerst toestemming nodig; die vragen we hier (op de hoofdthread).
            if rumps.alert("Agenda kiezen", "Wil je Helder gebruiken, of bepaalde agenda's uit Apple Agenda?",
                           ok="Helder", cancel="Apple Agenda") == 1:
                self.open_dashboard(None)
                return
            ok = agenda_toegang(vragen=True, wacht_s=300)
            if ok:
                rumps.alert("Kies je agenda's", "Vink in het dashboard aan welke agenda's meetellen. "
                            "Agenda's van anderen (zoals diensten van familie) laat je uit.")
                self.open_dashboard(None)
            elif ok is False:
                rumps.alert("Geen toegang", "Zet 'Energie' aan bij Systeeminstellingen > Privacy en beveiliging "
                            "> Agenda's, en kies dan nog eens 'Agenda koppelen'.")
                subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Calendars"])
            else:
                rumps.alert("Niet beschikbaar", "Apple Agenda kan op dit systeem niet worden gelezen.")

        def wissel_herinneringen(self, _):
            cfg.wijzig(lambda i: setattr(i, "herinneringen", not i.herinneringen), planner_map())

        def camera_instellingen(self, _):
            if _camera_status() == 0:
                # Nog nooit gevraagd: nu vragen (dit is de hoofdthread, dus macOS toont de vraag).
                _vraag_camera_toegang()
                return
            rumps.alert(
                "Camera toestaan",
                "Energie mag de camera nog niet gebruiken.\n\n"
                "Zo zet je het aan:\n"
                "1. Klik op OK; Systeeminstellingen opent bij 'Camera'.\n"
                "2. Zet het schakelaartje bij 'Energie' aan.\n"
                "3. Kies 'Stop en open opnieuw' als dat gevraagd wordt.",
            )
            subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera"])

        def overzicht(self, _):
            def maak():
                pad = data_map() / "overzicht.txt"
                tekst = ""
                for opdracht in ("vandaag", "advies", "planning"):
                    tekst += subprocess.run(
                        [sys.executable, "-m", "energieplanner", opdracht],
                        capture_output=True, text=True, timeout=180,
                    ).stdout + "\n\n"
                pad.write_text(tekst, encoding="utf-8")
                subprocess.Popen(["open", "-a", "TextEdit", str(pad)])

            threading.Thread(target=maak, daemon=True).start()

        def reactietest(self, _):
            # Apart proces: het testvenster en de menubalk zitten elkaar dan niet in de weg.
            subprocess.Popen([sys.executable, "-m", "vermoeidheidsmonitor.pvt"])

        def uitleg(self, _):
            pad = Path(__file__).resolve().parents[2] / "docs" / "hulp.txt"
            subprocess.Popen(["open", "-a", "TextEdit", str(pad)] if pad.exists() else ["open", str(data_map())])

        def stoppen(self, _):
            # Tot de volgende keer inloggen (of tot je Energie zelf weer opent): de
            # herstart-controle van de LaunchAgent zetten we voor deze sessie uit.
            agent = Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"
            subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(agent)], capture_output=True)
            dienst.stop_event.set()
            rumps.quit_application()

    app = App()
    try:
        _scherm_waarnemer(dienst)
    except Exception as e:  # nooit de hele dienst laten vallen op de schermwaarnemer
        print(f"Schermwaarnemer niet beschikbaar: {e}", file=sys.stderr)
    try:  # geen 'Python'-icoon in het Dock
        import AppKit  # type: ignore

        AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    except Exception:
        pass
    app.run()
    return True


def _scherm_waarnemer(dienst: Dienst) -> None:
    """Pauzeer de camera als het scherm vergrendeld is of slaapt; hervat daarna."""
    try:
        from AppKit import NSWorkspace  # type: ignore
        from Foundation import NSDistributedNotificationCenter, NSObject  # type: ignore
    except ImportError:
        return

    class Waarnemer(NSObject):
        # Vergrendeld en scherm-slaapt zijn aparte vlaggen, los van een pauze die je zelf zet.
        def vergrendeld_(self, _):
            dienst.lus.scherm_vergrendeld = True

        def ontgrendeld_(self, _):
            dienst.lus.scherm_vergrendeld = False

        def slaapt_(self, _):
            dienst.lus.scherm_slaapt = True

        def wakker_(self, _):
            dienst.lus.scherm_slaapt = False  # bij een vergrendelscherm blijft 'vergrendeld' staan

    w = Waarnemer.alloc().init()
    dc = NSDistributedNotificationCenter.defaultCenter()
    dc.addObserver_selector_name_object_(w, "vergrendeld:", "com.apple.screenIsLocked", None)
    dc.addObserver_selector_name_object_(w, "ontgrendeld:", "com.apple.screenIsUnlocked", None)
    wc = NSWorkspace.sharedWorkspace().notificationCenter()
    wc.addObserver_selector_name_object_(w, "slaapt:", "NSWorkspaceScreensDidSleepNotification", None)
    wc.addObserver_selector_name_object_(w, "wakker:", "NSWorkspaceScreensDidWakeNotification", None)
    _scherm_waarnemer.bewaar = w  # type: ignore[attr-defined]  # niet laten opruimen


def _log_naar_bestand(map_: Path) -> None:
    if sys.stdout is not None and sys.stdout.isatty():
        return
    pad = map_ / "achtergrond.log"
    try:
        _log_draaien(pad)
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
    _vraag_camera_toegang()
    dienst = Dienst(map_)
    dienst_ref["d"] = dienst
    for sig in (signal.SIGTERM, signal.SIGINT, getattr(signal, "SIGHUP", None)):
        if sig is None:
            continue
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


def _mac_app(app: Path) -> None:
    """Maakt Energie.app: een klein Mac-programma dat de dienst start.

    Zo vraagt macOS toestemming (camera, agenda) voor 'Energie' in plaats van voor
    Terminal of Python, en staat het als 'Energie' in de lijsten van Systeeminstellingen.
    """
    log = data_map() / "achtergrond-start.log"
    # '; exit 0': stopt de dienst (afmelden, herstart), dan geen AppleScript-foutvenster.
    cmd = " ".join(shlex.quote(c) for c in _programma()) + f" >> {shlex.quote(str(log))} 2>&1; exit 0"
    script = f'do shell script "{cmd.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"'
    kenmerk = app / "Contents" / "Resources" / "energie-script.txt"
    if kenmerk.exists() and kenmerk.read_text(encoding="utf-8") == script:
        return  # ongewijzigd: niet opnieuw bouwen (anders vraagt macOS de toestemmingen opnieuw)
    if app.exists():
        subprocess.run(["rm", "-rf", str(app)], check=True)
    subprocess.run(["osacompile", "-o", str(app), "-e", script], check=True)
    info = app / "Contents" / "Info.plist"
    with open(info, "rb") as f:
        plist = plistlib.load(f)
    plist.update(
        {
            "CFBundleIdentifier": APP_ID,
            "CFBundleName": "Energie",
            "LSUIElement": True,  # geen icoon in het Dock
            "NSCameraUsageDescription": "Energie meet via de camera hoe slaperig je bent. "
            "Er wordt nooit beeld opgeslagen of verstuurd.",
            "NSCalendarsFullAccessUsageDescription": "Energie gebruikt je afspraken om je wektijd te plannen.",
            "NSCalendarsUsageDescription": "Energie gebruikt je afspraken om je wektijd te plannen.",
        }
    )
    with open(info, "wb") as f:
        plistlib.dump(plist, f)
    kenmerk.write_text(script, encoding="utf-8")
    # Na het aanpassen opnieuw (lokaal) ondertekenen, anders klopt de handtekening niet meer.
    subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=False)


def _wacht_tot_gestopt(max_s: float = 25.0) -> None:
    eind = time.monotonic() + max_s
    while time.monotonic() < eind:
        nog_dienst = stuur("status", timeout=1.0) is not None
        applet = subprocess.run(["pgrep", "-f", "Energie.app/Contents/MacOS/applet"], capture_output=True).returncode == 0
        if not nog_dienst and not applet:
            return
        time.sleep(1.0)


def autostart(aan: bool) -> int:
    if sys.platform == "darwin":
        app = Path.home() / "Applications" / "Energie.app"
        agent = Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"
        uid = str(os.getuid())
        if aan:
            app.parent.mkdir(parents=True, exist_ok=True)
            data_map().mkdir(parents=True, exist_ok=True)
            stuur("stop")
            _wacht_tot_gestopt()
            _mac_app(app)
            agent.parent.mkdir(parents=True, exist_ok=True)
            with open(agent, "wb") as f:
                plistlib.dump(
                    {
                        "Label": APP_ID,
                        "ProgramArguments": ["/usr/bin/open", "-g", str(app)],
                        "RunAtLoad": True,
                        # Elke 10 minuten: draait hij al, dan doet dit niets; is hij gecrasht, dan start hij weer.
                        # ('Stoppen' in het menu zet dit uit tot de volgende keer inloggen.)
                        "StartInterval": 600,
                        "AssociatedBundleIdentifiers": [APP_ID],
                    },
                    f,
                )
            subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(agent)], capture_output=True)
            subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(agent)], capture_output=True)
            subprocess.Popen(["open", "-g", str(app)])
            print(f"Autostart aan: {app} start bij het inloggen en draait nu.")
        else:
            subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(agent)], capture_output=True)
            agent.unlink(missing_ok=True)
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
    if opdracht == "dashboard":
        from .dashboard import main as dashboard_main

        return dashboard_main()
    if opdracht == "autostart":
        return autostart(len(argv) < 2 or argv[1].lower() in ("aan", "on"))
    if opdracht == "camera":
        print(f"Camera-toestemming voor dit programma: {CAMERA_STATUS_TEKST.get(_camera_status(), '?')}")
        antwoord = stuur("status")
        if antwoord is None:
            print("De dienst draait niet.")
        else:
            print(f"Toestemming van de dienst (Energie): "
                  f"{CAMERA_STATUS_TEKST.get(antwoord.get('camera_toestemming'), '?')}")
            print(f"Camera: {antwoord.get('camera_tekst') or '-'}; beelden per seconde: {antwoord.get('fps') or '-'}; "
                  f"fout: {antwoord.get('camera_fout') or '-'}")
        log = data_map() / "achtergrond.log"
        if log.exists():
            regels = [r for r in log.read_text(encoding="utf-8", errors="replace").splitlines() if r.strip()]
            print("\nLaatste regels uit het logboek:")
            print("\n".join(regels[-15:]))
        return 0
    if opdracht in ("status", "pauze", "hervat", "herkalibreer", "stop"):
        antwoord = stuur(" ".join(argv))
        if antwoord is None:
            print("De dienst draait niet. Start hem door Energie te openen (Programma's of Spotlight).")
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
