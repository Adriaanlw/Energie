import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta

import pytest

from energieplanner import config as cfg
from energieplanner.dagboek import beoordeel_cafeine, cafeine_in_lichaam, lees_cafeine, lees_dutjes, log_cafeine, log_dutje


@pytest.fixture()
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("ENERGIEPLANNER_DATA", str(tmp_path))
    monkeypatch.setenv("VERMOEIDHEID_DATA", str(tmp_path / "monitor"))
    from energieplanner.dienst import Planner
    from vermoeidheidsmonitor.dashboard import maak_server

    try:
        s = maak_server(Planner(tmp_path))
    except OSError:
        pytest.skip("poort 47232 bezet")
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield tmp_path
    s.shutdown()
    s.server_close()


def _post(pad, body, kop=True, herkomst=None):
    req = urllib.request.Request("http://127.0.0.1:47232" + pad, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **({"X-Energie": "1"} if kop else {}),
                                          **({"Origin": herkomst} if herkomst else {})})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def test_dashboard_toont_en_noteert(server):
    html = urllib.request.urlopen("http://127.0.0.1:47232/", timeout=10).read().decode()
    assert "<title>Energie</title>" in html
    data = json.loads(urllib.request.urlopen("http://127.0.0.1:47232/api/overzicht", timeout=30).read())
    assert "dutje_bezig" in data
    assert data["dag"]["curve"] and "kss" in data["nu"]
    assert _post("/api/voel", {"kss": 4})["ok"]
    assert _post("/api/cafeine", {"soort": "espresso"})["ok"]
    assert "Uitslag" in _post("/api/vragenlijst", {"antwoorden": [2] * 19, "wekker_op_vrije_dagen": True})["tekst"]
    inst = cfg.laad(server)
    assert inst.vragenlijst["score"] == 3+3+2+3+3+3+3+2+2+3+2+3+2+3+2+3+3+3+2 and inst.vragenlijst["rmeq_score"] == 3+3+3+3+2 and inst.wekker_op_vrije_dagen is True
    assert _post("/api/instelling", {"sleutel": "menubalk", "waarde": "cijfer"})["ok"]
    assert cfg.laad(server).menubalk == "cijfer"


def test_andere_websites_mogen_niets_wijzigen(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        _post("/api/voel", {"kss": 9}, kop=False)
    assert e.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as e:
        _post("/api/voel", {"kss": 9}, herkomst="https://kwaadaardig.example")
    assert e.value.code == 403
    with pytest.raises(urllib.error.HTTPError):
        _post("/api/instelling", {"sleutel": "slaapbron", "waarde": "/"})  # niet instelbaar via het dashboard


def test_cafeine_afbraak_en_dutjes(tmp_path):
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Amsterdam")
    t = datetime(2026, 12, 1, 15, 0, tzinfo=tz)
    log_cafeine(tmp_path, t, "dubbele espresso")
    inname = lees_cafeine(tmp_path, tz)
    assert cafeine_in_lichaam(inname, t) == pytest.approx(130)
    assert cafeine_in_lichaam(inname, t + timedelta(hours=5)) == pytest.approx(65)
    oordeel = beoordeel_cafeine(inname, t, datetime(2026, 12, 1, 23, 0, tzinfo=tz))
    assert oordeel.bij_bedtijd_mg > 40
    log_dutje(tmp_path, t, 20)
    d = lees_dutjes(tmp_path, tz)
    assert len(d) == 1 and d[0].duur_u == pytest.approx(1 / 3)


def test_apple_agenda_zonder_gekozen_agendas_gebruikt_niets(tmp_path):
    from energieplanner.dienst import _laad_agenda

    inst = cfg.Instellingen(agenda="mac", agenda_kalenders=[])
    verpl, melding = _laad_agenda(inst, datetime(2026, 12, 1).date(), datetime(2026, 12, 20).date())
    assert verpl == [] and "nog geen agenda's gekozen" in melding


def test_dutje_start_stop_zonder_gokken(tmp_path):
    from zoneinfo import ZoneInfo

    from energieplanner.dagboek import dutje_bezig, start_dutje, stop_dutje

    tz = ZoneInfo("Europe/Amsterdam")
    t = datetime(2026, 12, 2, 14, 0, tzinfo=tz)
    start_dutje(tmp_path, t)
    assert dutje_bezig(tmp_path) is not None
    assert stop_dutje(tmp_path, t + timedelta(minutes=30)) == 20  # 30 min gelegen - 10 min inslapen
    assert dutje_bezig(tmp_path) is None
    start_dutje(tmp_path, t)
    assert stop_dutje(tmp_path, t + timedelta(minutes=10)) == 6  # kort: hooguit 40% eraf
    assert len(lees_dutjes(tmp_path, tz)) == 2


def test_helder_space_uitsluiten():
    from zoneinfo import ZoneInfo

    from energieplanner.helder import naar_verplichtingen

    tz = ZoneInfo("Europe/Amsterdam")
    afspraken = [
        {"kind": "event", "title": "Les", "date": "2026-12-03", "time": "09:00", "role": "Persoonlijk"},
        {"kind": "event", "title": "Dienst", "date": "2026-12-03", "time": "06:30", "role": "Moeder"},
    ]
    v = naar_verplichtingen(afspraken, tz, datetime(2026, 12, 1).date(), datetime(2026, 12, 9).date(),
                            uitsluiten=["moeder"])
    assert [x.titel for x in v] == ["Les"]
