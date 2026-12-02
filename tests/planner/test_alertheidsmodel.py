from datetime import date, datetime, timedelta

import numpy as np
import pytest
from hulp_planner import TZ, nachten

from energieplanner.chronotype import schat_klokstand
from energieplanner.dag import analyse_nu, voorspel_dag
from energieplanner.model import Kalibratie, Parameters, kss_niveau, simuleer
from energieplanner.slaap import Episode

DAG = date(2026, 11, 30)  # maandag


def _t(d, u, m=0):
    return datetime(d.year, d.month, d.day, u, m, tzinfo=TZ)


def test_driefasenmodel_bekende_uitkomsten():
    """Origineel model (zonder dip): KSS ~3 in de ochtend, ~7+ om 4 uur 's nachts bij doorhalen."""
    eps = nachten(DAG, 14)
    p = Parameters(dip_amplitude=0.0)
    c = simuleer(eps, _t(DAG - timedelta(days=14), 12), _t(DAG + timedelta(days=1), 8), TZ, p)
    assert c.kss_op(_t(DAG, 11)) == pytest.approx(3.0, abs=0.6)
    assert c.kss_op(_t(DAG + timedelta(days=1), 4)) >= 7.0  # niet geslapen: doorgehaald
    # direct na het wakker worden: slaapinertie
    assert c.kss_op(_t(DAG, 7, 5)) > c.kss_op(_t(DAG, 9))


def test_slaapschuld_maakt_slaperiger_maar_bescheiden():
    """Twee weken 5 uur slaap: ervaren slaperigheid stijgt, maar beperkt.

    Dat klopt met Van Dongen e.a. (2003): bij chronisch slaaptekort merken mensen
    zelf weinig, terwijl prestaties flink achteruitgaan. Daarom toont de planner
    slaapschuld apart, naast de KSS-curve.
    """
    goed = nachten(DAG, 14, 23.0, 7.0)
    kort = nachten(DAG, 14, 1.0, 6.0)  # 5 uur per nacht
    p = Parameters()
    a = simuleer(goed, _t(DAG - timedelta(days=14), 12), _t(DAG, 20), TZ, p)
    b = simuleer(kort, _t(DAG - timedelta(days=14), 12), _t(DAG, 20), TZ, p)
    for uur in (10, 15, 19):
        assert b.kss_op(_t(DAG, uur)) > a.kss_op(_t(DAG, uur)) + 0.3


def test_dagvorm_piek_dip_tweede_piek():
    v = voorspel_dag(nachten(DAG, 28), DAG, TZ)
    assert v.piek and v.dip and v.tweede_piek
    assert v.piek < v.dip < v.tweede_piek
    assert 10 <= v.piek.hour <= 12
    assert 13 <= v.dip.hour <= 15
    assert 16 <= v.tweede_piek.hour <= 20


def test_avondmens_schuift_alles_later():
    vroeg = voorspel_dag(nachten(DAG, 28, 22.5, 6.5), DAG, TZ)
    laat = voorspel_dag(nachten(DAG, 28, 1.0, 9.0), DAG, TZ)
    verschil = (laat.dip - vroeg.dip).total_seconds() / 3600
    assert 2.0 <= verschil <= 3.0  # klok 2,5 uur later


def test_fasen_sluiten_aan_en_dekken_de_dag():
    v = voorspel_dag(nachten(DAG, 28), DAG, TZ)
    assert v.fasen[0].van == v.wakker
    for a, b in zip(v.fasen, v.fasen[1:]):
        assert a.tot == b.van
        assert a.van < a.tot
    namen = [f.naam for f in v.fasen]
    assert namen[0] == "slaapinertie"
    assert "ochtendpiek" in namen and "middagdip" in namen and "tweede adem" in namen


def test_hoe_lang_nog_met_bandbreedte():
    v = voorspel_dag(nachten(DAG, 28), DAG, TZ)
    n = analyse_nu(v, _t(DAG, 10))
    assert n.alert_tot is not None
    verwacht, vroegst, laatst = n.alert_tot
    assert vroegst <= verwacht <= laatst
    assert verwacht > _t(DAG, 10)
    assert n.fase is not None and n.fase_resterend.total_seconds() > 0


def test_live_correctie_vervroegt_slaperigheid():
    v = voorspel_dag(nachten(DAG, 28), DAG, TZ)
    zonder = analyse_nu(v, _t(DAG, 15))
    met = analyse_nu(v, _t(DAG, 15), live_correctie=3.0)
    assert met.kss == pytest.approx(zonder.kss + 3.0, abs=0.01)
    # Zonder correctie blijf je tot de avond alert; met +3 KSS ben je nu al niet meer alert.
    assert zonder.alert_tot is None or zonder.alert_tot[0] > _t(DAG, 18)
    assert met.alert_tot is not None
    assert met.alert_tot[0] <= _t(DAG, 16)


def test_onregelmatig_ritme_klok_volgt_maar_gedeeltelijk():
    eps = nachten(DAG - timedelta(days=1), 20)
    # Eén hele late nacht (3:00-11:00): de klok schuift maar beperkt mee.
    gisteren = DAG - timedelta(days=1)
    eps.append(Episode(_t(DAG, 3), _t(DAG, 11)))
    klok_voor = schat_klokstand(eps[:-1])
    klok_na = schat_klokstand(eps)
    verschuiving = klok_na.midslaap - klok_voor.midslaap
    assert 0.5 <= verschuiving <= 1.5  # niet de volle 4 uur
    assert gisteren  # (gebruikt)


def test_ontbrekende_nachten_worden_aangevuld():
    eps = [e for i, e in enumerate(nachten(DAG, 28)) if i % 3 != 0]  # elke derde nacht horloge af
    v = voorspel_dag(eps, DAG, TZ)
    assert v.piek is not None
    assert np.all(np.isfinite(v.curve.kss))


def test_zonder_gegevens_toch_een_voorspelling():
    v = voorspel_dag([], DAG, TZ)
    assert v.wektijd_geschat
    assert v.piek is not None


def test_kalibratie_wordt_toegepast():
    eps = nachten(DAG, 28)
    a = voorspel_dag(eps, DAG, TZ)
    b = voorspel_dag(eps, DAG, TZ, kalibratie=Kalibratie(fase_correctie_u=1.0))
    assert (b.dip - a.dip).total_seconds() / 3600 == pytest.approx(1.0, abs=0.2)


def test_kss_niveaus():
    assert kss_niveau(3) == "alert"
    assert kss_niveau(4) == "alert"
    assert kss_niveau(5) == "neutraal"
    assert kss_niveau(6) == "slaperig"
    assert kss_niveau(7) == "zeer slaperig"
