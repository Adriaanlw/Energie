from datetime import datetime

import pytest

from vermoeidheidsmonitor import profiel as pm
from vermoeidheidsmonitor.app import main
from vermoeidheidsmonitor.logboek import Logboek
from vermoeidheidsmonitor.meldingen import Melder
from vermoeidheidsmonitor.monitor import METEN, Toestand
from vermoeidheidsmonitor.rapport import maak_rapport
from vermoeidheidsmonitor.referentie import OogReferentie
from vermoeidheidsmonitor.score import ALERT, SLAPERIG, ZEER_SLAPERIG, ScoreVolger, Signalen, ruwe_score


# --- Score -----------------------------------------------------------------
def _sig(**kw):
    basis = dict(
        perclos=0.02, gem_knipperduur=0.15, knipper_verhouding=1.0, geeuwen_5min=0, knikken_5min=0, lang_dicht_5min=0
    )
    basis.update(kw)
    return Signalen(**basis)


def test_score_fris_en_moe():
    assert ruwe_score(_sig()) == 0
    assert ruwe_score(_sig(perclos=0.25, gem_knipperduur=0.5, geeuwen_5min=3)) >= 75
    assert ruwe_score(_sig(perclos=0.25, gem_knipperduur=0.5, geeuwen_5min=5, knikken_5min=5, lang_dicht_5min=5)) == 100


def test_gevoeligheid():
    s = _sig(perclos=0.12)
    assert ruwe_score(s, 1.25) > ruwe_score(s, 1.0) > ruwe_score(s, 0.8)


def test_niveau_hysterese():
    v = ScoreVolger(0.001, 35, 60, 5)
    assert v._bepaal_niveau(30) == ALERT
    v.niveau = ALERT
    assert v._bepaal_niveau(62) == ZEER_SLAPERIG
    v.niveau = ZEER_SLAPERIG
    assert v._bepaal_niveau(57) == ZEER_SLAPERIG  # binnen de hysterese
    assert v._bepaal_niveau(50) == SLAPERIG
    v.niveau = SLAPERIG
    assert v._bepaal_niveau(32) == SLAPERIG
    assert v._bepaal_niveau(29) == ALERT


def test_score_is_vloeiend():
    v = ScoreVolger(20, 35, 60, 5)
    v.update(0, 0)
    v.update(1, 100)
    assert 0 < v.score < 10


# --- Referentie --------------------------------------------------------------
def test_vermoeide_sessie_trekt_referentie_eerst_maar_half_omlaag():
    r = OogReferentie(opwarm_s=1, profiel_ear=0.30, profiel_uitdoof_s=180)
    for i in range(100):
        r.voeg_toe(i * 0.1, 0.20, None)
    ear, _ = r.waarden(0.0 + 9.9)
    assert ear == pytest.approx(0.25, abs=0.005)


def test_profiel_dooft_uit_bril_of_lenzen_maakt_niet_uit():
    """Na een paar minuten telt alleen wat de camera nu ziet (andere bril, lenzen, vieze glazen)."""
    r = OogReferentie(opwarm_s=1, profiel_ear=0.30, profiel_uitdoof_s=180)
    for i in range(2000):
        r.voeg_toe(i * 0.1, 0.20, None)
    ear, _ = r.waarden(199.9)
    assert ear == pytest.approx(0.20)


def test_frissere_sessie_wordt_direct_gebruikt():
    r = OogReferentie(opwarm_s=1, profiel_ear=0.25)
    for i in range(100):
        r.voeg_toe(i * 0.1, 0.32, None)
    ear, _ = r.waarden(10)
    assert ear == pytest.approx(0.32)


# --- Profiel -----------------------------------------------------------------
def test_profiel_opslaan_en_laden(tmp_path):
    pad = tmp_path / "p" / "profiel.json"
    p = pm.Profiel(ear_open=0.28, knipper_open=0.1, knipper_per_min=14.0, sessies=3)
    pm.opslaan(pad, p)
    assert pm.laad(pad) == p


def test_kapot_profiel_wordt_genegeerd(tmp_path):
    pad = tmp_path / "profiel.json"
    pad.write_text("{kapot", encoding="utf-8")
    assert pm.laad(pad) == pm.Profiel()
    assert (tmp_path / "profiel.kapot").exists()


def test_onzinwaarden_in_profiel_worden_genegeerd(tmp_path):
    pad = tmp_path / "profiel.json"
    pad.write_text('{"ear_open": 5, "knipper_open": "x", "knipper_per_min": 15, "sessies": 2}', encoding="utf-8")
    p = pm.laad(pad)
    assert p.ear_open is None and p.knipper_open is None and p.knipper_per_min == 15 and p.sessies == 2


def test_profiel_bijwerken():
    oud = pm.Profiel(ear_open=0.30, knipper_open=0.10, knipper_per_min=15, sessies=1)
    lager = pm.bijgewerkt(oud, 0.20, 0.2, None, na_herkalibratie=False)
    hoger = pm.bijgewerkt(oud, 0.40, 0.0, None, na_herkalibratie=False)
    assert 0.30 - lager.ear_open == pytest.approx(0.015)
    assert hoger.ear_open - 0.30 == pytest.approx(0.03)
    herk = pm.bijgewerkt(oud, 0.20, 0.2, None, na_herkalibratie=True)
    assert herk.ear_open == 0.20


# --- Meldingen ---------------------------------------------------------------
def test_meldingen_met_pauze():
    verstuurd = []
    m = Melder(1200, 180, geluid=False, verstuur=lambda *a: verstuurd.append(a) or True)
    m.verwerk(0, ZEER_SLAPERIG, [])
    m.verwerk(10, ZEER_SLAPERIG, [])
    m.verwerk(1300, ZEER_SLAPERIG, ["lang_dicht"])
    m.verwerk(1310, ALERT, ["lang_dicht"])
    titels = [v[1] for v in m.verstuurd]
    assert titels == ["Je lijkt erg slaperig", "Je ogen vielen dicht", "Je lijkt erg slaperig"]


# --- Logboek en rapport -----------------------------------------------------
def test_logboek_en_rapport(tmp_path):
    log = Logboek(tmp_path)
    s = Signalen(0.1, 0.2, 1.1, 1, 0, 0)
    for minuut, score in [(0, 20.0), (10, 30.0), (40, 70.0)]:
        t = Toestand(t=0, status=METEN, score=score, niveau=ALERT, signalen=s, knipper_per_min=16)
        log.schrijf(t, datetime(2026, 12, 1, 9, minuut, 0))
    log.sluit()
    tekst = maak_rapport(tmp_path, "2026-12-01")
    assert "09:00    25.0" in tekst
    assert "09:30    70.0" in tekst
    assert "Slaperigste half uur: 09:30" in tekst


def test_rapport_zonder_logboek(tmp_path):
    assert "Geen logboek" in maak_rapport(tmp_path, "2020-01-01")


def test_cli_rapport(tmp_path, capsys):
    assert main(["--rapport", "2020-01-01", "--data-map", str(tmp_path)]) == 0
    assert "Geen logboek" in capsys.readouterr().out


def test_kss_uit_score():
    from vermoeidheidsmonitor.score import kss_uit_score

    assert kss_uit_score(0) == 3.0
    assert kss_uit_score(35) == 5.5
    assert kss_uit_score(60) == 7.0
    assert kss_uit_score(100) == 9.0
    assert kss_uit_score(150) == 9.0
