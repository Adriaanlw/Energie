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

| | Niveau | Betekenis |
|---|---|---|
| 🟢 | alert | je bent wakker en scherp |
| 🟡 | neutraal | niet echt alert, niet slaperig |
| 🟠 | slaperig | eerste tekenen van slaperigheid |
| 🔴 | zeer slaperig | je concentratie en reactietijd gaan merkbaar achteruit: pauze |
| ⏸ | gepauzeerd | camera staat uit |

(De niveaus volgen de Karolinska Sleepiness Scale, de meest gebruikte wetenschappelijke schaal
voor slaperigheid: alert = 1-4, neutraal = 5, slaperig = 6, zeer slaperig = 7-9.)

Klik op het bolletje en je ziet in welke fase van de dag je zit ("ochtendpiek tot 11:20"), hoe
lang je nog alert blijft en hoe laat je naar bed moet. Ook kun je daar pauzeren, aangeven hoe
slaperig je je voelt, koffie en dutjes noteren, en het **dashboard** openen: een overzicht in
Apple-stijl met je energiecurve in kleur, korte adviezen, je ritme voor de week, je chronotype
en je agenda-instellingen. (Tip: in Safari kun je het dashboard met Archief › Voeg toe aan Dock
als eigen app in je Dock zetten.) Wat er in de menubalk staat, kies je in het dashboard:
alleen het bolletje, bolletje met cijfer (KSS), alleen het cijfer, of ook hoe lang je nog alert blijft.

---

## Installeren (Mac): eenmalig, ongeveer 10 minuten

Je hebt een internetverbinding nodig. Verder hoef je niets vooraf te installeren.

1. **Download** dit project: op GitHub de groene knop **Code → Download ZIP**. Je Mac pakt het
   zip-bestand meestal vanzelf uit in **Downloads**.
2. **Open Terminal**: druk op **⌘ + spatie**, typ `Terminal` en druk op Enter.
3. Typ `bash` en dan **een spatie** (nog niet op Enter drukken).
4. **Sleep** het bestand `installeer_mac.command` uit de gedownloade map naar het Terminal-venster
   en druk op **Enter**.
   (Dubbelklikken werkt niet: macOS blokkeert gedownloade scripts. Via Terminal mag het wel.)
5. Wacht tot er "Klaar!" staat. Het installatiescript zet alles in een vaste programmamap en
   haalt zelf de juiste versie van Python op. Je mag de gedownloade map daarna weggooien.
6. macOS vraagt om toegang tot de **camera** voor "Energie": klik op **Sta toe**.
7. Er verschijnt een korte **welkomstuitleg**. Daarin:
   * zie je een testmelding. Zie je die niet, zet dan meldingen aan voor "Scripteditor" bij
     Systeeminstellingen → Meldingen;
   * kies je je **slaapgegevens**. Het programma zoekt zelf naar de map van Health Auto Export
     in iCloud Drive en vraagt alleen of het die mag gebruiken;
   * kun je je **agenda** koppelen. Dan weet het programma hoe laat je op moet; macOS vraagt
     één keer om toestemming.

Het bolletje start voortaan vanzelf bij het inloggen. Heb je op **Stoppen** geklikt? Open dan
**Energie** via Spotlight (⌘ + spatie, typ "Energie"), of wacht tot je de volgende keer inlogt.

Meldingen die je tijdens de installatie kunt zien, en wat je doet:
* "Terminal wil toegang tot je Downloads-map": **OK**.
* "Achtergrondonderdeel toegevoegd": dat is Energie die vanzelf start. **Laat het aan staan.**
* "Energie wil toegang tot de camera" / "tot je agenda": **Sta toe**.
* Eventueel "Energie wil toegang tot bestanden in iCloud Drive" (om je slaapgegevens te lezen):
  **Sta toe**.

### Health Auto Export instellen (op je iPhone)

Health Auto Export zet je slaap- en horlogegegevens automatisch in iCloud Drive (daarvoor is de
betaalde versie nodig). In de app, bij **Nieuwe Automatisering**:

| Instelling | Kies |
|---|---|
| Ingeschakeld | **aan** |
| Automatiseringstype | **iCloud Drive** (niet REST API) |
| Datatype | Gezondheidsmetrieken |
| Selecteer gezondheidsstatistieken | **Slaapanalyse, Tijd in daglicht, Trainingstijd (Apple Exercise Time), Stappen, Hartslag** |
| Exportformaat / versie | **JSON**, v2 |
| Datumbereik | **Afgelopen 7 dagen** (dubbele gegevens worden eruit gefilterd) |
| Gegevens samenvatten | aan |
| Tijdsgroepering | **Uur** (niet dag: aan de hartslag per uur ziet Energie hoe lang je je horloge droeg) |
| Batchverzoeken | uit |
| Synchronisatiefrequentie | **elk uur** (vaker heeft geen zin: slaap verandert maar één keer per nacht, en het kost batterij) |
| Meldingen | mag je uitzetten |

**Eenmalig ook je geschiedenis:** maak daarnaast één keer een handmatige export (Exporteren in de
app) van **de afgelopen 3 maanden** naar dezelfde iCloud-map, met dezelfde instellingen. Dan kent
Energie meteen je ritme en chronotype, in plaats van over een paar weken.

