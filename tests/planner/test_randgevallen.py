"""Regressietests voor randgevallen uit de kritische review (zomertijd, dutjes, laat slapen, middernacht)."""

from datetime import date, datetime, timedelta, timezone

import pytest
from hulp_planner import TZ, nachten

from energieplanner.cli import main
from energieplanner.config import uur_uit_tekst
from energieplanner.dag import voorspel_dag
from energieplanner.dienst import Planner
from energieplanner.slaap import Episode, gewoonte, hoofdslaap_per_dag, wekdag


def _t(d, u, m=0):
    return datetime(d.year, d.month, d.day, u, m, tzinfo=TZ)


def test_slaapduur_in_de_nacht_van_de_wintertijd():
    # 25 okt 2026: klok gaat om 03:00 terug naar 02:00 -> 23:00-07:00 is 9 echte uren.
    e = Episode(_t(date(2026, 10, 24), 23), _t(date(2026, 10, 25), 7))
    assert e.duur_u == pytest.approx(9.0)
    zomer = Episode(_t(date(2027, 3, 27), 23), _t(date(2027, 3, 28), 7))
    assert zomer.duur_u == pytest.approx(7.0)


def test_curve_klopt_na_wintertijd_ook_met_vaste_afwijking():
    """De dienst geeft tijden met een vaste UTC-afwijking; dat mag niet een uur schelen."""
    d = date(2026, 10, 26)
    v = voorspel_dag(nachten(d, 20), d, TZ)
    lokaal = _t(d, 10, 30)
    vast = lokaal.astimezone(timezone(timedelta(hours=1)))
    assert v.curve.kss_op(lokaal) == v.curve.kss_op(vast)
    assert v.curve.tijden[v.curve.index(lokaal)].hour == 10


def test_dutje_is_geen_nachtslaap():
    d = date(2026, 11, 30)
    eps = nachten(d - timedelta(days=1), 10)  # vannacht geen gegevens
    eps.append(Episode(_t(d, 13, 30), _t(d, 14, 10)))  # dutje
    eps.append(Episode(_t(d, 16), _t(d, 18, 30)))  # bankdutje over de 18:00-grens
    assert d not in hoofdslaap_per_dag(eps)
    v = voorspel_dag(eps, d, TZ)
    assert v.wektijd_geschat  # wektijd niet het einde van het dutje
    assert v.wakker.hour == 7


def test_laat_slapen_wektijd_na_12_uur():
    d = date(2026, 11, 30)
    eps = nachten(d, 14, inslapen=4.0, wakker=12.5)
    assert wekdag(eps[-1]) == d
    inslapen, wakker = gewoonte(eps)
    assert inslapen == pytest.approx(4.0) and wakker == pytest.approx(12.5)
    v = voorspel_dag([e for e in eps if e.eind.date() < d], d, TZ)  # vannacht ontbreekt: aangevuld
    assert v.wakker.hour == 12


def test_wektijd_instelling_na_12_uur():
    assert uur_uit_tekst("12:30") == 12.5
    assert uur_uit_tekst("23:15") == -0.75
    with pytest.raises(ValueError):
        uur_uit_tekst("7")


def test_na_middernacht_hoort_bij_gisteren(tmp_path):
    from energieplanner import config as cfg

    slaap = tmp_path / "slaap"
    slaap.mkdir()
    regels = ["start,eind"] + [
        f"{e.start:%Y-%m-%d %H:%M},{e.eind:%Y-%m-%d %H:%M}" for e in nachten(date(2026, 11, 30), 14)
    ]
    (slaap / "s.csv").write_text("\n".join(regels) + "\n", encoding="utf-8")
    inst = cfg.Instellingen(slaapbron=str(slaap))
    cfg.opslaan(inst, tmp_path)
    p = Planner(tmp_path)
    nu = _t(date(2026, 12, 1), 1, 30)
    p.ververs(nu, wacht=True)
    s = p.status(nu, [], None)
    assert s["slaapt_volgens_planning"] is True  # na de bedtijd van 30-11, niet 'ochtend van 1-12'


def test_cli_foute_invoer_geeft_nette_melding(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main(["--data-map", str(tmp_path), "nu", "--tijd", "25:00"])
    assert "ongeldige tijd" in capsys.readouterr().err
    assert main(["--data-map", str(tmp_path), "instellen", "--vrije-dagen", "xx"]) == 2
    assert main(["--data-map", str(tmp_path), "instellen", "--slaapbehoefte", "0"]) == 2
    assert main(["--data-map", str(tmp_path), "instellen", "--vrije-dagen", "sat,sun"]) == 0


def test_cli_alle_opdrachten_lopen(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("VERMOEIDHEID_DATA", str(tmp_path / "monitor"))  # nooit je echte gegevens lezen
    for opdracht in (
        ["vandaag"],
        ["nu", "--tijd", "01:30"],
        ["planning"],
        ["advies"],
        ["dagen"],
        ["chronotype"],
        ["scenario", "later", "2"],
        ["scenario", "eerder", "3", "--dagen", "1"],
        ["reis", "--naar", "Tokyo", "--vertrek", "2027-03-01", "--terug", "2027-03-15"],
        ["kalibreer"],
        ["voel", "4"],
    ):
        assert main(["--data-map", str(tmp_path), *opdracht]) == 0, opdracht
    assert "KSS 4" in capsys.readouterr().out
