"""Alle drempels en gewichten op één plek.

De standaardwaarden komen uit onderzoek naar slaperigheid achter het stuur
(PERCLOS, knipperduur, geeuwen, knikken). Je kunt ze aanpassen, maar de
standaard is een redelijk startpunt voor iemand achter een beeldscherm.
"""

from __future__ import annotations

from dataclasses import dataclass

GEVOELIGHEDEN = {"laag": 0.8, "normaal": 1.0, "hoog": 1.25}


@dataclass
class Instellingen:
    # --- Persoonlijke referentie ("hoe zien jouw open ogen eruit") ---
    referentie_venster_s: float = 120.0  # rollend venster voor de sessie-referentie
    referentie_opwarm_s: float = 30.0  # minimale meetduur zonder opgeslagen profiel
    referentie_percentiel: float = 90.0  # "meest open" momenten tellen als open
    # Na zoveel seconden meten telt het opgeslagen profiel niet meer mee, zodat
    # bril/lenzen/vieze glazen binnen een paar minuten vanzelf goed zitten.
    profiel_uitdoof_s: float = 180.0

    # --- Oogsluiting ---
    # Bij een gesloten oog is de EAR ongeveer 35% van de open waarde.
    gesloten_ear_verhouding: float = 0.35
    # Gewicht van MediaPipe's eigen knippermaat t.o.v. de EAR-meetkunde.
    # De knippermaat is robuuster bij een bril (glazen en montuur verstoren de
    # randpunten van de ogen), de EAR is preciezer zonder bril. 0,7 werkt voor beide.
    gewicht_knippermaat: float = 0.7
    max_hoofddraaiing_graden: float = 35.0  # daarboven is de oogmeting onbetrouwbaar
    max_hoofdkanteling_graden: float = 20.0  # t.o.v. je gewone houding (bijv. omlaag kijken)
    min_fps_knipperduur: float = 20.0

    # --- Knipperen ---
    dicht_drempel: float = 0.5  # sluiting waarboven het oog "dicht" is
    open_drempel: float = 0.35  # sluiting waaronder het oog weer "open" is
    lange_knipper_s: float = 0.4
    max_knipper_s: float = 1.5  # langer = "ogen lang dicht", geen knipper meer

    # --- PERCLOS (percentage tijd dat de ogen >= 80% dicht zijn) ---
    perclos_venster_s: float = 60.0
    perclos_drempel: float = 0.8
    perclos_min_meting_s: float = 30.0

    # --- Geeuwen ---
    geeuw_drempel: float = 0.55  # mond-open-maat (0..1)
    geeuw_einde_drempel: float = 0.35
    geeuw_min_s: float = 1.5

    # --- Knikken (hoofd zakt weg en schiet terug) ---
    knik_drempel_graden: float = 15.0
    knik_terug_graden: float = 7.0
    knik_min_s: float = 0.2
    knik_max_s: float = 3.0
    knik_mediaan_venster_s: float = 30.0

    # --- Score ---
    gevoeligheid: float = 1.0
    score_tijdconstante_s: float = 20.0
    grens_licht: float = 35.0
    grens_moe: float = 50.0  # ~KSS 6,5
    hysterese: float = 5.0
    # Achter een scherm knipper je veel minder dan in rust (~5-10/min; Patel 1991,
    # Tsubota 1993). Wordt per persoon geleerd uit minuten waarin je alert bent.
    standaard_knipper_per_min: float = 10.0

    # --- Meldingen ---
    melding_moe_pauze_s: float = 20 * 60
    melding_lang_dicht_pauze_s: float = 3 * 60

    # --- Overig ---
    geen_gezicht_s: float = 5.0
    logboek_interval_s: float = 10.0
    profiel_opslaan_interval_s: float = 10 * 60
    min_sessie_voor_profiel_s: float = 3 * 60

    @property
    def knippermaat_gewicht(self) -> float:
        return self.gewicht_knippermaat
