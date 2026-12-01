from vermoeidheidsmonitor.pvt import beoordeel, bewaar, lees_pvt


def test_beoordeling_pvt():
    u = beoordeel([250, 260, 400, 500, 80], valse_starts=1)
    assert u["missers"] == 2  # 400 en 500 ms
    assert u["valse_starts"] == 2  # 1 te vroeg + 80 ms
    assert u["aantal"] == 4
    assert u["mediaan_ms"] == 330


def test_opslaan_en_lezen(tmp_path):
    bewaar(beoordeel([250] * 30, 0), tmp_path)
    rijen = lees_pvt(tmp_path)
    assert len(rijen) == 1 and rijen[0][1]["missers"] == 0
