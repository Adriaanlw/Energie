"""Systeemmeldingen op macOS, Windows en Linux, zonder het programma op te houden."""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
from typing import Callable, Optional

from .score import ZEER_SLAPERIG


def _osascript_tekst(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ps_tekst(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def systeemmelding(titel: str, tekst: str, geluid: bool = True) -> bool:
    """Toont een melding. Geeft False als dat op dit systeem niet lukte."""
    try:
        if sys.platform == "darwin":
            script = f"display notification {_osascript_tekst(tekst)} with title {_osascript_tekst(titel)}"
            if geluid:
                script += ' sound name "Glass"'
            subprocess.run(["osascript", "-e", script], check=True, timeout=10, capture_output=True)
            return True
        if sys.platform == "win32":
            try:
                from plyer import notification  # type: ignore

                notification.notify(title=titel, message=tekst, app_name="Vermoeidheidsmonitor", timeout=10)
                return True
            except Exception:
                pass
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms;"
                "$n=New-Object System.Windows.Forms.NotifyIcon;"
                "$n.Icon=[System.Drawing.SystemIcons]::Information;$n.Visible=$true;"
                f"$n.ShowBalloonTip(10000,{_ps_tekst(titel)},{_ps_tekst(tekst)},'Info');"
                "Start-Sleep -Seconds 11;$n.Dispose()"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                check=True,
                timeout=20,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return True
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", titel, tekst], check=True, timeout=10, capture_output=True)
            return True
    except Exception:
        return False
    return False


class Melder:
    """Bepaalt wanneer er een melding komt, met pauzes ertussen zodat het niet gaat zeuren."""

    def __init__(
        self,
        moe_pauze_s: float,
        lang_dicht_pauze_s: float,
        geluid: bool = True,
        verstuur: Optional[Callable[[str, str, bool], bool]] = None,
    ):
        self.moe_pauze_s = moe_pauze_s
        self.lang_dicht_pauze_s = lang_dicht_pauze_s
        self.geluid = geluid
        self._verstuur = verstuur or systeemmelding
        self._laatst: dict[str, float] = {}
        self.verstuurd: list[tuple[float, str, str]] = []

    def _mag(self, soort: str, t: float, pauze: float) -> bool:
        vorige = self._laatst.get(soort)
        return vorige is None or t - vorige >= pauze

    def _stuur(self, soort: str, t: float, titel: str, tekst: str) -> None:
        self._laatst[soort] = t
        self.verstuurd.append((t, titel, tekst))
        print(f"\n[{titel}] {tekst}", flush=True)
        if self.geluid:
            print("\a", end="", flush=True)
        threading.Thread(target=self._verstuur, args=(titel, tekst, self.geluid), daemon=True).start()

    def verwerk(self, t: float, niveau: Optional[str], gebeurtenissen: list[str]) -> None:
        if "lang_dicht" in gebeurtenissen and self._mag("lang_dicht", t, self.lang_dicht_pauze_s):
            self._stuur(
                "lang_dicht",
                t,
                "Je ogen vielen dicht",
                "Je ogen waren langer dan anderhalve seconde dicht. Sta even op, drink water of neem pauze.",
            )
        if niveau == ZEER_SLAPERIG and self._mag("moe", t, self.moe_pauze_s):
            self._stuur(
                "moe",
                t,
                "Je lijkt erg slaperig",
                "Tijd voor een pauze: loop even weg van het scherm, haal frisse lucht of drink water.",
            )
