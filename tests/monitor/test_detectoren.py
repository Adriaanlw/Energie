import pytest

from vermoeidheidsmonitor.detectoren import GeeuwDetector, KnikDetector, KnipperDetector, Perclos

DT = 1 / 30


def _reeks(waarden_per_seconde, start=0.0):
    """[(duur_s, waarde), ...] -> [(t, waarde), ...] op 30 fps."""
    t = start
    for duur, w in waarden_per_seconde:
        for _ in range(int(round(duur * 30))):
            yield t, w
            t += DT


def test_knipper_wordt_geteld_met_duur():
    d = KnipperDetector(0.5, 0.35, 1.5)
    ev = []
    for t, s in _reeks([(1, 0.0), (0.2, 1.0), (1, 0.0)]):
        ev += d.update(t, s)
    assert ev == ["knipper"]
    assert d.knipperingen[0].duur == pytest.approx(0.2, abs=0.04)


def test_hysterese_voorkomt_dubbeltelling():
    d = KnipperDetector(0.5, 0.35, 1.5)
    ev = []
    # Schommelt rond 0.45: niet onder de opendrempel, dus geen extra knipperingen.
    for t, s in _reeks([(0.5, 0.0), (0.1, 0.9), (0.1, 0.45), (0.1, 0.6), (0.1, 0.45), (1, 0.0)]):
        ev += d.update(t, s)
    assert ev.count("knipper") == 1


def test_ogen_lang_dicht():
    d = KnipperDetector(0.5, 0.35, 1.5)
    ev = []
    for t, s in _reeks([(1, 0.0), (3, 1.0), (1, 0.0)]):
        ev += d.update(t, s)
    assert ev == ["lang_dicht"]
    assert len(d.knipperingen) == 0


def test_geen_gezicht_breekt_knipper_af():
    d = KnipperDetector(0.5, 0.35, 1.5)
    ev = []
    for t, s in _reeks([(1, 0.0), (0.2, 1.0), (2, None), (1, 0.0)]):
        ev += d.update(t, s)
    assert ev == []


def test_knipperfrequentie():
    d = KnipperDetector(0.5, 0.35, 1.5)
    reeks = []
    for _ in range(20):
        reeks += [(2.8, 0.0), (0.2, 1.0)]
    for t, s in _reeks(reeks):
        d.update(t, s)
    assert d.per_minuut(t, 60) == pytest.approx(20, abs=1)


def test_perclos():
    p = Perclos(60, 0.8)
    for t, s in _reeks([(48, 0.0), (12, 0.9)]):
        p.update(t, s)
    assert p.waarde() == pytest.approx(0.2, abs=0.01)
    assert p.gemeten_s() == pytest.approx(60, abs=0.1)


def test_perclos_telt_tijd_zonder_gezicht_niet_mee():
    p = Perclos(60, 0.8)
    for t, s in _reeks([(20, 0.0), (20, None), (20, 0.9)]):
        p.update(t, s)
    assert p.gemeten_s() == pytest.approx(40, abs=0.2)
    assert p.waarde() == pytest.approx(0.5, abs=0.02)


def test_geeuw_lang_open_telt_kort_praten_niet():
    g = GeeuwDetector(0.55, 0.35, 1.5)
    ev = []
    praten = [(0.3, 0.6), (0.2, 0.2)] * 10
    for t, m in _reeks(praten + [(3, 0.8), (1, 0.1)]):
        ev += g.update(t, m)
    assert ev == ["geeuw"]


def test_knik_en_houdingsverandering():
    k = KnikDetector(15, 7, 0.2, 3.0, 30)
    ev = []
    # 10 s stil, korte knik, 10 s stil, daarna blijvend andere houding.
    for t, p in _reeks([(10, 0.0), (0.8, 25.0), (10, 0.0), (40, 25.0)]):
        ev += k.update(t, p)
    assert ev == ["knik"]
