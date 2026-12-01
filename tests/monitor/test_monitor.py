"""Gedrag van het hele systeem met nepgezichten."""

from hulp import OPEN_EAR, meting, stroom

from vermoeidheidsmonitor.instellingen import Instellingen
from vermoeidheidsmonitor.monitor import GEEN_GEZICHT, HOOFD_GEDRAAID, KALIBREREN, Monitor
from vermoeidheidsmonitor.profiel import Profiel
from vermoeidheidsmonitor.score import ALERT, SLAPERIG, ZEER_SLAPERIG


def _draai(monitor, gen):
    toestand = None
    for t, m in gen:
        toestand = monitor.update(t, m)
    return toestand


def test_kalibreert_eerst_zonder_profiel():
    mon = Monitor(Instellingen())
    toestand = _draai(mon, stroom(5))
    assert toestand.status == KALIBREREN
    assert toestand.score is None


def test_uitgerust_is_fris():
    mon = Monitor(Instellingen())
    toestand = _draai(mon, stroom(300))
    assert toestand.niveau == ALERT
    assert toestand.score < 20


def test_slaperig_wordt_moe():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(120))
    toestand = _draai(mon, stroom(240, start_t=120, half_dicht_fractie=0.25, knipperduur_s=0.35, seed=2))
    assert toestand.niveau == ZEER_SLAPERIG, toestand
    assert toestand.signalen.perclos > 0.15


def test_al_moe_bij_de_start_wordt_toch_herkend():
    """De vraag van de gebruiker: wat als je in de eerste minuut niet uitgerust bent?"""
    mon = Monitor(Instellingen())
    toestand = _draai(mon, stroom(300, half_dicht_fractie=0.25, knipperduur_s=0.35, seed=3))
    assert toestand.niveau in (SLAPERIG, ZEER_SLAPERIG)
    assert toestand.niveau == ZEER_SLAPERIG
    # De referentie is nog steeds je "open" oog, niet je vermoeide oog.
    ear_ref, _ = mon.referentie.waarden(toestand.t + 1)
    assert ear_ref > 0.95 * OPEN_EAR * (1 - 0.65 * 0.08)


def test_opgeslagen_profiel_slaat_kalibratie_over():
    mon = Monitor(Instellingen(), Profiel(ear_open=0.30, knipper_open=0.12, knipper_per_min=15, sessies=4))
    toestand = _draai(mon, stroom(2))
    assert toestand.status != KALIBREREN


def test_geen_gezicht_en_hoofd_gedraaid():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(40))
    t = 40.0
    for i in range(30 * 7):
        toestand = mon.update(t + i / 30, None)
    assert toestand.status == GEEN_GEZICHT
    toestand = mon.update(t + 8, meting(0.0, yaw=60))
    assert toestand.status == HOOFD_GEDRAAID


def test_herkalibreren():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(60))
    mon.herkalibreer()
    toestand = mon.update(61.0, meting(0.0))
    assert toestand.status == KALIBREREN
    assert mon.referentie.na_herkalibratie


def test_profiel_na_sessie():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(400))
    nieuw = mon.nieuw_profiel()
    assert nieuw is not None
    assert abs(nieuw.ear_open - OPEN_EAR) < 0.02
    assert nieuw.sessies == 1
    assert nieuw.knipper_per_min is not None and 8 < nieuw.knipper_per_min < 25


def test_korte_sessie_slaat_geen_profiel_op():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(60))
    assert mon.nieuw_profiel() is None


def test_profiel_herhaald_opslaan_is_stabiel():
    """Tussentijds opslaan mag het profiel niet steeds verder verschuiven."""
    mon = Monitor(Instellingen(), Profiel(ear_open=0.32, knipper_open=0.1, knipper_per_min=15, sessies=2))
    _draai(mon, stroom(400))
    a = mon.nieuw_profiel()
    b = mon.nieuw_profiel()
    assert a == b
    assert a.sessies == 3


def test_score_snel_beschikbaar_na_kalibratie():
    """Gegevens verzamelen begint al tijdens het kalibreren."""
    mon = Monitor(Instellingen())
    toestand = _draai(mon, stroom(37))
    assert toestand.score is not None
