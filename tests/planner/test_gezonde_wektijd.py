from datetime import date

from energieplanner.config import Instellingen
from energieplanner.dienst import gezonde_laatste_wektijd
from energieplanner.schema import maak_wekplan


def test_winter_groningen_niet_na_tienen():
    d = date(2026, 12, 5)
    cap = gezonde_laatste_wektijd(d, 3, Instellingen(), None)
    assert 10.0 <= cap[d][0] < 10.6  # zon ~08:35 + 1,5 uur
    plan = maak_wekplan(d, 3, 12.4, {}, uiterlijk=cap)
    assert plan[0].wektijd == cap[d][0] and "zon" in plan[0].reden


def test_werkdagen_begrenzen_vrije_dag():
    d = date(2026, 6, 20)  # zomer: zon vroeg op, maar werkdag-regel 07:00 + 2
    cap = gezonde_laatste_wektijd(d, 1, Instellingen(), 7.0)
    assert cap[d][0] == 9.0 and 'werkdagen' in cap[d][1]
    assert gezonde_laatste_wektijd(d, 1, Instellingen(), None)[d][0] == 10.0
