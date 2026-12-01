import json
from datetime import date, datetime

import pytest
from hulp_planner import TZ

from energieplanner.dagen import dagoverzicht
from energieplanner.slaap import (
    Episode,
    hoofdslaap_per_dag,
    laad_dagtotalen,
    laad_slaap,
    lees_tijd,
    voeg_samen,
    volledig_gedragen,
    wekdag,
)

APPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<HealthData locale="nl_NL">
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2026-11-29 23:05:00 +0100" endDate="2026-11-30 07:10:00 +0100" value="HKCategoryValueSleepAnalysisInBed"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2026-11-29 23:20:00 +0100" endDate="2026-11-30 01:00:00 +0100" value="HKCategoryValueSleepAnalysisAsleepCore"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2026-11-30 01:00:00 +0100" endDate="2026-11-30 01:10:00 +0100" value="HKCategoryValueSleepAnalysisAwake"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2026-11-30 01:10:00 +0100" endDate="2026-11-30 03:00:00 +0100" value="HKCategoryValueSleepAnalysisAsleepDeep"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" startDate="2026-11-30 03:00:00 +0100" endDate="2026-11-30 06:55:00 +0100" value="HKCategoryValueSleepAnalysisAsleepREM"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="iPhone" startDate="2026-11-30 22:50:00 +0100" endDate="2026-12-01 06:40:00 +0100" value="HKCategoryValueSleepAnalysisInBed"/>
 <Record type="HKQuantityTypeIdentifierTimeInDaylight" startDate="2026-11-30 12:00:00 +0100" endDate="2026-11-30 12:10:00 +0100" value="10"/>
 <Record type="HKQuantityTypeIdentifierTimeInDaylight" startDate="2026-11-30 15:00:00 +0100" endDate="2026-11-30 15:25:00 +0100" value="25"/>
 <Record type="HKQuantityTypeIdentifierAppleExerciseTime" startDate="2026-11-30 18:00:00 +0100" endDate="2026-11-30 18:30:00 +0100" value="30"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-30 09:00:00 +0100" endDate="2026-11-30 09:00:00 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-30 10:00:00 +0100" endDate="2026-11-30 10:00:00 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-30 09:20:00 +0100" endDate="2026-11-30 09:20:00 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-30 09:40:00 +0100" endDate="2026-11-30 09:40:00 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-30 10:20:00 +0100" endDate="2026-11-30 10:20:00 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" startDate="2026-11-30 10:40:00 +0100" endDate="2026-11-30 10:40:00 +0100" value="70"/>
 <Record type="HKQuantityTypeIdentifierTimeInDaylight" startDate="2026-11-30 12:00:00 +0100" endDate="2026-11-30 12:10:00 +0100" value="10"/>
