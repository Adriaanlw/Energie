# Energie

Twee programma's die samenwerken. Alles draait op je eigen computer.

| Onderdeel | Wat het doet |
|---|---|
| **Vermoeidheidsmonitor** (de sensor) | Ziet via je webcam hoe slaperig je nu bent: hoe lang je ogen dicht zijn, hoe traag je knippert, of je geeuwt of knikt. |
| **Energieplanner** (de voorspeller) | Voorspelt je alertheid over de dag met het wetenschappelijke driefasenmodel (slaapdruk + biologische klok + slaapinertie), en geeft slaap-, licht- en reisadvies. |

Samen: de planner voorspelt, de camera meet, en de planner leert van die metingen hoe jouw klok
echt loopt.

Je hoeft niets te starten. Na de installatie draait alles op de achtergrond en zie je
rechtsboven in je menubalk een bolletje met je niveau:

| | Niveau | KSS (Karolinska Sleepiness Scale) |
|---|---|---|
| 🟢 | alert | 1-4 |
| 🟡 | redelijk alert | 5 |
| 🟠 | slaperig | 6-7 |
| 🔴 | zeer slaperig | 7-9 |
| ⏸ | gepauzeerd (camera vrij) | |

Klik op het bolletje voor je fase ("ochtendpiek tot 11:20"), hoe lang je nog alert blijft,
je bedtijd, en knoppen om te pauzeren.

---

## Installeren (Mac): eenmalig, ongeveer 10 minuten

**1. Python installeren**
Ga naar <https://www.python.org/downloads/>, download de nieuwste versie voor macOS en
installeer die (gewoon steeds op "Ga door" klikken).

**2. Dit project downloaden en installeren**
1. Download dit project als ZIP (op GitHub: groene knop **Code → Download ZIP**) en pak het
   uit, bijvoorbeeld in je map Documenten.
2. Klik met de **rechtermuisknop** op `installeer_mac.command` en kies **Open** (de eerste
   keer weigert macOS een dubbelklik op gedownloade scripts). Bevestig met **Open**.
3. Wacht tot het klaar is. macOS vraagt om toegang tot de **camera** voor "Energie": klik op
   **Sta toe**.

Rechtsboven verschijnt nu het bolletje. Het start voortaan vanzelf bij het inloggen.

**3. Slaapgegevens koppelen (Apple Watch / iPhone)**
Je hebt Health Auto Export al. Zo stel je het in:
1. Open Health Auto Export → **Automations** → nieuwe automatisering → **iCloud Drive**.
2. Kies als gegevens: **Sleep Analysis**, **Time in Daylight**, **Apple Exercise Time**,
   **Step Count** en **Heart Rate**. Formaat **JSON**, periode **dagelijks**.
3. Kies als map bijvoorbeeld `iCloud Drive/Health Auto Export`.
4. Open op je Mac **Terminal** (via Spotlight: ⌘-spatie, typ "Terminal") en typ:
   ```bash
   energieplanner instellen --slaapbron "~/Library/Mobile Documents/com~apple~CloudDocs/Health Auto Export"
   ```
   Staat de map ergens anders, sleep hem dan naar het Terminal-venster om het pad te krijgen.

Geen Health Auto Export? Exporteer dan in de Gezondheid-app → je profielfoto →
**Exporteer alle gezondheidsgegevens**, pak `export.zip` uit en gebruik `export.xml` als slaapbron.

**4. Agenda koppelen (aanbevolen)**
```bash
energieplanner instellen --agenda mac --voorbereiding 60
```
macOS vraagt één keer om toegang tot je agenda. Wil je alleen bepaalde agenda's laten meetellen:
`--kalenders Werk,Studie`. `--voorbereiding` is het aantal minuten tussen opstaan en je eerste
afspraak, inclusief reizen.

Daarmee weet de planner hoe laat je op moet. Zonder ochtendverplichtingen schuift hij je
wektijd langzaam naar je natuurlijke ritme. Komt er een vroege verplichting aan, dan begint hij
een paar dagen vooraf met elke dag een half uur eerder.

**Windows** werkt ook: gebruik `installeer_windows.bat`. Er is daar geen menubalk-bolletje,
alleen meldingen. Let op: op Windows kan maar één programma tegelijk de camera gebruiken.
Pauzeer voor een videogesprek met `energie pauze 60`.

