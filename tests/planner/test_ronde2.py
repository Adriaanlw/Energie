"""Regressietests voor de bevindingen uit kritiekronde 2."""

import json
import random
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from hulp_planner import TZ, nachten

from energieplanner import config as cfg
from energieplanner.chronotype import schat_klokstand
from energieplanner.dag import voorspel_dag
from energieplanner.dienst import Planner, kies_actieve, schat_slaapbehoefte
from energieplanner.model import Parameters, simuleer
from energieplanner.reis import maak_reisplan
from energieplanner.slaap import Episode, laad_dagtotalen

DAG = date(2026, 11, 30)


def _t(d, u, m=0):
    return datetime(d.year, d.month, d.day, u, m, tzinfo=TZ)


def test_korte_nacht_geeft_merkbaar_slaperiger_ochtend():
    goed = nachten(DAG, 14)
    kort = nachten(DAG - timedelta(days=1), 13) + [Episode(_t(DAG, 3), _t(DAG, 7))]
    p = Parameters()
    a = simuleer(goed, _t(DAG - timedelta(days=14), 12), _t(DAG, 20), TZ, p)
    b = simuleer(kort, _t(DAG - timedelta(days=14), 12), _t(DAG, 20), TZ, p)
    assert b.kss_op(_t(DAG, 10)) - a.kss_op(_t(DAG, 10)) >= 0.7


def test_fasen_nooit_na_bedtijd_fuzz():
    rnd = random.Random(7)
    for _ in range(150):
        inslapen = rnd.uniform(-2.5, 5.0)
        duur = rnd.uniform(6.0, 9.5)
        eps = nachten(DAG, 21, inslapen % 24 if inslapen >= 0 else 24 + inslapen, (inslapen + duur) % 24)
        bed = rnd.uniform(-3.0, 4.0)
        v = voorspel_dag(eps, DAG, TZ, bedtijd_uren=bed, met_banden=False)
        for f in v.fasen:
            assert f.van < f.tot
            if f.naam != "slaaptijd":
                assert f.tot <= v.bedtijd, (f, v.bedtijd)
        assert v.fasen[-1].naam == "slaaptijd" and v.fasen[-1].van == v.bedtijd
        for a, b in zip(v.fasen, v.fasen[1:]):
            assert a.tot == b.van


def test_middagslaper_krijgt_de_juiste_dag():
    """Slaap 11:00-19:00: om 22:00 ben je net op, dus het is al 'de dag van morgen'."""
    eps = []
    for i in range(14):
        d = DAG - timedelta(days=13 - i)
        eps.append(Episode(_t(d, 11), _t(d, 19)))
    v = kies_actieve(lambda d: voorspel_dag(eps, d, TZ, met_banden=False), _t(DAG, 22))
    assert v.wakker <= _t(DAG, 22) < v.bedtijd


def test_instellingen_wijziging_wordt_direct_opgepakt(tmp_path):
    cfg.opslaan(cfg.Instellingen(), tmp_path)
    p = Planner(tmp_path)
    nu = _t(DAG, 12)
    p.ververs(nu, wacht=True)
    assert p.ctx.inst.middagdip is True
    import os
    import time

    cfg.wijzig(lambda i: setattr(i, "middagdip", False), tmp_path)
    pad = cfg.pad(tmp_path)
    os.utime(pad, (time.time() + 5, time.time() + 5))  # zeker een nieuwere wijzigingstijd
    p._laatste_poging = datetime.min
    p.ververs(nu, wacht=True)
    assert p.ctx.inst.middagdip is False


def test_slaapbehoefte_niet_gelijk_aan_gewoonte():
    # Altijd 7 uur slapen: behoefte blijft 8 (anders zie je je tekort nooit).
    eps = nachten(DAG, 28, 0.0, 7.0)
    behoefte, _ = schat_slaapbehoefte(eps, None, (5, 6))
    assert behoefte == 8.0
    # Vakantie van 7 vrije dagen met 8,5 uur slaap: vanaf de derde nacht telt het.
    vakantie = {DAG - timedelta(days=i) for i in range(7)}
    eps = nachten(DAG - timedelta(days=7), 21, 0.0, 7.0) + [
        Episode(_t(d - timedelta(days=1), 23, 30), _t(d, 8)) for d in sorted(vakantie)
    ]
    behoefte, bron = schat_slaapbehoefte(eps, vakantie, (5, 6))
    assert behoefte == pytest.approx(8.5) and "vrije periodes" in bron


def test_dubbele_exports_hoogste_waarde(tmp_path):
    def export(naam, stappen):
        data = {"data": {"metrics": [{"name": "step_count", "data": [{"date": "2026-11-30 00:00:00 +0100", "qty": stappen}]}]}}
        (tmp_path / naam).write_text(json.dumps(data), encoding="utf-8")

    export("a_halve_dag.json", 3000)
    export("b_hele_dag.json", 11000)
    assert laad_dagtotalen(tmp_path, TZ)["stappen"][DAG] == 11000


def test_reisplan_heen_en_terug_overlappen_niet():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("Asia/Tokyo"), date(2027, 3, 1), date(2027, 3, 6))
    assert plan.terugreis is not None
    laatste_heen = max(d.datum for d in plan.dagen)
    eerste_terug = min(d.datum for d in plan.terugreis.dagen)
    assert laatste_heen < eerste_terug
    # Kort verblijf: de klok is nog niet helemaal om, dus terug hoeft minder dan 8 uur.
    assert "verschoven" in plan.uitleg
    assert plan.terugreis.uitleg.split("je klok ")[1].startswith("5.0 uur")


def test_negatieve_voorbereiding_wordt_nul():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("Asia/Tokyo"), date(2027, 3, 1), date(2027, 3, 20), voorbereiden_dagen=-3)
    assert plan.dagen[0].datum == date(2027, 3, 1)


def test_op_bestemming_slapen_in_de_lokale_nacht():
    klok = schat_klokstand(nachten(DAG, 28))
    plan = maak_reisplan(klok, TZ, ZoneInfo("America/Los_Angeles"), date(2027, 3, 1), date(2027, 3, 20))
    for d in plan.dagen:
        if d.plaats != "thuis":
            assert d.bedtijd.hour >= 21 or d.bedtijd.hour <= 2, d.bedtijd
