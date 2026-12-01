from energieplanner.chronotype import MEQ_IN_RMEQ, MEQ_VRAGEN, RMEQ_VRAGEN, meq_uitslag


def test_meq_bereik_en_categorieen():
    laagst = [min(range(len(o)), key=lambda j: o[j][1]) for _, o in MEQ_VRAGEN]
    hoogst = [max(range(len(o)), key=lambda j: o[j][1]) for _, o in MEQ_VRAGEN]
    assert meq_uitslag(laagst) == (16, "uitgesproken avondmens")
    assert meq_uitslag(hoogst) == (86, "uitgesproken ochtendmens")


def test_rmeq_zit_in_meq():
    for i, r in zip(MEQ_IN_RMEQ, RMEQ_VRAGEN):
        assert [s for _, s in MEQ_VRAGEN[i][1]] == [s for _, s in r[1]]
