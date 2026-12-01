from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from hulp_planner import TZ, nachten

from energieplanner.advies import dagadvies, scenario_eerder_op, scenario_later_naar_bed
from energieplanner.agenda import Verplichting, eerste_per_dag, lees_ics
from energieplanner.chronotype import bepaal_chronotype, schat_klokstand, tijd_tekst
from energieplanner.dag import voorspel_dag
from energieplanner.dagen import DagRij, beste_slaapduur, slaapschuld, verbanden
from energieplanner.kalibratie import kalibreer
from energieplanner.model import Kalibratie
from energieplanner.reis import maak_reisplan
from energieplanner.schema import maak_wekplan
from energieplanner.zon import zon

DAG = date(2026, 11, 30)


# --- chronotype ---------------------------------------------------------------
def test_mctq_berekening():
    # Werkdagen 23:00-07:00 (8 u, midslaap 3:00); weekend 01:00-10:00 (9 u, midslaap 5:30).
    eps = nachten(DAG, 28, 23.0, 7.0, weekend_inslapen=1.0, weekend_wakker=10.0)
    ct = bepaal_chronotype(eps)
    assert ct.msf == pytest.approx(5.5)
    assert ct.msw == pytest.approx(3.0)
    # SDgem = (5*8 + 2*9)/7 = 8.2857 ; MSFsc = 5.5 - (9 - 8.2857)/2 = 5.1429
    assert ct.msfsc == pytest.approx(5.5 - (9 - (5 * 8 + 2 * 9) / 7) / 2, abs=1e-6)
    assert ct.categorie_3 == "laat chronotype"
    assert ct.sociale_jetlag == pytest.approx(2.5)


def test_chronotype_met_vrije_dagen_uit_agenda():
    eps = nachten(DAG, 14, 0.0, 8.0)
    vrij = {DAG - timedelta(days=i) for i in range(0, 14, 2)}
    ct = bepaal_chronotype(eps, vrije_data=vrij)
    assert ct.vrije_nachten == 7


def test_tijd_tekst():
    assert tijd_tekst(-0.5) == "23:30"
    assert tijd_tekst(3.75) == "03:45"


def test_klokstand_onzekerheid_daalt_met_gegevens():
    weinig = schat_klokstand(nachten(DAG, 3))
    veel = schat_klokstand(nachten(DAG, 28))
    assert veel.onzekerheid_u < weinig.onzekerheid_u


# --- zon ---------------------------------------------------------------------
def test_zon_groningen_bekende_waarden():
    winter = zon(date(2026, 12, 21), 53.22, 6.57, TZ)
    zomer = zon(date(2026, 6, 21), 53.22, 6.57, TZ)
    assert winter.opkomst.date() == date(2026, 12, 21)
    assert (winter.opkomst.hour, winter.opkomst.minute // 10) == (8, 4)  # ~08:46
    assert (zomer.ondergang.hour, zomer.ondergang.minute // 10) == (22, 0)  # ~22:04
    assert 7.3 < winter.daglengte_u < 7.6


def test_zon_tegen_astral():
    astral = pytest.importorskip("astral")
    from astral.sun import sun

    for lat, lon, naam in [(53.22, 6.57, "Europe/Amsterdam"), (35.68, 139.7, "Asia/Tokyo"), (40.7, -74.0, "America/New_York")]:
        tz = ZoneInfo(naam)
        for d in (date(2026, 3, 20), date(2026, 6, 21), date(2026, 12, 21)):
            z = zon(d, lat, lon, tz)
            s = sun(astral.LocationInfo("x", "x", naam, lat, lon).observer, date=d, tzinfo=tz)
            assert abs((z.opkomst - s["sunrise"]).total_seconds()) < 180
            assert abs((z.ondergang - s["sunset"]).total_seconds()) < 180


# --- advies -------------------------------------------------------------------
def test_advies_winter_daglichtlamp_en_volgorde():
    klok = schat_klokstand(nachten(DAG, 28))
    adv = dagadvies(date(2026, 12, 21), klok, TZ, 53.22, 6.57, 8.0, 15, wektijd_u=7.0)
    onderwerpen = [a.onderwerp for a in adv]
    assert "Daglichtlamp" in onderwerpen  # zon pas om 08:46
    tijden = [a.tijd for a in adv]
    assert tijden == sorted(tijden)
    bed = next(a for a in adv if a.onderwerp == "Naar bed")
    assert (bed.tijd.hour, bed.tijd.minute) == (22, 45)  # 7:00 - 8 u - 15 min
    dutje = next(a for a in adv if a.onderwerp.startswith("Dutje"))
    assert dutje.tijd <= bed.tijd - timedelta(hours=8, minutes=20)


def test_advies_zomer_naar_buiten():
    klok = schat_klokstand(nachten(DAG, 28))
    adv = dagadvies(date(2026, 6, 21), klok, TZ, 53.22, 6.57, 8.0, 15, wektijd_u=7.0)
    assert "Ochtendlicht" in [a.onderwerp for a in adv]


def test_scenarios():
    klok = schat_klokstand(nachten(DAG, 28))
    assert any("hooguit 1 uur later" in r for r in scenario_later_naar_bed(klok, 2))
    assert any("fel licht" in r for r in scenario_eerder_op(klok, 2))
    assert any("minuten" in r for r in scenario_eerder_op(klok, 2, dagen=5))


# --- reis ---------------------------------------------------------------------
def test_korte_reis_blijft_op_thuistijd():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("America/New_York"), date(2027, 3, 1), date(2027, 3, 3))
    assert plan.strategie == "op thuistijd blijven"


def test_lange_reis_oost_vervroegen():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("Asia/Dubai"), date(2027, 3, 1), date(2027, 3, 20))
    assert plan.strategie == "klok vervroegen"
    assert plan.verschil_u == pytest.approx(3.0)
    # Vervroegen: licht in de ochtend, gedimd in de avond voor bedtijd; nooit licht tijdens je slaap.
    _controleer_vensters(plan)
    for d in plan.dagen:
        assert d.vermijd_licht[1] == d.bedtijd
        assert d.zoek_licht[1] <= d.bedtijd
    assert plan.terugreis is not None and plan.terugreis.strategie == "klok verlaten"