Geen Health Auto Export? Exporteer dan in de Gezondheid-app → je profielfoto → **Exporteer alle
gezondheidsgegevens**, pak `export.zip` uit en kies die map via het bolletje → **Instellingen** →
**Kies map met slaapgegevens**. Dat moet je dan wel af en toe herhalen.

### Windows

Gebruik `installeer_windows.bat` (daarvoor moet je eerst Python 3.12 installeren via python.org).
Er is daar geen bolletje, alleen meldingen. Let op: op Windows kan maar één programma tegelijk de
camera gebruiken. Pauzeer voor een videogesprek met `energie pauze 60`.

---

## Dagelijks gebruik

Niets. Kijk af en toe naar het bolletje en lees de meldingen. Wil je de voorspelling sneller
persoonlijk maken, kies dan een paar keer per week in het menu **Hoe slaperig voel ik me?**.

Wil je objectief weten hoe scherp je bent? Doe af en toe de **Reactietest (3 minuten)** uit het
menu. Bij chronisch te weinig slaap voel je je vaak niet slaperig, maar reageer je wel trager;
deze test laat dat zien.

Je krijgt meldingen voor:

* licht: daglichtlamp of naar buiten binnen een uur na het opstaan,
* je ochtendpiek, middagdip en tweede piek als ze beginnen,
* je laatste koffie (8 uur voor bedtijd),
* licht dimmen (2,5 uur voor bedtijd) en naar bed,
* een waarschuwing als je erg slaperig wordt of je ogen dichtvallen.

De camera rust vanzelf als je scherm vergrendeld is of als je 10 minuten niet in beeld bent.

Wil je meer zien? Kies in het menu van het bolletje **Dagoverzicht en advies**. Je ziet dan je
energiecurve, je fasen, het licht- en slaapadvies en je planning. In Terminal kan ook:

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
| `energieplanner voel 4` | aangeven hoe slaperig je je voelt (1-9), net als in het menu |
| `energieplanner kalibreer` | nu meteen persoonlijk maken (gebeurt ook vanzelf elke week) |
| `energie pauze 30` / `energie hervat` / `energie status` | de achtergronddienst besturen |
| `vermoeidheidsmonitor` | venster met camerabeeld en alle metingen (vraagt de eerste keer cameratoegang voor Terminal) |

---

## Hoe het zich aan jou aanpast

| Wat | Hoe | Vanaf |
|---|---|---|
| Je ogen (bril, lenzen, vieze glazen) | De camera vergelijkt je ogen steeds met hoe ze er de laatste minuten op hun meest open momenten uitzagen | direct, binnen ~3 min aangepast |
| Je biologische klok | Volgt je slaaptijden, maar traag (max ~1 uur per dag), zoals de echte klok | na een paar nachten |
| Onregelmatige nachten | Eén late nacht schuift de klok maar deels; de onzekerheid (bandbreedte) wordt groter | direct |
| Slaapbehoefte | Je gemiddelde slaap over de week; later ook: na hoeveel slaap je het alertst was | ~2 weken |
| Chronotype | MCTQ: midden van je slaap op vrije dagen, gecorrigeerd voor inhaalslaap | voorlopig na 2 weken, betrouwbaar na 4 |
| Vorm van je dag | Elke week vanzelf: verschuiving van je klok en diepte van je middagdip, uit je eigen inschattingen ("Hoe slaperig voel ik me?") en momenten waarop de camera slaperigheid zag | na ~1-2 weken |
| Vandaag | Ziet de camera dat je slaperiger bent dan voorspeld, of geef je zelf iets aan, dan schuift de voorspelling mee | direct |
| Dagen zonder horloge | Tellen als *onbekend*, niet als 0. Nachten zonder gegevens worden aangevuld met je gewoonte | |
| Horloge maar half om | Aan je hartslagmetingen ziet hij hoeveel uur het horloge om was. Onder 12 uur tellen daglicht, stappen en sport van die dag niet mee | |

Meer uitleg en de wetenschap erachter:
* [docs/energieplanner.md](docs/energieplanner.md): het model, chronotype, slaapschuld, licht, jetlag en de bronnen
* [docs/vermoeidheidsmonitor.md](docs/vermoeidheidsmonitor.md): hoe de camera slaperigheid meet

### Verwijderen

```bash
~/Library/Application\ Support/Energie/venv/bin/energie autostart uit
```
Gooi daarna weg: `~/Applications/Energie.app` en de mappen `Energie`, `Energieplanner` en
`Vermoeidheidsmonitor` in `~/Library/Application Support`.

---

## Privacy

Geen camerabeeld wordt opgeslagen of verstuurd. Bewaard worden alleen getallen (score per
10 seconden, je referentie, je instellingen), lokaal in
`~/Library/Application Support/Vermoeidheidsmonitor` en `~/Library/Application Support/Energieplanner`
(het programma zelf staat in `~/Library/Application Support/Energie`).
Het groene cameralampje brandt zolang de dienst meet. Pauzeer via het bolletje als je dat wilt.

## Voor ontwikkelaars

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```