</HealthData>
"""


def test_tijden_lezen():
    assert lees_tijd("2026-11-30 07:10:00 +0100", TZ) == datetime(2026, 11, 30, 7, 10, tzinfo=TZ)
    assert lees_tijd("2026-11-30T06:10:00Z", TZ) == datetime(2026, 11, 30, 7, 10, tzinfo=TZ)
    assert lees_tijd("2026-11-30 07:10", TZ) == datetime(2026, 11, 30, 7, 10, tzinfo=TZ)
    assert lees_tijd("onzin", TZ) is None


def test_apple_export(tmp_path):
    pad = tmp_path / "export.xml"
    pad.write_text(APPLE_XML, encoding="utf-8")
    eps = laad_slaap(pad, TZ)
    # Nacht 1: slaapfasen samengevoegd (10 min wakker valt binnen de nacht), "in bed" genegeerd.
    assert eps[0].start == datetime(2026, 11, 29, 23, 20, tzinfo=TZ)
    assert eps[0].eind == datetime(2026, 11, 30, 6, 55, tzinfo=TZ)
    # Nacht 2: alleen "in bed" van de iPhone: die tijden worden gebruikt.
    assert eps[1].start == datetime(2026, 11, 30, 22, 50, tzinfo=TZ)
    totalen = laad_dagtotalen(pad, TZ)
    assert totalen["daglicht"][date(2026, 11, 30)] == 35  # dubbele record (overlappende export) telt 1x
    assert totalen["sport"][date(2026, 11, 30)] == 30
    assert totalen["draaguren"][date(2026, 11, 30)] == 2


def test_health_auto_export_json_geaggregeerd(tmp_path):
    data = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "units": "hr",
                    "data": [
                        {
                            "date": "2026-11-30 00:00:00 +0100",
                            "sleepStart": "2026-11-29 23:30:00 +0100",
                            "sleepEnd": "2026-11-30 07:15:00 +0100",
                            "inBedStart": "2026-11-29 23:10:00 +0100",
                            "inBedEnd": "2026-11-30 07:20:00 +0100",
                            "asleep": 7.5,
                        }
                    ],
                },
                {"name": "time_in_daylight", "units": "min", "data": [{"date": "2026-11-30 00:00:00 +0100", "qty": 42}]},
            ]
        }
    }
    pad = tmp_path / "HealthAutoExport-2026-11-30.json"
    pad.write_text(json.dumps(data), encoding="utf-8")
    eps = laad_slaap(tmp_path, TZ)
    assert len(eps) == 1
    assert eps[0].start == datetime(2026, 11, 29, 23, 30, tzinfo=TZ)
    assert laad_dagtotalen(tmp_path, TZ)["daglicht"][date(2026, 11, 30)] == 42


def test_health_auto_export_json_per_fase(tmp_path):
    data = {
        "data": {
            "metrics": [
                {
                    "name": "sleep_analysis",
                    "data": [
                        {"startDate": "2026-11-29 23:30:00 +0100", "endDate": "2026-11-30 02:00:00 +0100", "value": "Core"},
                        {"startDate": "2026-11-30 02:00:00 +0100", "endDate": "2026-11-30 02:15:00 +0100", "value": "Awake"},
                        {"startDate": "2026-11-30 02:15:00 +0100", "endDate": "2026-11-30 07:00:00 +0100", "value": "REM"},
                    ],
                }
            ]
        }
    }
    (tmp_path / "x.json").write_text(json.dumps(data), encoding="utf-8")
    eps = laad_slaap(tmp_path, TZ)
    assert len(eps) == 1 and eps[0].duur_u == pytest.approx(7.5)


def test_eigen_csv_met_puntkomma(tmp_path):
    (tmp_path / "slaap.csv").write_text("start;eind\n2026-11-29 23:30;2026-11-30 07:00\n", encoding="utf-8")
    eps = laad_slaap(tmp_path, TZ)
    assert len(eps) == 1 and eps[0].duur_u == pytest.approx(7.5)


def test_samenvoegen_en_wekdag():
    a = Episode(datetime(2026, 11, 29, 23, tzinfo=TZ), datetime(2026, 11, 30, 3, tzinfo=TZ))
    b = Episode(datetime(2026, 11, 30, 3, 30, tzinfo=TZ), datetime(2026, 11, 30, 7, tzinfo=TZ))
    dutje = Episode(datetime(2026, 11, 30, 14, tzinfo=TZ), datetime(2026, 11, 30, 14, 25, tzinfo=TZ))
    samen = voeg_samen([b, a, dutje])
    assert len(samen) == 2
    assert wekdag(samen[0]) == date(2026, 11, 30)
    assert hoofdslaap_per_dag(samen)[date(2026, 11, 30)].duur_u == 8


def test_horloge_half_gedragen_telt_als_onbekend():
    totalen = {
        "daglicht": {date(2026, 11, 30): 5.0, date(2026, 11, 29): 70.0},
        "sport": {},
        "stappen": {},
        "draaguren": {date(2026, 11, 30): 5.0, date(2026, 11, 29): 16.0},
    }
    assert volledig_gedragen(totalen, date(2026, 11, 30)) is False
    assert volledig_gedragen(totalen, date(2026, 11, 29)) is True
    rijen = dagoverzicht([], totalen, [], 8.0, date(2026, 11, 30), dagen=2)
    assert rijen[0].daglicht_min == 70.0  # 29-11: volledig gedragen
    assert rijen[1].daglicht_min is None  # 30-11: maar 5 uur om -> onbekend, niet "5 minuten"
