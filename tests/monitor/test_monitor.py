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


def test_geen_melding_als_je_weg_bent():
    """Na een slaperige periode en daarna 3 uur niemand in beeld: geen herhaalde meldingen."""
    from vermoeidheidsmonitor.meldingen import Melder
    from vermoeidheidsmonitor.monitor import METEN

    mon = Monitor(Instellingen())
    melder = Melder(1200, 180, geluid=False, verstuur=lambda *a: True)
    for t, m in stroom(400, half_dicht_fractie=0.25, knipperduur_s=0.35, seed=2):
        toestand = mon.update(t, m)
        melder.verwerk(t, toestand.niveau if toestand.status == METEN else None, toestand.gebeurtenissen)
    voor = len(melder.verstuurd)
    t = 400.0
    while t < 400 + 3 * 3600:
        toestand = mon.update(t, None)
        melder.verwerk(t, toestand.niveau if toestand.status == METEN else None, toestand.gebeurtenissen)
        t += 1.0
    assert len(melder.verstuurd) == voor


def test_naar_beneden_kijken_telt_niet_als_ogen_dicht():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(60))
    toestand = mon.update(60.0, meting(0.9, pitch=35.0))  # kijkt naar toetsenbord: oogleden lager
    assert toestand.sluiting is None


def test_geheugen_blijft_begrensd():
    mon = Monitor(Instellingen())
    _draai(mon, stroom(60))
    r = mon.referentie
    for i in range(20000):
        r.voeg_toe(60 + i * 0.5, 0.3, 0.1)
        r.waarden(60 + i * 0.5)
    assert len(r.sessie_ear_waarden) <= 7200


class _NepCamera:
    def read(self):
        import numpy as np

        return True, np.zeros((48, 64, 3), np.uint8)

    def release(self):
        pass


class _NepDetector:
    helderheid = 100.0

    def verwerk(self, beeld, t):
        return meting(0.0), None

    def sluit(self):
        pass


def _nep_lus(tmp_path):
    from vermoeidheidsmonitor.kern import Meetlus

    lus = Meetlus(tmp_path, Instellingen(), max_fps=1000, rusten_als_weg=True)
    lus._detector = _NepDetector()
    lus.camera_geopend = 0

    def open_camera():
        if lus._cap is None:
            lus._cap = _NepCamera()
            lus.camera_geopend += 1
        return True

    lus._open_camera = open_camera
    return lus


def test_na_pauze_direct_weer_meten(tmp_path):
    import time

    lus = _nep_lus(tmp_path)
    lus._laatst_gezicht = time.monotonic() - 3600  # lang geleden
    lus.pauzeer(0.0001)
    time.sleep(0.02)
    lus.stap()  # pauze verlopen
    frame = lus.stap()
    assert frame.beeld is not None and not lus.rust


def test_vergrendeld_scherm_los_van_eigen_pauze(tmp_path):
    lus = _nep_lus(tmp_path)
    lus.pauzeer(120)
    lus.scherm_vergrendeld = True
    lus.scherm_vergrendeld = False  # ontgrendelen hervat je eigen pauze niet
    assert lus.camera_uit
    lus.hervat()
    assert not lus.camera_uit


def test_venster_pauze_kort_eigen_pauze_niet_in(tmp_path):
    lus = _nep_lus(tmp_path)
    lus.pauzeer(120)
    lus.pauzeer(2, "venster")
    lus.hervat(alleen_reden="venster")
    assert lus.gepauzeerd  # je eigen pauze van 2 uur loopt door


def test_rust_als_niemand_in_beeld_en_wakker_bij_invoer(tmp_path):
    import time

    lus = _nep_lus(tmp_path)
    lus._detector.verwerk = lambda b, t: (None, None)
    lus._laatst_gezicht = time.monotonic() - 11 * 60
    invoer = {"s": 600.0}
    lus.seconden_sinds_invoer = lambda: invoer["s"]
    lus.stap()
    assert lus.rust
    lus.stap()
    assert lus.rust  # nog steeds niemand aan de computer
    invoer["s"] = 1.0  # muis bewogen
    lus._detector.verwerk = lambda b, t: (meting(0.0), None)
    frame = lus.stap()
    assert frame.beeld is not None and not lus.rust
