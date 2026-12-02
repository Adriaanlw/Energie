"""Het dashboard: een lokale webpagina (alleen op deze Mac, http://127.0.0.1:47232).

Draait in de achtergronddienst; los starten kan ook: `energie dashboard`.
Er gaat niets het internet op: de pagina en de gegevens komen van deze Mac zelf.

Veiligheid: de server luistert alleen op 127.0.0.1. Wijzigingen (POST) moeten een eigen
kopregel meesturen en van deze pagina zelf komen, zodat andere websites in je browser
niets kunnen aanpassen.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Optional

POORT = 47232
ADRES = f"http://127.0.0.1:{POORT}"
HTML = Path(__file__).resolve().parent / "dashboard.html"

INSTELBAAR = {
    "menubalk": str,
    "herinneringen": bool,
    "agenda": lambda v: None if v in (None, "", "geen") else str(v),
    "agenda_kalenders": list,
    "helder_spaces": list,
    "helder_spaces_uit": list,
    "wektijd": lambda v: None if v in (None, "") else str(v),
    "slaapbehoefte_u": lambda v: None if v in (None, "") else float(v),
    "voorbereiding_min": int,
    "wekker_op_vrije_dagen": bool,
    "vrije_dagen": lambda v: sorted({int(x) for x in v if 0 <= int(x) <= 6}),
}


def _t(x) -> Optional[str]:
    return None if x is None else x.isoformat(timespec="minutes")


def overzicht(planner, live: Optional[dict] = None) -> dict:
    """Alles wat het dashboard toont, als JSON-vriendelijke gegevens."""
    from energieplanner.agenda import mac_agendanamen
    from energieplanner.chronotype import MEQ_VRAGEN, chronotype_samenvatting, tijd_tekst
    from energieplanner.dag import analyse_nu
    from energieplanner.dagboek import CAFEINE_MG, beoordeel_cafeine, lees_cafeine
    from energieplanner.dagen import herstel_advies, slaapschuld
    from energieplanner.dienst import adviezen
    from energieplanner.helder import lees_geheim
    from energieplanner.model import KSS_OMSCHRIJVING, kss_niveau

    inst = planner.inst
    nu = datetime.now(inst.tz)
    planner.ververs(nu, wacht=planner.ctx is None)
    ctx = planner.ctx
    if ctx is None:
        return {"fout": "Nog bezig met laden..."}
    v = planner._voorspelling(nu)
    n = analyse_nu(v, nu, (live or {}).get("correctie") or 0.0)
    eind = v.bedtijd + timedelta(hours=1)
    curve = []
    t = v.wakker + timedelta(minutes=10)  # op het wekmoment zelf telt het model nog als slaap
    while t <= eind:
        curve.append({"t": _t(t), "kss": round(v.curve.kss_op(t), 2)})
        t += timedelta(minutes=10)
    kort = {
        "Opstaan": "Elke dag rond dezelfde tijd, ook in het weekend.",
        "Daglichtlamp": "20-30 min daglichtlamp (10.000 lux), binnen een uur na opstaan.",
        "Ochtendlicht": "Binnen een uur na opstaan naar buiten: 10-30 min.",
        "Cafeïne": "Eerste koffie mag; stop op tijd (zie tijd).",
        "Dutje (optioneel)": "Alleen als je wilt: 10-20 min of ~90 min.",
        "Avondzon": "Even naar buiten rond zonsondergang (zwak bewijs).",
        "Sport": "Zware training liefst 2 uur voor bedtijd klaar.",
        "Licht dimmen": "Lage, warme lampen; scherm warmer en zachter.",
        "Naar bed": "Lichten uit; koel, donker en stil.",
    }
    kort["Cafeïne"] = f"Laatste koffie uiterlijk {(v.bedtijd - timedelta(hours=8)):%H:%M}."
    adv = [
        {"tijd": _t(a.tijd), "titel": a.onderwerp, "kort": kort.get(a.onderwerp, a.tekst.split(". ")[0]),
         "lang": a.tekst, "bewijs": a.bewijs}
        for a in adviezen(ctx, v.datum)
    ]
    schuld, nachten = slaapschuld(ctx.episodes, ctx.slaapbehoefte_u, v.datum)
    cafe = beoordeel_cafeine(lees_cafeine(planner.map, inst.tz), nu, v.bedtijd)
    kal = inst.kalibratie_obj
    try:
        from energieplanner.config import data_map

        helder_ok = bool(lees_geheim("dk", data_map()))
    except Exception:
        helder_ok = False
    try:
        kalenders = mac_agendanamen() if sys.platform == "darwin" else []
    except Exception:
        kalenders = []
    return {
        "nu": {
            "tijd": _t(nu),
            "kss": round((live or {}).get("kss") or n.kss, 1),
            "kss_voorspeld": round(n.kss, 1),
            "niveau": (live or {}).get("niveau") or kss_niveau(n.kss),
            "omschrijving": KSS_OMSCHRIJVING[int(round((live or {}).get("kss") or n.kss))],
            "bron": (live or {}).get("bron") or "voorspelling",
            "camera": (live or {}).get("camera_tekst"),
            "fase": n.fase.naam if n.fase else None,
            "fase_tot": _t(n.fase.tot) if n.fase else None,
            "fase_uitleg": n.fase.uitleg if n.fase else None,
            "alert_tot": [_t(x) for x in n.alert_tot] if n.alert_tot else None,
            "alert_vanaf": _t(n.alert_vanaf),
            "na_bedtijd": nu > v.bedtijd,
        },
        "dag": {
            "datum": v.datum.isoformat(),
            "wakker": _t(v.wakker),
            "bedtijd": _t(v.bedtijd),
            "piek": _t(v.piek),
            "dip": _t(v.dip),
            "tweede_piek": _t(v.tweede_piek),
            "zekerheid_min": round(v.klok.onzekerheid_u * 60),
            "curve": curve,
            "fasen": [{"naam": f.naam, "van": _t(f.van), "tot": _t(f.tot)} for f in v.fasen],
        },
        "advies": adv,
        "planning": [
            {"datum": p.datum.isoformat(), "op": tijd_tekst(p.wektijd), "bed": tijd_tekst(p.bedtijd), "reden": p.reden}
            for p in ctx.wekplan[:7]
        ],
        "slaap": {
            "behoefte": ctx.slaapbehoefte_u,
            "behoefte_bron": ctx.slaapbehoefte_bron,
            "schuld": schuld,
            "nachten": nachten,
            "schuld_tekst": herstel_advies(schuld),
        },
        "chronotype": {
            "regels": chronotype_samenvatting(ctx.chronotype, inst.vragenlijst, kal.fase_correctie_u if kal else 0.0),
            "vragen": [{"vraag": q, "opties": [o for o, _ in opts]} for q, opts in MEQ_VRAGEN],
            "antwoorden": (inst.vragenlijst or {}).get("antwoorden")
            if (inst.vragenlijst or {}).get("soort") == "meq" else None,
            "wekker_op_vrije_dagen": inst.wekker_op_vrije_dagen,
        },
        "dutje_bezig": _t(__import__("energieplanner.dagboek", fromlist=["x"]).dutje_bezig(planner.map)),
        "cafeine": {"tekst": cafe.tekst, "nu_mg": round(cafe.nu_mg), "soorten": {k: v[0] for k, v in CAFEINE_MG.items()}},
        "persoonlijk": {
            "kalibratie": None if not kal else {"dagen": kal.dagen, "uren": round(kal.uren, 1)},
            "nachten": ctx.klok.nachten,
        },
        "agenda": {
            "bron": inst.agenda,
            "fout": ctx.agenda_fout,
            "helder_gekoppeld": helder_ok,
            "helder_url": inst.helder_url,
            "helder_email": inst.helder_email,
            "helder_spaces": inst.helder_spaces,
            "helder_spaces_uit": inst.helder_spaces_uit,
            "mac_kalenders": kalenders,
            "mac_gekozen": inst.agenda_kalenders,
            "verplichtingen": [
                {"start": _t(x.start), "titel": x.titel} for x in ctx.verplichtingen if x.start >= nu
            ][:8],
        },
        "instellingen": {
            "menubalk": inst.menubalk,
            "herinneringen": inst.herinneringen,
            "wektijd": inst.wektijd,
            "slaapbehoefte_u": inst.slaapbehoefte_u,
            "voorbereiding_min": inst.voorbereiding_min,
            "slaapbron": inst.slaapbron,
            "alles_vrij": len(inst.vrije_dagen) == 7,
        },
        "live": live or {},
        "reactietest": _reactietest(),
    }


def _reactietest() -> list[dict]:
    from .pvt import alle_uitslagen

    uit = []
    for r in alle_uitslagen()[:20]:
        try:
            uit.append({"tijd": r["tijd"], "missers": int(r["missers"]), "valse_starts": int(r["valse_starts"] or 0),
                        "mediaan_ms": float(r["mediaan_ms"]) if r.get("mediaan_ms") else None})
        except (KeyError, ValueError):
            continue
    return uit


def verwerk_actie(planner, pad: str, data: dict, acties: dict[str, Callable]) -> dict:
    from energieplanner import config as cfg
    from energieplanner.chronotype import MEQ_IN_RMEQ, meq_uitslag, rmeq_uitslag
    from energieplanner.dagboek import log_cafeine
    from energieplanner.kalibratie import voeg_zelfinschatting_toe

    inst = planner.inst
    nu = datetime.now(inst.tz)
    if pad == "/api/voel":
        voeg_zelfinschatting_toe(planner.map, nu, int(data["kss"]))
        return {"ok": True, "tekst": "Genoteerd. Dank je!"}
    if pad == "/api/cafeine":
        mg = log_cafeine(planner.map, nu, data["soort"], float(data.get("aantal", 1)))
        return {"ok": True, "tekst": f"Genoteerd: ~{mg:.0f} mg cafeïne."}
    if pad == "/api/dutje/achteraf":
        from energieplanner.dagboek import dutje_achteraf

        minuten = dutje_achteraf(planner.map, nu, float(data["minuten"]))
        planner._laatste_poging = datetime.min
        if minuten is None:
            return {"ok": True, "tekst": "Niet opgeslagen (tussen 5 minuten en 4 uur)."}
        return {"ok": True, "tekst": f"Dutje opgeslagen: {int(data['minuten'])} min gelegen, ~{minuten} min geslapen."}
    if pad == "/api/dutje":
        from energieplanner.dagboek import dutje_bezig, start_dutje, stop_dutje

        if dutje_bezig(planner.map) is None:
            start_dutje(planner.map, nu)
            return {"ok": True, "tekst": "Slaap lekker. Druk op 'Ik ben wakker' als je opstaat."}
        minuten = stop_dutje(planner.map, nu)
        planner._laatste_poging = datetime.min  # meteen opnieuw rekenen
        if minuten is None:
            return {"ok": True, "tekst": "Niet opgeslagen (korter dan 5 min of langer dan 4 uur)."}
        return {"ok": True, "tekst": f"Dutje opgeslagen: ~{minuten} min geslapen."}
    if pad == "/api/vragenlijst":
        ant = [int(x) for x in data["antwoorden"]]
        score, cat = meq_uitslag(ant)
        kort, _ = rmeq_uitslag([ant[i] for i in MEQ_IN_RMEQ])

        def zet(i):
            i.vragenlijst = {"soort": "meq", "antwoorden": ant, "score": score, "categorie": cat,
                             "rmeq_score": kort, "datum": nu.date().isoformat()}
            if "wekker_op_vrije_dagen" in data:
                i.wekker_op_vrije_dagen = bool(data["wekker_op_vrije_dagen"])

        cfg.wijzig(zet, planner.map)
        return {"ok": True, "tekst": f"Uitslag: {cat} (score {score} van 86)."}
    if pad == "/api/reactietest/wis":
        from .pvt import verwijder

        n = verwijder(data.get("tijd"))
        return {"ok": True, "tekst": f"{n} test{'s' if n != 1 else ''} verwijderd."}
    if pad == "/api/instelling":
        sleutel, waarde = data["sleutel"], data.get("waarde")
        if sleutel not in INSTELBAAR:
            raise ValueError("onbekende instelling")
        waarde = INSTELBAAR[sleutel](waarde)
        if sleutel == "wektijd" and waarde:
            cfg.uur_uit_tekst(waarde)
        cfg.wijzig(lambda i: setattr(i, sleutel, waarde), planner.map)
        return {"ok": True}
    if pad.startswith("/api/helder/"):
        from energieplanner.helder import HelderKoppeling

        stap = pad.rsplit("/", 1)[1]
        if stap == "mail":
            def zet(i):
                i.helder_url = data["url"].strip().rstrip("/").removesuffix("/rest/v1")
                i.helder_sleutel = data["sleutel"].strip()
                i.helder_email = data["email"].strip()

            inst = cfg.wijzig(zet, planner.map)
            HelderKoppeling(inst.helder_url, inst.helder_sleutel, cfg.data_map()).stuur_inlogmail(inst.helder_email)
            return {"ok": True, "tekst": "Inlogmail verstuurd. Kopieer de link uit de mail (niet aantikken)."}
        k = HelderKoppeling(inst.helder_url, inst.helder_sleutel, cfg.data_map())
        if stap == "link":
            k.bevestig(inst.helder_email or "", data["link"])
            return {"ok": True, "tekst": "Ingelogd. Vul nu je herstelsleutel in."}
        if stap == "herstelsleutel":
            k.zet_herstelsleutel(data["code"])
            cfg.wijzig(lambda i: setattr(i, "agenda", "helder"), planner.map)
            planner._laatste_poging = datetime.min
            return {"ok": True, "tekst": "Helder gekoppeld (alleen lezen)."}
    if pad in acties:
        return acties[pad](data) or {"ok": True}
    raise ValueError("onbekende actie")


def maak_server(planner, live: Callable[[], dict] = lambda: {}, acties: Optional[dict] = None) -> ThreadingHTTPServer:
    acties = acties or {}

    class Behandelaar(BaseHTTPRequestHandler):
        def log_message(self, *a):  # stil
            pass

        def _json(self, code: int, data) -> None:
            body = json.dumps(data, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                body = HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                 "script-src 'self' 'unsafe-inline'; img-src 'self' data:")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/overzicht":
                try:
                    self._json(200, overzicht(planner, live()))
                except Exception as e:
                    self._json(500, {"fout": str(e)})
            else:
                self._json(404, {"fout": "niet gevonden"})

        def do_POST(self):
            # Alleen vanaf deze pagina zelf (geen andere websites).
            herkomst = self.headers.get("Origin")
            if self.headers.get("X-Energie") != "1" or (herkomst and herkomst != ADRES):
                return self._json(403, {"fout": "niet toegestaan"})
            try:
                lengte = min(int(self.headers.get("Content-Length") or 0), 100_000)
                data = json.loads(self.rfile.read(lengte) or b"{}")
                self._json(200, verwerk_actie(planner, self.path, data, acties))
            except Exception as e:
                self._json(400, {"fout": str(e)})

    return ThreadingHTTPServer(("127.0.0.1", POORT), Behandelaar)


def start_op_achtergrond(planner, live: Callable[[], dict], acties: Optional[dict] = None) -> Optional[ThreadingHTTPServer]:
    try:
        server = maak_server(planner, live, acties)
    except OSError as e:
        print(f"Dashboard kon niet starten: {e}", file=sys.stderr)
        return None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def open_in_browser() -> None:
    if sys.platform == "darwin":
        subprocess.Popen(["open", ADRES])
    else:
        import webbrowser

        webbrowser.open(ADRES)


def main() -> int:
    """`energie dashboard`: opent het dashboard (start een eigen server als de dienst niet draait)."""
    from energieplanner.dienst import Planner

    from .besturing import stuur

    if stuur("status", timeout=1.0) is not None:
        open_in_browser()
        return 0
    server = maak_server(Planner())
    print(f"Dashboard op {ADRES} (stoppen met Ctrl+C)")
    open_in_browser()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
