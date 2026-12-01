# Vermoeidheidsmonitor

Een programma voor Mac en Windows dat via je webcam ziet of je moe wordt.
Bij vermoeidheid krijg je een melding om pauze te nemen.

**Alles blijft op je eigen computer.** Er wordt geen beeld opgeslagen of
verstuurd. Alleen een paar getallen (je score per 10 seconden en je persoonlijke
referentie) worden lokaal bewaard.

---

## Installeren

### Mac
1. Installeer Python 3.10 of nieuwer via <https://www.python.org/downloads/>
   (als je dat nog niet hebt).
2. Dubbelklik op **`installeer_mac.command`**.
   Weigert macOS het bestand? Klik er dan met de rechtermuisknop op en kies **Open**.
3. Start het programma met **`start_mac.command`**, of met
   **`start_mac_bril.command`** als je je bril op hebt.
4. De eerste keer vraagt macOS om cameratoegang voor Terminal. Klik op **Sta toe**.
   Heb je per ongeluk geweigerd? Ga dan naar *Systeeminstellingen → Privacy en
   beveiliging → Camera* en zet Terminal aan.

### Windows
1. Installeer Python 3.10 of nieuwer via <https://www.python.org/downloads/>
   en vink tijdens de installatie **"Add python.exe to PATH"** aan.
2. Dubbelklik op **`installeer_windows.bat`**.
3. Start het programma met **`start_windows.bat`**, of met **`start_windows_bril.bat`**.

### Handmatig (voor wie dat liever doet)
```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/vermoeidheidsmonitor
```

---

## Gebruik

Ga gewoon achter je computer zitten. Het venster toont je camerabeeld met de
gevolgde ogen en rechts je score:

| Niveau | Score | Betekenis |
|---|---|---|
| **Fris** | 0–35 | Niets aan de hand |
| **Licht vermoeid** | 35–60 | Eerste signalen |
| **Moe** | 60–100 | Je krijgt een melding om pauze te nemen (hooguit eens per 20 minuten) |

Vallen je ogen langer dan anderhalve seconde dicht, dan krijg je meteen een melding.

**Toetsen in het venster**

| Toets | Wat het doet |
|---|---|
| `Q` of `Esc` | Stoppen |
| `P` | Pauze (bijvoorbeeld tijdens een videogesprek) |
| `V` | Camerabeeld verbergen of tonen; het meten gaat door |
| `K` | "Ik ben nu uitgerust": meet je ogen opnieuw en gebruik die meting als nieuwe referentie |

**Handige opties** (zet ze achter het startcommando, bijvoorbeeld `./start_mac.command --geen-venster`)

| Optie | Wat het doet |
|---|---|
| `--bril` | Voor als je een bril draagt (zie hieronder) |
| `--geen-venster` | Draait onzichtbaar op de achtergrond; je krijgt alleen meldingen |
| `--verberg-video` | Start met verborgen camerabeeld |
| `--gevoeligheid laag/normaal/hoog` | Hoe snel je als moe wordt aangemerkt |
| `--geen-geluid` | Meldingen zonder geluid |
| `--camera 1` | Een andere camera gebruiken (`--zoek-cameras` toont welke er zijn) |
| `--rapport` | Toont het dagrapport van vandaag. Voor een andere dag: `--rapport 2026-12-01` |
| `--opnieuw-kalibreren` | Vergeet je opgeslagen referentie en begin opnieuw |

Voorbeeld van het dagrapport:
```
Tijd    Score                                  Niveau
09:00    12.3  ####..........................  fris
13:30    48.0  ##############................  licht vermoeid (2x gegeeuwd)
15:00    66.1  ####################..........  moe
```

---

## Hoe het werkt

1. **Gezicht volgen.** Google's MediaPipe Face Landmarker vindt in elk
   camerabeeld 478 punten op je gezicht. Het model staat in
   `src/vermoeidheidsmonitor/modellen/` en draait offline.
2. **Signalen meten:**
   - **Ogen dicht (PERCLOS):** het percentage tijd dat je ogen voor minstens
     80% dicht zijn. Dit is de best onderzochte maat voor slaperigheid en telt
     het zwaarst mee.
   - **Trage knipperingen:** de gemiddelde knipperduur. Een frisse knipper duurt
     ongeveer 0,15 seconde, een vermoeide 0,3 tot 0,5 seconde.
   - **Knipperfrequentie** ten opzichte van wat voor jou normaal is.
   - **Geeuwen:** de mond staat langer dan 1,5 seconde wijd open. Praten telt niet mee.
   - **Knikken:** je hoofd zakt weg en schiet terug.
   - **Ogen vielen dicht:** je ogen zijn langer dan 1,5 seconde dicht.
