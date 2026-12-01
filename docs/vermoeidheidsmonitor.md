# Vermoeidheidsmonitor

De sensor van het project: ziet via je webcam hoe slaperig je nu bent.
Installeren en dagelijks gebruik: zie de [README](../README.md). Normaal draait hij
onzichtbaar in de achtergronddienst `energie`. Dit document beschrijft het venster en
legt uit hoe de meting werkt.

**Alles blijft op je eigen computer.** Er wordt geen beeld opgeslagen of verstuurd.

---

## Gebruik

Het venster open je met `start_mac.command` (of `vermoeidheidsmonitor`). De
achtergronddienst pauzeert zolang het venster open is. Het venster toont je camerabeeld met de
gevolgde ogen en rechts je score. De niveaus volgen de Karolinska Sleepiness Scale (KSS), de
meest gebruikte gevalideerde schaal voor slaperigheid:

| Niveau | Score | Betekenis |
|---|---|---|
| **Alert** | 0–35 (KSS ≤ 5,5) | Niets aan de hand |
| **Slaperig** | 35–50 (KSS 5,5–6,5) | Eerste duidelijke signalen |
| **Zeer slaperig** | 50–100 (KSS ≥ 6,5) | Melding om pauze te nemen (hooguit eens per 20 minuten). Vanaf KSS 7 nemen reactietijd en concentratie aantoonbaar af. |

De camera meet *slaperigheid* (de neiging om in slaap te vallen), niet algemene vermoeidheid
of spierpijn.

Vallen je ogen langer dan anderhalve seconde dicht, dan krijg je meteen een melding.

**Toetsen in het venster**

| Toets | Wat het doet |
|---|---|
| `Q` of `Esc` | Stoppen |
| `P` | Pauze (bijvoorbeeld tijdens een videogesprek) |
| `V` | Camerabeeld verbergen of tonen; het meten gaat door |
| `K` | "Ik ben nu uitgerust": meet je ogen opnieuw en gebruik die meting als nieuwe referentie |

**Handige opties** (zet ze achter het startcommando, bijvoorbeeld `./start_mac.command --verberg-video`)

| Optie | Wat het doet |
|---|---|
| `--geen-venster` | Zonder venster (voor dagelijks gebruik is `energie` handiger) |
| `--verberg-video` | Start met verborgen camerabeeld |
| `--gevoeligheid laag/normaal/hoog` | Hoe snel je als slaperig wordt aangemerkt |
| `--geen-geluid` | Meldingen zonder geluid |
| `--camera 1` | Een andere camera gebruiken (`--zoek-cameras` toont welke er zijn) |
| `--rapport` | Toont het dagrapport van vandaag. Voor een andere dag: `--rapport 2026-12-01` |
| `--opnieuw-kalibreren` | Vergeet je opgeslagen referentie en begin opnieuw |

Voorbeeld van het dagrapport:
```
Tijd    Score                                  Niveau
09:00    12.3  ####..........................  alert
13:30    48.0  ##############................  slaperig (2x gegeeuwd)
15:00    66.1  ####################..........  zeer slaperig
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
precies dit: een sessie die slaperig begint, wordt toch als "zeer slaperig" herkend.

Daarnaast:
- Je referentie wordt **opgeslagen** en over meerdere dagen langzaam bijgesteld.
  Een vermoeide sessie mag de referentie maar half zo hard omlaag trekken als een
  frisse sessie hem omhoog trekt. Eén vermoeide start weegt na een paar dagen
  dus nauwelijks nog mee.
- Ben je wél fris en wil je opnieuw beginnen? Druk op **`K`**. Die meting telt
  dan volledig als je nieuwe referentie.
- De eerste keer duurt het kalibreren 30 seconden. Daarna wordt je opgeslagen
  profiel meteen gebruikt.

### Bril, lenzen, vieze glazen

Je hoeft niets in te stellen. Het programma vergelijkt je ogen steeds met hoe ze er de laatste
twee minuten op hun meest open momenten uitzagen. Zet je je bril op of af, doe je lenzen in, of is
je bril vies, dan past de referentie zich binnen een paar minuten vanzelf aan. Het opgeslagen
profiel helpt alleen de eerste drie minuten van een sessie en dooft daarna uit.

Waarom geen automatische brilherkenning? Die is geprobeerd: een donker montuur werd goed
herkend, maar een dun metalen montuur niet, en de meting verschilde per afstand tot de camera.
Zelf aanpassen is betrouwbaarder.

De ooglidmeting combineert de knippermaat van het model (70%) met de meetkunde van de
ooglidpunten (30%). De knippermaat heeft minder last van glazen en montuur.

Tips: licht van voren (geen raam achter je), en voorkom felle reflecties in je glazen.
Zonnebrillen en sterk getinte glazen werken niet.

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

Daarin vind je `profiel.json` en de map `logboek/`
met één CSV-bestand per dag, dat je in Excel of Numbers kunt openen. Verwijder
de map om alles te wissen.

---

## Voor ontwikkelaars

```bash
pip install -e ".[test]"
pytest
```

De tests gebruiken nepgezichten (uitgerust, licht slaperig, zeer slaperig, al slaperig bij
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

---

## Nauwkeurigheid en grenzen

* **Omrekening naar KSS.** De score (0-100) wordt omgerekend naar een geschatte KSS. Die
  omrekening is een eigen schatting, gebaseerd op bekende verbanden tussen PERCLOS en KSS
  (Wierwille 1994; Dinges 1998; Ingre 2006). Hij is niet gevalideerd voor deze webcamopstelling.
  Daarom leert de energieplanner bij met je eigen inschattingen.
* **PERCLOS bepaalt het niveau.** PERCLOS van 15% telt op zichzelf al als "slaperig", 30% als "zeer
  slaperig". Knipperduur, geeuwen en knikken kunnen de score alleen verder verhogen.
* **Naar beneden kijken** (toetsenbord, telefoon) laat oogleden lager lijken. Wijkt je hoofd meer
  dan 20° af van je gewone houding van het afgelopen kwartier, dan meet het programma de ogen even niet.
* **Langzaam zwaarder wordende oogleden.** De oogreferentie mag binnen een half uur hooguit 10%
  dalen, zodat een langzaam dichtzakkend ooglid niet als "nieuw normaal" wordt gezien. Ben je even
  uit beeld geweest (andere bril, lenzen), dan mag hij meteen opnieuw.
* **Weinig licht.** Getest: tot een heel donker beeld (helderheid ~6 van 255, met sensorruis)
  blijft de ooglidmeting goed. Daaronder meet het programma niet ("te donker"). Beeldverbetering
  (CLAHE) is ook getest, maar maakte de meting iets slechter en zit er daarom niet in. In het
  donker maakt een webcam minder beelden per seconde. Onder 20 per seconde telt de knipperduur
  niet mee, want die is dan onnauwkeurig.
* **Batterij.** Op batterij meet hij met 10 in plaats van 15 beelden per seconde.