def test_ver_oostwaarts_liever_verlaten():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("Australia/Sydney"), date(2027, 3, 1), date(2027, 3, 25))
    assert plan.strategie == "klok verlaten"


def test_west_verlaten():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("America/New_York"), date(2027, 3, 1), date(2027, 3, 20))
    assert plan.strategie == "klok verlaten"
    assert plan.verschil_u == pytest.approx(-6.0)
    assert plan.dagen[-1].opmerkingen[-1].startswith("Klaar")
    # Verlaten: licht in de avond voor bedtijd, en de ochtend na het opstaan juist niet.
    _controleer_vensters(plan)
    for vorige, d in zip(plan.dagen, plan.dagen[1:]):
        assert d.zoek_licht[1] == d.bedtijd
        if d.plaats == vorige.plaats:
            assert d.vermijd_licht[0] == vorige.wektijd  # vanaf je (lokale) wektijd die ochtend
        assert "zonnebril" in " ".join(d.opmerkingen)


def _controleer_vensters(plan):
    """Elke nacht ~je gewone slaapduur; licht zoeken nooit midden in je slaap."""
    for d in plan.dagen:
        duur = (d.wektijd - d.bedtijd).total_seconds() / 3600
        assert 7.0 <= duur <= 9.0, (d.datum, d.bedtijd, d.wektijd)
        assert not (d.bedtijd < d.zoek_licht[0] < d.wektijd), d


def test_reis_over_zomertijd_blijft_kloppen():
    """Een reis waarin thuis de zomertijd ingaat, eindigt op dezelfde lokale tijden."""
    klok = schat_klokstand(nachten(DAG, 28))
    a = maak_reisplan(klok, TZ, ZoneInfo("Asia/Tokyo"), date(2027, 3, 26), date(2027, 4, 10))
    b = maak_reisplan(klok, TZ, ZoneInfo("Asia/Tokyo"), date(2027, 4, 6), date(2027, 4, 21))
    assert a.dagen[-1].wektijd.hour == b.dagen[-1].wektijd.hour


def test_klein_verschil():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("Europe/London"), date(2027, 3, 1), date(2027, 3, 20))
    assert plan.strategie == "geen aanpassing nodig"


# --- wekplan + agenda ---------------------------------------------------------
def _v(d: date, u: int, titel="College") -> Verplichting:
    return Verplichting(datetime(d.year, d.month, d.day, u, tzinfo=TZ), titel)


def test_wekplan_vervroegt_geleidelijk_voor_verplichting():
    start = date(2026, 12, 1)
    verplichting = start + timedelta(days=10)
    plan = maak_wekplan(start, 14, natuurlijk=9.0, eerste_verplichting={verplichting: _v(verplichting, 9)},
                        voorbereiding_min=60, huidige_wektijd=9.0)
    w = {p.datum: p.wektijd for p in plan}
    assert w[verplichting] == pytest.approx(8.0)
    assert w[verplichting - timedelta(days=1)] == pytest.approx(8.5)
    assert w[verplichting - timedelta(days=2)] == pytest.approx(9.0)
    assert "geleidelijk vervroegen" in plan[9].reden
    # daarna weer terug naar natuurlijk, max 1 uur per dag later
    assert w[verplichting + timedelta(days=1)] == pytest.approx(9.0)