3. **Ooglidmeting:** hiervoor worden twee onafhankelijke methoden gecombineerd:
   de meetkunde van de ooglidpunten (de *Eye Aspect Ratio*) en de knippermaat
   die het model zelf geeft. Daardoor is de meting stabieler.
4. **Score:** de signalen worden gewogen opgeteld tot een getal van 0 tot 100 en
   over ongeveer 20 seconden gemiddeld, zodat één keer knipperen of geeuwen
   geen alarm geeft.

### Kalibreren: wat als je bij de start al moe bent?

Het programma meet niet "hoe je eruitziet als je uitgerust bent". Het meet hoe ver
**je ogen open gaan op hun meest open momenten**. Ook als je moe bent, zijn je
ogen tussen het knipperen en wegzakken door regelmatig gewoon helemaal open.
Moeheid zie je vooral aan **hoe vaak en hoe lang** je ogen (half) dicht zijn,
en dat wordt pas daarna gemeten. Een test in `tests/test_monitor.py` controleert
precies dit: een sessie die vermoeid begint, wordt toch als "moe" herkend.

Daarnaast:
- Je referentie wordt **opgeslagen** en over meerdere dagen langzaam bijgesteld.
  Een vermoeide sessie mag de referentie maar half zo hard omlaag trekken als een
  frisse sessie hem omhoog trekt. Eén vermoeide start weegt na een paar dagen
  dus nauwelijks nog mee.
- Ben je wél fris en wil je opnieuw beginnen? Druk op **`K`**. Die meting telt
  dan volledig als je nieuwe referentie.
- De eerste keer duurt het kalibreren 30 seconden. Daarna wordt je opgeslagen
  profiel meteen gebruikt.

### Bril

Een bril is geen probleem, maar start het programma dan met **`--bril`** (of
met `start_mac_bril.command` of `start_windows_bril.bat`). Dat doet twee dingen:
- Er wordt een **apart profiel** bijgehouden voor met en zonder bril. Glazen
  veranderen voor de camera hoe je ogen eruitzien, dus anders zou de referentie
  steeds verspringen.
- De knippermaat van het model krijgt meer gewicht dan de randpunten van de
  ogen, omdat die randpunten door de glazen en het montuur minder precies zijn.

Tips: zorg voor licht van voren (niet een raam achter je) en voorkom felle
reflecties in je glazen, bijvoorbeeld door het scherm iets minder fel te zetten
of de camera iets hoger te plaatsen. Zonnebrillen en sterk getinte glazen werken niet.

### Wat het niet kan

Het programma geeft een goede indicatie, maar het is geen medisch hulpmiddel.
Slecht licht, wegkijken of een camera die schuin staat maken de meting minder
nauwkeurig. Kijk je ver opzij (meer dan 35 graden), dan meet het programma
tijdelijk je ogen niet en meldt het "hoofd te ver gedraaid".

---

## Waar staan mijn gegevens?

| Systeem | Map |
|---|---|
| Mac | `~/Library/Application Support/Vermoeidheidsmonitor/` |
| Windows | `%APPDATA%\Vermoeidheidsmonitor\` |

Daarin vind je `profiel.json` (of `profiel_bril.json`) en de map `logboek/`
met één CSV-bestand per dag, dat je in Excel of Numbers kunt openen. Verwijder
de map om alles te wissen.

---

## Voor ontwikkelaars

```bash
pip install -e ".[test]"
pytest
```

De tests gebruiken nepgezichten (uitgerust, licht vermoeid, moe, al moe bij
de start) en het echte model op een testfoto. Die foto wordt bij de eerste
testrun gedownload; zonder internet wordt die test overgeslagen.

| Bestand | Inhoud |
|---|---|
| `app.py` | Opstarten, hoofdlus, opties |
| `gezicht.py` | MediaPipe Face Landmarker |
| `kenmerken.py` | Eye Aspect Ratio, mondopening, hoofdstand, oogsluiting |
| `referentie.py` | Persoonlijke referentie (kalibratie) |
| `detectoren.py` | Knipperen, PERCLOS, geeuwen, knikken |
| `score.py` | Score en niveaus |
| `monitor.py` | Combineert alles per camerabeeld |
| `instellingen.py` | Alle drempels op één plek |
| `profiel.py`, `logboek.py`, `rapport.py` | Opslag en dagrapport |
| `meldingen.py` | Systeemmeldingen voor Mac, Windows en Linux |
| `weergave.py` | Het venster |

Het meegeleverde model `face_landmarker.task` is van Google MediaPipe en valt
onder de Apache License 2.0.
