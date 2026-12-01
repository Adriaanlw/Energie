"""Test met het echte MediaPipe-model op een echte gezichtsfoto.

De foto (MediaPipe's eigen testafbeelding) wordt bij de eerste run gedownload
en niet in de repository opgeslagen. Zonder internet wordt de test overgeslagen.
"""

import urllib.request

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
pytest.importorskip("mediapipe")

from vermoeidheidsmonitor.gezicht import GezichtsDetector  # noqa: E402
from vermoeidheidsmonitor.paden import model_pad  # noqa: E402

FOTO_URL = "https://storage.googleapis.com/mediapipe-assets/portrait.jpg"


@pytest.fixture(scope="module")
def foto(tmp_path_factory):
    pad = tmp_path_factory.mktemp("foto") / "gezicht.jpg"
    try:
        urllib.request.urlretrieve(FOTO_URL, pad)
    except Exception as e:  # pragma: no cover - alleen zonder internet
        pytest.skip(f"testfoto niet beschikbaar: {e}")
    beeld = cv2.imread(str(pad))
    assert beeld is not None
    return beeld


def test_model_is_meegeleverd():
    assert model_pad().exists()
    assert model_pad().stat().st_size > 1_000_000


def test_echt_gezicht_wordt_gemeten(foto):
    with GezichtsDetector(model_pad()) as d:
        meting, punten = d.verwerk(foto, 0)
    assert meting is not None and punten is not None
    assert punten.shape[0] >= 468
    assert 0.15 < meting.ear < 0.45  # open ogen
    assert meting.knippermaat is not None and meting.knippermaat < 0.5
    assert meting.mond_open < 0.4
    assert abs(meting.pitch) < 20 and abs(meting.yaw) < 20


def test_leeg_beeld_geeft_geen_gezicht():
    with GezichtsDetector(model_pad()) as d:
        assert d.verwerk(np.zeros((480, 640, 3), np.uint8), 0) == (None, None)


def test_tijdstempels_mogen_niet_teruglopen(foto):
    with GezichtsDetector(model_pad()) as d:
        d.verwerk(foto, 1000)
        meting, _ = d.verwerk(foto, 1000)  # zelfde tijd: wordt intern opgehoogd
    assert meting is not None


def test_weergave_tekent_zonder_fouten(foto):
    from vermoeidheidsmonitor.monitor import METEN, Toestand
    from vermoeidheidsmonitor.score import ZEER_SLAPERIG, Signalen
    from vermoeidheidsmonitor.weergave import HOOGTE, teken

    with GezichtsDetector(model_pad()) as d:
        _, punten = d.verwerk(foto, 0)
    t = Toestand(
        t=1, status=METEN, sluiting=0.3, score=72, niveau=ZEER_SLAPERIG,
        signalen=Signalen(0.2, 0.3, 1.2, 2, 1, 0), bijdragen={"perclos": 0.3}, knipper_per_min=22,
    )
    for video in (True, False):
        img = teken(foto, punten, t, video, False, "Je lijkt erg slaperig")
        assert img.shape[0] == HOOGTE and img.dtype == np.uint8
    assert teken(None, None, None, True, True).shape[0] == HOOGTE


def test_donker_beeld_nog_goed_gemeten(foto):
    """Ook bij weinig licht (beeld 6x donkerder, met ruis) blijft de ooglidmeting vrijwel gelijk."""
    with GezichtsDetector(model_pad()) as d:
        ref, _ = d.verwerk(foto, 0)
        rng = np.random.default_rng(1)
        donker = np.clip(foto * 0.15 + rng.normal(0, 4, foto.shape), 0, 255).astype(np.uint8)
        m, _ = d.verwerk(donker, 1)
        zwart, _ = d.verwerk(np.zeros_like(foto), 2)
    assert m is not None and abs(m.ear - ref.ear) < 0.02
    assert zwart is None and d.helderheid < 6
