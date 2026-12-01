"""Besturing van de achtergronddienst via een lokale poort (alleen deze computer).

Dezelfde poort zorgt er ook voor dat er nooit twee exemplaren tegelijk de
camera gebruiken: het tweede exemplaar merkt dat de poort bezet is.

Opdrachten (één regel tekst): status, pauze <minuten>, pauze, hervat,
herkalibreer, stop.
"""

from __future__ import annotations

import json
import socket
import threading
from typing import Callable, Optional

POORT = 47231
ADRES = "127.0.0.1"


class Server:
    def __init__(self, verwerk: Callable[[str], dict]):
        self._verwerk = verwerk
        self._sock: Optional[socket.socket] = None

    def start(self) -> bool:
        """False als er al een dienst draait."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind((ADRES, POORT))
        except OSError:
            s.close()
            return False
        s.listen(4)
        self._sock = s
        threading.Thread(target=self._lus, daemon=True).start()
        return True

    def _lus(self) -> None:
        while self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(2)
                try:
                    regel = conn.recv(1024).decode("utf-8", "replace").strip()
                    antwoord = self._verwerk(regel)
                except Exception as e:  # nooit de dienst laten crashen
                    antwoord = {"fout": str(e)}
                try:
                    conn.sendall(json.dumps(antwoord, default=str).encode("utf-8"))
                except OSError:
                    pass

    def stop(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None


def stuur(opdracht: str, timeout: float = 3.0) -> Optional[dict]:
    """Stuurt een opdracht naar de draaiende dienst. None = er draait niets."""
    try:
        with socket.create_connection((ADRES, POORT), timeout=timeout) as s:
            s.sendall(opdracht.encode("utf-8"))
            s.shutdown(socket.SHUT_WR)
            data = b""
            while True:
                stuk = s.recv(65536)
                if not stuk:
                    break
                data += stuk
        return json.loads(data.decode("utf-8")) if data else {}
    except (OSError, ValueError):
        return None