def test_wekplan_zonder_verplichtingen_naar_natuurlijk_ritme():
    plan = maak_wekplan(date(2026, 12, 1), 7, natuurlijk=9.5, eerste_verplichting={}, huidige_wektijd=7.0)
    assert [round(p.wektijd, 2) for p in plan[:4]] == [8.0, 9.0, 9.5, 9.5]


ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//NL
BEGIN:VEVENT
UID:1
DTSTART;TZID=Europe/Amsterdam:20261201T090000
DTEND;TZID=Europe/Amsterdam:20261201T100000
RRULE:FREQ=WEEKLY;BYDAY=TU,TH
SUMMARY:Werk
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;VALUE=DATE:20261202
DTEND;VALUE=DATE:20261203
SUMMARY:Vakantie
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART;TZID=Europe/Amsterdam:20261202T080000
DTEND;TZID=Europe/Amsterdam:20261202T083000
SUMMARY:Verjaardag oma bellen
END:VEVENT
END:VCALENDAR
"""


def test_ics_met_herhaling_en_negeren():
    pytest.importorskip("recurring_ical_events")
    v = lees_ics(ICS, TZ, date(2026, 12, 1), date(2026, 12, 10), negeer=["verjaardag"])
    dagen = [x.start.date() for x in v]
    assert dagen == [date(2026, 12, 1), date(2026, 12, 3), date(2026, 12, 8), date(2026, 12, 10)]
    eerste = eerste_per_dag(v)
    assert eerste[date(2026, 12, 3)].start.hour == 9


# --- slaapschuld + verbanden -----------------------------------------------------
def test_slaapschuld():
    assert slaapschuld(nachten(DAG, 14, 23.0, 7.0), 8.0, DAG)[0] == pytest.approx(0.0, abs=0.01)
    schuld, n = slaapschuld(nachten(DAG, 14, 0.0, 7.0), 8.0, DAG)  # 7 u, 1 u te kort
    assert n == 14
    assert schuld == pytest.approx(7.0, abs=0.01)  # 1 u per nacht x 7
    assert slaapschuld([], 8.0, DAG) == (None, 0)


def _rij(i, slaap, kss, daglicht=None):
    return DagRij(DAG - timedelta(days=i), slaap, None, None, None, daglicht, None, None, kss, 300)


def test_verbanden_en_beste_slaapduur():
    rng = np.random.default_rng(1)
    rijen = []
    for i in range(30):
        slaap = 6 + (i % 5) * 0.5  # 6..8
        kss = 7 - (slaap - 6) * 1.5 + rng.normal(0, 0.2)
        rijen.append(_rij(i, slaap, kss, daglicht=float(rng.integers(0, 120))))
    vb = {v.factor: v for v in verbanden(rijen)}
    assert vb["slaapduur vannacht"].rho < -0.8
    assert vb["slaapduur vannacht"].sterkte == "sterk"
    assert abs(vb["daglicht"].rho) < 0.4
    assert beste_slaapduur(rijen)[0] == 8.0


def test_te_weinig_dagen_geen_verbanden():
    assert verbanden([_rij(i, 7, 4) for i in range(5)]) == []


# --- kalibratie -----------------------------------------------------------------
def test_kalibratie_vindt_verschoven_klok_terug():
    """Eigen inschattingen van iemand wiens klok 1,5 uur later loopt: de kalibratie moet dat vinden."""
    eps = nachten(DAG, 40)
    waarheid = Kalibratie(fase_correctie_u=1.5)
    zelf = []
    for i in range(12):
        d = DAG - timedelta(days=i)
        v = voorspel_dag(eps, d, TZ, kalibratie=waarheid, met_banden=False)
        for uur in (8, 11, 14, 17, 20, 22):
            t = datetime(d.year, d.month, d.day, uur, tzinfo=TZ)
            zelf.append((t, round(v.curve.kss_op(t))))
    res = kalibreer(eps, [], TZ, zelfinschattingen=zelf)
    assert res.kalibratie is not None
    assert res.kalibratie.fase_correctie_u == pytest.approx(1.5, abs=0.5)
    assert res.verklaarde_variantie > 0.6


def test_kalibratie_camera_alleen_alert_trekt_model_niet_alerter():
    """Lage camerawaarden ('geen tekenen van slaperigheid') zijn een bovengrens, geen exacte KSS."""
    from energieplanner.kalibratie import _verlies

    pred = np.array([3.0, 4.0, 4.4])
    cam = np.array([3.0, 3.0, 3.0])  # camera ziet niets
    leeg = np.array([])
    assert _verlies(pred, cam, leeg, leeg, 0.0, 1.0) == 0.0  # model onder 4,5: geen straf
    assert _verlies(np.array([6.0]), np.array([3.0]), leeg, leeg, 0.0, 1.0) > 0


def test_kalibratie_te_weinig_gegevens():
    res = kalibreer(nachten(DAG, 20), [], TZ)
    assert res.kalibratie is None and "te weinig" in res.melding
