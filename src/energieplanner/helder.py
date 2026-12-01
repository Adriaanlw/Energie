"""Je agenda uit Helder lezen. Alleen lezen: er wordt nooit iets naar Helder geschreven.

Helder bewaart alles versleuteld (AES-GCM) met je gegevenssleutel, op je apparaten en
in je eigen Supabase-database. Energie leest je afspraken zo:

1. Eenmalig inloggen bij je Supabase-project met een eigen sessie (de link uit de
   inlogmail plakken). Helder zelf blijft gewoon ingelogd.
2. Eenmalig je herstelsleutel invullen. Daarmee pakt Energie je gegevenssleutel uit,
   precies zoals een nieuw apparaat van Helder dat doet (PBKDF2-SHA256, 600.000 rondes).
3. Daarna haalt Energie elke keer alleen de items op (GET-verzoeken), ontsleutelt ze
   op deze Mac en gebruikt alleen de afspraken (kind 'event').

De gegevenssleutel en de inlogsessie staan in de macOS-sleutelhanger, niet in een bestand.
De herstelsleutel zelf wordt niet bewaard.

Welke afspraken tellen: alleen afspraken met een tijd (geen hele-dag-items), en optioneel
alleen bepaalde "spaces" van Helder (bijv. alleen Werk) en niet die met bepaalde woorden.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from pathlib import Path
from typing import Iterable, Optional

from .agenda import Verplichting

KDF_IT = 600_000
ALFABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
DIENST = "nl.energie.helder"  # naam in de sleutelhanger


# ---------------------------------------------------------------------------
# Versleuteling (gelijk aan Helder: App/Js/Kern/crypto.js)
def norm_herstelsleutel(s: str) -> str:
    t = re.sub(r"[\s-]", "", str(s or "").upper()).replace("O", "0")
    t = re.sub(r"[IL]", "1", t)
    if not re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{32}", t):
        return ""
    return "-".join(t[i : i + 4] for i in range(0, 32, 4))


def open_doos(sleutel: bytes, doos: dict, aad: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not isinstance(doos, dict) or doos.get("v") != 1:
        raise ValueError("geen versleutelde doos")
    return AESGCM(sleutel).decrypt(base64.b64decode(doos["iv"]), base64.b64decode(doos["ct"]), aad.encode())


def pak_gegevenssleutel_uit(ingepakt: dict, herstelsleutel: str) -> bytes:
    code = norm_herstelsleutel(herstelsleutel)
    if not code:
        raise ValueError("Dat lijkt geen herstelsleutel: 32 letters en cijfers (8 groepjes van 4).")
    it = min(5_000_000, max(KDF_IT, int(ingepakt.get("it") or 0)))
    sleutel = hashlib.pbkdf2_hmac("sha256", code.encode(), base64.b64decode(ingepakt["salt"]), it, 32)
    try:
        return open_doos(sleutel, ingepakt["box"], "helder-recovery")
    except Exception:
        raise ValueError("Deze herstelsleutel past niet. Controleer elk groepje van vier.") from None


def ontsleutel_item(dk: bytes, item_id: str, doos: dict) -> dict:
    return json.loads(open_doos(dk, doos, item_id).decode("utf-8"))


# ---------------------------------------------------------------------------
# Sleutelhanger (macOS); elders een bestand dat alleen jij kunt lezen
def _bestand(map_: Path) -> Path:
    return map_ / ".helder-geheim.json"


def bewaar_geheim(naam: str, waarde: str, map_: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(
            ["security", "add-generic-password", "-U", "-s", DIENST, "-a", naam, "-w", waarde],
            check=True, capture_output=True,
        )
        return
    pad = _bestand(map_)
    data = json.loads(pad.read_text()) if pad.exists() else {}
    data[naam] = waarde
    pad.parent.mkdir(parents=True, exist_ok=True)
    pad.write_text(json.dumps(data))
    pad.chmod(0o600)


def lees_geheim(naam: str, map_: Path) -> Optional[str]:
    if sys.platform == "darwin":
        r = subprocess.run(["security", "find-generic-password", "-s", DIENST, "-a", naam, "-w"],
                           capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    pad = _bestand(map_)
    return json.loads(pad.read_text()).get(naam) if pad.exists() else None


def wis_geheimen(map_: Path) -> None:
    if sys.platform == "darwin":
        for naam in ("dk", "refresh"):
            subprocess.run(["security", "delete-generic-password", "-s", DIENST, "-a", naam], capture_output=True)
    else:
        _bestand(map_).unlink(missing_ok=True)


# ---------------------------------------------------------------------------
@dataclass
class HelderKoppeling:
    url: str  # https://xxxx.supabase.co
    sleutel: str  # publishable/anon key (bedoeld om in een app te staan)
    map: Path

    def _verzoek(self, pad: str, methode: str = "GET", body=None, token: Optional[str] = None):
        kop = {"apikey": self.sleutel, "Content-Type": "application/json"}
        if token:
            kop["Authorization"] = f"Bearer {token}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url.rstrip("/") + pad, data=data, headers=kop, method=methode)
        import ssl

        try:
            import certifi

            ctx = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=30, context=ctx) as r:  # noqa: S310 - je eigen project
            tekst = r.read().decode("utf-8")
        return json.loads(tekst) if tekst else None

    # -- eenmalig instellen -------------------------------------------------
    def stuur_inlogmail(self, email: str) -> None:
        """Supabase stuurt een inlogmail (net als in Helder). Hooguit 2 per uur."""
        self._verzoek("/auth/v1/otp", "POST", {"email": email, "create_user": False})

    def bevestig(self, email: str, link_of_code: str) -> None:
        """Rond het inloggen af met de link uit de mail (of de 6-cijferige code)."""
        s = link_of_code.strip()
        if s.isdigit():
            body = {"type": "email", "email": email, "token": s}
        else:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(s).query)
            frag = urllib.parse.parse_qs(urllib.parse.urlparse(s).fragment)
            hash_ = (q.get("token_hash") or q.get("token") or frag.get("token_hash") or [""])[0]
            soort = (q.get("type") or ["magiclink"])[0]
            if not hash_:
                raise ValueError("In deze link staat geen inlogcode. Kopieer de hele link uit de mail.")
            body = {"type": soort, "token_hash": hash_}
        sessie = self._verzoek("/auth/v1/verify", "POST", body)
        bewaar_geheim("refresh", sessie["refresh_token"], self.map)

    def zet_herstelsleutel(self, herstelsleutel: str) -> None:
        token = self._toegang()
        ring = self._verzoek("/rest/v1/keyring?select=recovery", token=token)
        if not ring or not ring[0].get("recovery"):
            raise ValueError("In je Helder-database staat (nog) geen versleutelingssleutel. Staat synchroniseren aan?")
        dk = pak_gegevenssleutel_uit(ring[0]["recovery"], herstelsleutel)
        bewaar_geheim("dk", base64.b64encode(dk).decode(), self.map)

    # -- gebruik ------------------------------------------------------------
    def _toegang(self) -> str:
        refresh = lees_geheim("refresh", self.map)
        if not refresh:
            raise RuntimeError("Nog niet ingelogd bij Helder (zie het dashboard: Agenda).")
        sessie = self._verzoek("/auth/v1/token?grant_type=refresh_token", "POST", {"refresh_token": refresh})
        bewaar_geheim("refresh", sessie["refresh_token"], self.map)  # Supabase draait de sessie door
        return sessie["access_token"]

    def afspraken(self) -> list[dict]:
        dk_b64 = lees_geheim("dk", self.map)
        if not dk_b64:
            raise RuntimeError("Herstelsleutel nog niet ingevuld (zie het dashboard: Agenda).")
        dk = base64.b64decode(dk_b64)
        token = self._toegang()
        uit, van = [], 0
        while True:
            rijen = self._verzoek(
                f"/rest/v1/items?select=id,data&deleted=eq.false&order=id.asc&limit=1000&offset={van}", token=token
            ) or []
            for r in rijen:
                try:
                    item = ontsleutel_item(dk, r["id"], r["data"])
                except Exception:
                    continue  # niet (goed) versleuteld: overslaan, net als Helder
                if isinstance(item, dict) and item.get("kind") == "event":
                    uit.append(item)
            if len(rijen) < 1000:
                return uit
            van += 1000


def naar_verplichtingen(
    afspraken: Iterable[dict], tz: tzinfo, van: date, tot: date,
    spaces: Iterable[str] = (), negeer: Iterable[str] = (), uitsluiten: Iterable[str] = (),
) -> list[Verplichting]:
    """Helder-afspraken -> verplichtingen. Hele-dag-items en 'gedaan' tellen niet."""
    patronen = [re.compile(p, re.IGNORECASE) for p in negeer]
    gekozen = {s.lower() for s in spaces}
    weg = {s.lower() for s in uitsluiten}
    uit = []
    for e in afspraken:
        if e.get("allDay") or not e.get("time") or not e.get("date"):
            continue
        space = str(e.get("role") or "").lower()
        if (gekozen and space not in gekozen) or space in weg:
            continue
        titel = str(e.get("title") or "")
        if any(p.search(titel) for p in patronen):
            continue
        try:
            d = date.fromisoformat(e["date"])
            u, m = (int(x) for x in str(e["time"]).split(":")[:2])
        except (ValueError, TypeError):
            continue
        if van <= d <= tot:
            uit.append(Verplichting(datetime(d.year, d.month, d.day, u, m, tzinfo=tz), titel))
    return sorted(uit, key=lambda v: v.start)