---

## Dagelijks gebruik

Niets. Kijk af en toe naar het bolletje en lees de meldingen:

* licht: daglichtlamp of naar buiten binnen een uur na het opstaan,
* je ochtendpiek, middagdip en tweede piek als ze beginnen,
* je laatste koffie (8 uur voor bedtijd),
* licht dimmen (2,5 uur voor bedtijd) en naar bed,
* een waarschuwing als je erg slaperig wordt of je ogen dichtvallen.

Wil je meer zien? Dubbelklik op `vandaag_mac.command`, of kies in het menu van het bolletje
**Dagoverzicht en advies**. In Terminal kan ook:

| Opdracht | Wat je ziet |
|---|---|
| `energieplanner` | energiecurve van vandaag, je fase en hoe lang nog |
| `energieplanner planning` | wektijden en bedtijden voor de komende 2 weken, met reden |
| `energieplanner advies` | slaap- en lichtadvies voor vandaag (met zon op/onder in Groningen) |
| `energieplanner dagen` | dagen vergelijken: slaap, slaapschuld, daglicht, sport, gemeten slaperigheid, en wat samenhangt |
| `energieplanner chronotype` | ochtend- of avondmens (MCTQ) |
| `energieplanner reis --naar Tokyo --vertrek 2027-03-01 --terug 2027-03-15` | jetlagplan: wanneer licht zoeken/vermijden en slapen |
| `energieplanner scenario later 2` | wat te doen als je 2 uur later naar bed gaat |
| `energieplanner scenario eerder 1.5 --dagen 3` | wat te doen als je 3 dagen 1,5 uur eerder op moet |
| `energieplanner kalibreer` | model persoonlijk maken met de camerametingen (na ~1 week) |
| `energie pauze 30` / `energie hervat` / `energie status` | de achtergronddienst besturen |
| `vermoeidheidsmonitor` | venster met camerabeeld en alle metingen |

---

## Hoe het zich aan jou aanpast

| Wat | Hoe | Vanaf |
|---|---|---|
| Je ogen (bril, lenzen, vieze glazen) | De camera vergelijkt je ogen steeds met hoe ze er de laatste minuten op hun meest open momenten uitzagen | direct, binnen ~3 min aangepast |
| Je biologische klok | Volgt je slaaptijden, maar traag (max ~1 uur per dag), zoals de echte klok | na een paar nachten |
| Onregelmatige nachten | Eén late nacht schuift de klok maar deels; de onzekerheid (bandbreedte) wordt groter | direct |
| Slaapbehoefte | Gemiddelde slaap op vrije dagen; later ook: na hoeveel slaap was je het alertst | ~2 weken |
| Chronotype | MCTQ: midden van je slaap op vrije dagen, gecorrigeerd voor inhaalslaap | voorlopig na 2 weken, betrouwbaar na 4 |
| Vorm van je dag | Kalibratie op camerametingen: verschuiving van je klok, diepte van je middagdip, schaal | ~1 week met camera (`energieplanner kalibreer`) |
| Vandaag | Ben je het afgelopen half uur slaperiger dan voorspeld, dan schuift de voorspelling mee | direct |
| Dagen zonder horloge | Tellen als *onbekend*, niet als 0. Nachten zonder gegevens worden aangevuld met je gewoonte | |
| Horloge maar half om | Aan je hartslagmetingen ziet hij hoeveel uur het horloge om was. Onder 12 uur tellen daglicht, stappen en sport van die dag niet mee | |

Meer uitleg en de wetenschap erachter:
* [docs/energieplanner.md](docs/energieplanner.md): het model, chronotype, slaapschuld, licht, jetlag en de bronnen
* [docs/vermoeidheidsmonitor.md](docs/vermoeidheidsmonitor.md): hoe de camera slaperigheid meet

## Privacy

Geen camerabeeld wordt opgeslagen of verstuurd. Bewaard worden alleen getallen (score per
10 seconden, je referentie, je instellingen), lokaal in
`~/Library/Application Support/Vermoeidheidsmonitor` en `~/Library/Application Support/Energieplanner`.
Het groene cameralampje brandt zolang de dienst meet; pauzeer via het bolletje als je dat wilt.

## Voor ontwikkelaars

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```
