import numpy as np
import pytest

from vermoeidheidsmonitor.kenmerken import (
    LINKER_OOG,
    Gezichtsmeting,
    eye_aspect_ratio,
    hoofdhoeken,
    oogsluiting,
)


def _oog(hoogte: float) -> np.ndarray:
    punten = np.zeros((478, 2))
    p1, p2, p3, p4, p5, p6 = LINKER_OOG
    punten[p1] = (0, 0)
    punten[p4] = (30, 0)
    punten[p2] = (10, -hoogte / 2)
    punten[p3] = (20, -hoogte / 2)
    punten[p6] = (10, hoogte / 2)
    punten[p5] = (20, hoogte / 2)
    return punten


def test_ear_open_en_dicht():
    assert eye_aspect_ratio(_oog(9), LINKER_OOG) == pytest.approx(0.3)
    assert eye_aspect_ratio(_oog(0), LINKER_OOG) == pytest.approx(0.0)


def test_ear_ontaard_oog_geeft_geen_deling_door_nul():
    assert eye_aspect_ratio(np.zeros((478, 2)), LINKER_OOG) == 0.0


def test_hoofdhoeken_recht_vooruit():
    assert hoofdhoeken(np.eye(4)) == pytest.approx((0.0, 0.0))


def test_hoofdhoeken_kanteling():
    hoek = np.radians(20)
    rx = np.eye(4)
    rx[1:3, 1:3] = [[np.cos(hoek), -np.sin(hoek)], [np.sin(hoek), np.cos(hoek)]]
    pitch, yaw = hoofdhoeken(rx)
    assert abs(pitch) == pytest.approx(20.0)
    assert yaw == pytest.approx(0.0)


def _m(ear, kn):
    return Gezichtsmeting(ear=ear, knippermaat=kn, mond_open=0, pitch=0, yaw=0)


def test_oogsluiting_open_is_nul_dicht_is_een():
    assert oogsluiting(_m(0.30, 0.1), 0.30, 0.1, 0.35, 0.6) == pytest.approx(0.0)
    assert oogsluiting(_m(0.105, 1.0), 0.30, 0.1, 0.35, 0.6) == pytest.approx(1.0)


def test_oogsluiting_zonder_knippermaat_gebruikt_alleen_ear():
    m = Gezichtsmeting(ear=0.2025, knippermaat=None, mond_open=0, pitch=None, yaw=None)
    assert oogsluiting(m, 0.30, None, 0.35, 0.6) == pytest.approx(0.5)


def test_oogsluiting_is_persoonlijk_genormaliseerd():
    # Iemand met smalle ogen (open EAR 0.22) is met 0.22 gewoon "open".
    assert oogsluiting(_m(0.22, 0.3), 0.22, 0.3, 0.35, 0.6) == pytest.approx(0.0)


def test_helderheid_en_te_donker():
    from vermoeidheidsmonitor.gezicht import TE_DONKER, helderheid

    assert helderheid(np.full((10, 10, 3), 5, np.uint8)) < TE_DONKER
    assert helderheid(np.full((10, 10, 3), 120, np.uint8)) > TE_DONKER
