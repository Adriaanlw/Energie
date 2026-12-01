"""Energie moet Helders versleuteling exact zo ontsleutelen als Helder zelf (crypto.js)."""

import base64
import hashlib
import json
import os
from datetime import date

import pytest
from hulp_planner import TZ

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402

from energieplanner.helder import (  # noqa: E402
    HelderKoppeling,
    naar_verplichtingen,
    norm_herstelsleutel,
    pak_gegevenssleutel_uit,
)

CODE = "7KQ2-M9XD-ABCD-EFGH-JKMN-PQRS-TVWX-YZ01"


def _doos(sleutel, data: bytes, aad: str) -> dict:
    iv = os.urandom(12)
    return {"v": 1, "iv": base64.b64encode(iv).decode(), "ct": base64.b64encode(AESGCM(sleutel).encrypt(iv, data, aad.encode())).decode()}


def _helder_database():
    """Bouw versleutelde gegevens precies zoals Helder ze maakt."""
    dk = os.urandom(32)
    zout = os.urandom(16)
    rk = hashlib.pbkdf2_hmac("sha256", norm_herstelsleutel(CODE).encode(), zout, 600_000, 32)
    ring = {"kdf": "PBKDF2-SHA256", "it": 600_000, "salt": base64.b64encode(zout).decode(),
            "box": _doos(rk, dk, "helder-recovery")}
    items = [
        {"id": "e1", "kind": "event", "title": "Werkoverleg", "date": "2026-12-03", "time": "09:00", "allDay": False, "role": "Work"},
        {"id": "e2", "kind": "event", "title": "Verjaardag", "date": "2026-12-04", "time": None, "allDay": True},
        {"id": "e3", "kind": "event", "title": "Tandarts", "date": "2026-12-05", "time": "08:15", "allDay": False, "role": "Personal"},
        {"id": "a1", "kind": "action", "title": "Iets doen"},
    ]
    rijen = [{"id": i["id"], "data": _doos(dk, json.dumps(i).encode(), i["id"])} for i in items]
    rijen.append({"id": "kapot", "data": {"v": 1, "iv": "AAAAAAAAAAAAAAAA", "ct": "AAAA"}})
    return ring, rijen


def test_herstelsleutel_normaliseren():
    assert norm_herstelsleutel("7kq2m9xdabcdefghjkmnpqrstvwxyz01") == CODE
    assert norm_herstelsleutel("te kort") == ""


def test_ontsleutelen_en_alleen_lezen(tmp_path, monkeypatch):
    ring, rijen = _helder_database()
    assert len(pak_gegevenssleutel_uit(ring, CODE)) == 32
    with pytest.raises(ValueError):
        pak_gegevenssleutel_uit(ring, "0000-0000-0000-0000-0000-0000-0000-0000")

    verzoeken = []

    def nep(self, pad, methode="GET", body=None, token=None):
        verzoeken.append((methode, pad))
        if pad.startswith("/auth/v1/token"):
            return {"access_token": "a", "refresh_token": "r2"}
        if pad.startswith("/rest/v1/keyring"):
            return [{"recovery": ring}]
        if pad.startswith("/rest/v1/items"):
            return rijen
        raise AssertionError(pad)

    monkeypatch.setattr(HelderKoppeling, "_verzoek", nep)
    monkeypatch.setattr("energieplanner.helder.sys.platform", "linux")  # geheimen in een testbestand
    k = HelderKoppeling("https://x.supabase.co", "sb_publishable_x", tmp_path)
    from energieplanner.helder import bewaar_geheim

    bewaar_geheim("refresh", "r1", tmp_path)
    k.zet_herstelsleutel(CODE)
    afspraken = k.afspraken()
    assert {a["title"] for a in afspraken} == {"Werkoverleg", "Verjaardag", "Tandarts"}
    # Alleen-lezen: geen enkel verzoek dat naar de items-tabel schrijft.
    assert all(m == "GET" for m, p in verzoeken if p.startswith("/rest/v1/"))

    v = naar_verplichtingen(afspraken, TZ, date(2026, 12, 1), date(2026, 12, 31))
    assert [x.titel for x in v] == ["Werkoverleg", "Tandarts"]  # hele-dag telt niet
    alleen_werk = naar_verplichtingen(afspraken, TZ, date(2026, 12, 1), date(2026, 12, 31), spaces=["work"])
    assert [x.titel for x in alleen_werk] == ["Werkoverleg"]
