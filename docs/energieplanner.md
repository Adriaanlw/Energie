# Energieplanner: de wetenschap

Wat de planner doet, waarom zo, en hoe zeker dat is. Bij elk onderdeel staat hoe sterk het
bewijs is.

## 1. Het alertheidsmodel

**Basis: het driefasenmodel van alertheid** (Three Process Model; Åkerstedt & Folkard 1997,
gevalideerd door o.a. Ingre e.a. 2014). Het bouwt voort op Borbély's tweeprocessenmodel
(1982), het meest gebruikte model in de slaapwetenschap.

```
alertheid = S + C + W            KSS = 10,6 - 0,6 x alertheid      (1 = extreem alert, 9 = vecht tegen slaap)
```

| Proces | Betekenis | Waarden |
|---|---|---|
| **S** slaapdruk | daalt tijdens het wakker zijn, herstelt tijdens slaap | wakker: naar 2,4 met 0,0353/uur; slaap: naar 14,3 met 0,381/uur |
| **C** biologische klok | 24-uursgolf, top in de namiddag | amplitude 2,5; top 16,8 uur bij een gemiddeld chronotype |
| **W** slaapinertie | suf na het wakker worden | -5,72 x e^(-1,51 x uren wakker) |

De KSS-omrekening en de slaapinertie zijn gecontroleerd tegen Ingre e.a. (2014). De waarden van S
en C zijn de standaardwaarden uit de literatuur. Ze konden vanuit de bouwomgeving niet opnieuw
in het artikel worden nagekeken. De tests controleren wel de bekende uitkomsten: KSS ongeveer 3
in de ochtend, en 7 of hoger om 4 uur 's nachts als je doorhaalt.

**Twee aanpassingen:**

1. **De klok schuift mee met jouw ritme.** De top van C ligt bij `16,8 + (jouw midslaap - 3:00)`.
   Wie van 1:00 tot 9:00 slaapt (midslaap 5:00), heeft alles twee uur later.
2. **Middagdip** (eigen uitbreiding). Het originele model heeft geen middagdip; de alertheid is
   dan de hele middag vrijwel vlak. Veel studies vinden een piek in de late ochtend, een dip
   tussen 13:00 en 16:00 en een tweede piek in de late middag of vroege avond (Monk 2005). Het
   model voegt daarom een klokgebonden dal toe: een klokvorm (gaussisch) met een breedte van
   1,5 uur, 2,8 uur voor de top van C. Ten opzichte van het model zonder dip is het dal ~0,9
   KSS-punt diep; ten opzichte van je ochtendpiek zie je ~0,35 KSS-punt terug. Bewust geen volledige
   12-uursgolf, want die zou ook 's nachts en vroeg in de ochtend iets doen, en daar is geen
   bewijs voor. Uitkomst bij een slaap van 23:00 tot 07:00: piek rond 11:00, dip rond 13:45,
   tweede piek rond 17:00. De kalibratie kiest de diepte (×0,5, ×1 of ×1,5). Uitzetten kan met
   `energieplanner instellen --middagdip uit`.
   *Bewijs: redelijk dat de dip bestaat; de grootte is individueel.*
3. **Slaapinertie na een dutje.** Na een kort dutje ben je nauwelijks suf (Brooks & Lack 2006).
   Daarom wordt W geschaald met 1 - e^(-slaapduur / 1 uur): na een dutje van 20 minuten ~30%,
   na een nacht 100%.

4. **Breekpunt in het herstel tijdens de slaap** (zoals in het originele model): tot S = 12,2
   herstelt de slaapdruk exponentieel, daarboven lineair en traag. Zonder breekpunt herstelt S
   ook na een korte nacht vrijwel volledig, en reageert de curve nauwelijks op te weinig slaap.
   De helling boven het breekpunt (0,4 per uur) kon niet tegen het artikel worden gecontroleerd.
   Hij is zo gekozen dat een nacht van 8 uur de slaapdruk precies volledig herstelt, zoals in
   het originele model. Een nacht van 4 uur geeft dan de volgende ochtend ~0,9 KSS-punt meer.

**Het ultradiane ritme** (een cyclus van ~90 minuten overdag, Kleitman's "BRAC") zit er bewust
niet in. Het bewijs daarvoor is zwak en wisselend; de planner noemt het alleen als bandbreedte
(70-120 minuten).

### De fasen van je dag

| Fase | Hoe bepaald |
|---|---|
| slaapinertie | tot W boven -1,5 komt (~55 minuten na het wakker worden) |
| opstarten → ochtendpiek | eerste top van de voorspelde alertheid (±45 min) |
| middagdip | dal na de ochtendpiek (±45 min) |
| tweede piek | top na de dip |
| tweede adem (*wake maintenance zone*) | 3 tot 1 uur voor je **gewone** inslaaptijd (dus aan je klok gekoppeld, niet aan een geplande bedtijd): je klok houdt je dan juist wakker, en in slaap vallen lukt slecht (Strogatz 1987; Lavie 1986) |
| avond | melatonine stijgt, slaapdruk wint |

**Hoe lang nog?** Het moment waarop je KSS boven 5 komt (niet meer alert) of boven 7 (slaperig).
De **bandbreedte** komt uit dezelfde berekening met je klok σ eerder en σ later. σ is de
onzekerheid over je klokstand: 1,5 uur zonder gegevens, ongeveer 0,5 uur na enkele weken, en
groter als je ritme onregelmatig is.

## 2. Je biologische klok bij een onregelmatig ritme

Je klok volgt vooral licht, en verschuift per dag maar ongeveer 1 uur eerder of 1,5 uur later
(Eastman & Burgess 2009). De planner bootst dat na: na elke nacht schuift de geschatte klok de
helft van het verschil op, begrensd tot 1 uur eerder of 1,5 uur later. Eén late nacht verschuift
hem dus maar gedeeltelijk, en hoe onregelmatiger je slaapt, hoe breder de bandbreedte wordt.

Nachten zonder gegevens (horloge niet om) worden aangevuld met je gewoonte en tellen niet mee
voor je chronotype.

*Kanttekening:* het nauwkeurigste zou een lichtgestuurd klokmodel zijn (Kronauer/Forger). Dat
heeft echter een lichtmeting de hele dag nodig, en het daglicht van een Apple Watch is daarvoor
te grof (alleen buitenlicht, en niet als een mouw het horloge bedekt).

## 3. Chronotype

**MCTQ** (Munich ChronoType Questionnaire, Roenneberg e.a. 2003/2004), hier berekend uit je
gemeten slaap in plaats van uit een vragenlijst:

```
MSFsc = midden van je slaap op vrije dagen - (slaapduur vrije dagen - gemiddelde slaapduur) / 2
```

Een vrije dag is een dag zonder wekker. Met een gekoppelde agenda herkent de planner die zelf:
geen ochtendafspraak, ook vakanties. Zonder agenda gelden zaterdag en zondag.

Indeling: **vroeg** (voor 4:00), **intermediair** (4:00-5:00), **laat** (vanaf 5:00). Sommige
studies gebruiken die grenzen, maar het is geen vaste standaard: de grenzen hangen af van de
populatie, en MSFsc hangt sterk af van leeftijd (jongvolwassenen zijn later dan 50-plussers). Daarnaast is er een fijnere indeling in vijf groepen met extra
eigen grenzen op 3:00 en 6:00. Dat is géén officiële MEQ-score (Horne & Östberg); die krijg je
alleen met de vragenlijst.

*Niet wetenschappelijk:* indelingen als "leeuw / beer / wolf / dolfijn" (Breus) komen uit
populaire boeken en worden hier niet gebruikt.

## 4. Slaapbehoefte, slaapschuld en "readiness"

* **Slaapbehoefte**: standaard 8 uur (aanbeveling voor volwassenen: 7-9 uur). Wat je gewoonlijk
  slaapt is níet je behoefte; anders zou chronisch te kort slapen nooit zichtbaar worden. De
  planner leert je behoefte wel uit periodes met 3 of meer vrije dagen achter elkaar (vakantie):
  vanaf de derde nacht is de inhaalslaap voorbij en slaap je ongeveer wat je nodig hebt (Kitamura
  e.a. 2016). Begrensd tussen 7 en 9 uur, of zelf in te stellen. Na een paar weken met de camera en
  de reactietest laat `energieplanner dagen` ook zien na hoeveel slaap je het scherpst was.
* **Slaapschuld** is wetenschappelijk goed onderbouwd, maar het is geen bank die je uur voor uur
  terugbetaalt. Wie dagen achter elkaar te kort slaapt, gaat steeds slechter presteren
  (Van Dongen e.a. 2003; Belenky e.a. 2003), terwijl je zelf nauwelijks merkt dat je slaperiger
  wordt. Eén keer uitslapen herstelt dat niet volledig (Banks e.a. 2010; Kitamura e.a. 2016), en ook
stofwisselingseffecten blijven (Depner e.a. 2019). De
  wetenschappers die zeggen "ritme constant houden" en die van "slaapschuld bestaat" spreken
  elkaar dus niet tegen. De beste aanpak is beide: een vaste wektijd, elke nacht genoeg slaap, en
  bij een tekort een paar nachten iets eerder naar bed in plaats van lang uitslapen. Zo rekent de
  planner het ook: een gewogen tekort over de laatste 14 gemeten nachten.
* **"Readiness"-scores** van Oura, Whoop en Garmin zijn eigen mengsels van hartslagvariabiliteit,
  rusthartslag en slaap, zonder onafhankelijke validatie als maat voor alertheid. De planner
  gebruikt in plaats daarvan de voorspelde KSS (waarin je slaap van de afgelopen nachten meetelt;
  chronisch slaaptekort ondervoelt hij, net als jijzelf), de reactietest (PVT-B), en de
  gemeten KSS van de camera.

## 5. Licht en slaapadvies

| Advies | Bewijs |
|---|---|
| Vaste wektijd, ook in het weekend (max. 1 uur later) | sterk |
| Licht binnen een uur na het opstaan; daglichtlamp van 10.000 lux voor 20-30 minuten als de zon later opkomt (in Groningen in de winter rond 8:45) | sterk |
| 's Avonds licht dimmen vanaf je melatoninestart (DLMO, ~2 uur voor je gewone inslaaptijd; eerder als je vroeger naar bed moet), en geen fel licht tot je biologische ochtend | sterk (licht remt melatonine en verschuift je klok); het effect van schermen zelf is klein |
| Geen cafeïne in de laatste ~8 uur voor bedtijd (één kop koffie, ~100 mg); 12-13 uur bij ~200 mg | redelijk (Gardiner e.a. 2023, meta-analyse; Drake e.a. 2013: 400 mg 6 uur ervoor kost nog ~1 uur slaap); grote verschillen tussen mensen |
| Eerste koffie pas 90-120 minuten na het opstaan (Huberman) | zwak: het adenosine-argument is niet aangetoond |
| Avondzon / zonsondergang bekijken (Huberman) | zwak; daglicht overdag in het algemeen: redelijk |
| Dutje (optioneel): 10-20 minuten, of een volle cyclus van ~90 minuten als je bedtijd ver genoeg weg is; niet 30-60 minuten. Op je middagdip, uiterlijk 8 uur voor je bedtijd | redelijk (Brooks & Lack 2006; Lovato & Lack 2010). De bekende regel "voor 15:00" is dezelfde regel voor iemand die om 23:00 slaapt |
| Niet véél eerder naar bed dan normaal (wake maintenance zone) | sterk |
| Slaapkamer koel (~18 °C), donker, stil | redelijk |

Over **Andrew Huberman**: zijn protocollen voor licht en slaap volgen grotendeels de wetenschap
van onder anderen Czeisler, Khalsa en Eastman. Waar hij verder gaat dan het bewijs (het moment van
je eerste koffie, avondzon, NSDR), staat dat in het advies.

**Zon op en onder** wordt berekend met de zonsopkomstvergelijking voor 53,22° N, 6,57° O. Dat is
getest tegen de astronomische bibliotheek *astral*: binnen 2 minuten, wereldwijd.

Een extra lange nacht telt maar half mee tegen het tekort. Het getal is het gewogen gemiddelde
tekort per nacht × 7 ("tekort over een week").

## 6. Wekplan met je agenda

* Zonder verplichtingen is het doel je **natuurlijke wektijd**: MSFsc + de helft van je slaapbehoefte.
* Vroege verplichting: uiterlijk (begin - voorbereidingstijd) op.
* Geen agenda gekoppeld: dan gaat de planner ervan uit dat je op werkdagen opstaat zoals je gewend
  bent, en alleen op vrije dagen naar je natuurlijke tijd mag schuiven.
* De planner **plant vooruit**: maximaal een half uur per dag eerder (dat is comfortabel met
  ochtendlicht; een uur kan, maar is zwaar) en maximaal een uur per dag later.
* Bedtijd = wektijd - slaapbehoefte - tijd om in slaap te vallen (15 minuten).

## 7. Jetlag

| Situatie | Strategie | Bron |
|---|---|---|
| Minder dan 2 uur verschil | gewoon lokale tijd aanhouden | |
| Reis van 3 dagen of korter | op thuistijd blijven; thuistijden omgerekend naar lokaal | Waterhouse e.a. 2007 |
| Oostwaarts | klok vervroegen (~1 uur per dag), 1-2 dagen vooraf thuis beginnen, tenzij later schuiven (~1,5 uur per dag) minder dagen kost: dat is zo vanaf ~10 uur | Eastman & Burgess 2009; Eastman e.a. 2005 |
| Westwaarts | klok verlaten, ~1,5 uur per dag | |
| Terug naar huis | een eigen plan, de andere kant op | |

De lichttijden komen uit de fase-responscurve van licht (Khalsa e.a. 2003), vertaald naar je
wakkere uren (Eastman & Burgess 2009):
* **vervroegen**: fel licht vanaf het opstaan, 2,5 uur lang, maar niet vóór je
  temperatuurminimum (ongeveer 2 uur na het midden van je slaap); 's avonds 3 uur gedimd;
* **verlaten**: fel licht in de laatste 3,5 uur voor bedtijd; 's ochtends de eerste uren geen fel
  licht (zonnebril buiten).

Je klok verschuift pas na een dag licht. Dag 1 begint daarom op je gewone tijd, en elke volgende
dag een stap verder. Er wordt gerekend met de thuistijd zoals die bij vertrek gold; een
zomertijdwissel tijdens de reis verandert je lichaamsklok niet.

**Slapen op de bestemming** gebeurt zoveel mogelijk in de lokale nacht (Sack 2010; Eastman &
Burgess 2009): westwaarts niet vroeger dan ~anderhalf uur voor je gewone bedtijd (later opblijven
gaat makkelijk en helpt mee); oostwaarts hooguit een uur eerder dan je lichaamsklok wil. Bij elk
lichtvenster staat of je naar buiten kunt of beter een daglichtlamp gebruikt.

**Korte reis:** "ankerslaap" (Minors & Waterhouse 1981): slaap in elk geval 4 uur in je
thuis-nacht, de rest wanneer het uitkomt, en vermijd fel licht rond je biologische nacht.

**Terugreis:** een eigen plan, dat uitgaat van hoe ver je klok op de bestemming echt verschoven
is (bij een kort verblijf is dat minder dan het volle tijdsverschil).
Melatonine kan helpen, maar overleg dat met je huisarts; het staat daarom niet in het schema.

## 8. Persoonlijk maken (kalibratie)

Twee bronnen:
1. **Je eigen inschatting** (menu "Hoe slaperig voel ik me?", of `energieplanner voel 4`). De KSS
   is per definitie een zelfrapportage, dus dit is het beste ijkpunt.
2. **De camera.** Oogsignalen stijgen vooral vanaf KSS 6-7 (Ingre e.a. 2006; Åkerstedt e.a. 2010).
   Een lage camerawaarde betekent dus "geen tekenen van slaperigheid", niet "precies KSS 3". Die
   lage waarden (onder KSS 5,5, waar de camera niets ziet) tellen daarom als bovengrens, niet als
   exacte waarde. Anders zou het model ten onrechte steeds alerter worden.
   Camerametingen van één dag hangen sterk samen. Daarom telt de camera per dag hooguit zoveel als
   twee eigen inschattingen.

Elke week (vanzelf, of met `energieplanner kalibreer`) zoekt de planner welke klokverschuiving
(-3 tot +3 uur) en welke diepte van de middagdip het best passen. De schaal van de KSS leert hij
alleen uit eigen inschattingen. Voor alle vier de waarden wordt voorkennis meegewogen: een klok
wijkt meestal hooguit ~1,5 uur af, de dip ligt dicht bij de standaard, en de schaal dicht bij 1.
Zo kan ruis in een paar afgeronde scores geen rare uitkomst geven. Met weinig gegevens wordt de
correctie afgezwakt. Tip: geef je inschatting op wisselende momenten, niet alleen als je je
slaperig voelt; anders leert het model een vertekend beeld.

**Live correctie:** ziet de camera de afgelopen 30 minuten duidelijk slaperigheid (KSS ≥ 5,5) die
hoger is dan voorspeld, of heb je in de afgelopen uren zelf iets aangegeven, dan schuift de
voorspelling mee. Dat dooft geleidelijk uit (halfwaardetijd ~1,4 uur). De camera maakt de
voorspelling nooit alerter.

## 9. Reactietest (PVT-B)

De Psychomotor Vigilance Test van 3 minuten (Basner e.a. 2011) is de standaard objectieve maat
voor de gevolgen van slaaptekort. Bij chronisch te weinig slaap lopen hoe slaperig je je voelt en
hoe snel je reageert uit elkaar (Van Dongen e.a. 2003); deze test laat zien wat je zelf niet merkt.
Uitkomst: het aantal "missers" (reacties van 355 ms of trager) en valse starts. In
`energieplanner dagen` staat het per dag naast je slaap.

**De camerascore zelf** wordt geleid door PERCLOS, de best gevalideerde oogmaat (Wierwille 1994;
Dinges 1998): PERCLOS 15% betekent op zichzelf al "slaperig", 30% "zeer slaperig". Knipperduur,
geeuwen en knikken kunnen de score verder verhogen. Naar beneden kijken (toetsenbord) en een lage
beeldsnelheid (minder dan 20 beelden per seconde, bijvoorbeeld bij weinig licht) worden herkend,
zodat ze niet als slaperigheid tellen.

## Bronnen (selectie)

* Åkerstedt T, Folkard S (1997). The three-process model of alertness and its extension to performance, sleep latency, and sleep length. *Chronobiol Int* 14:115-123.
* Ingre M e.a. (2014). Validating and extending the three process model of alertness in airline operations. *PLoS ONE* 9:e108679.
* Borbély AA (1982). A two process model of sleep regulation. *Hum Neurobiol* 1:195-204.
* Roenneberg T e.a. (2004). A marker for the end of adolescence. *Curr Biol* 14:R1038.
* Van Dongen HPA e.a. (2003). The cumulative cost of additional wakefulness. *Sleep* 26:117-126.
* Depner CM e.a. (2019). Ad libitum weekend recovery sleep fails to prevent metabolic dysregulation during a repeating pattern of insufficient sleep and weekend recovery sleep. *Curr Biol* 29:957-967.
* Khalsa SBS e.a. (2003). A phase response curve to single bright light pulses in human subjects. *J Physiol* 549:945-952.
* Eastman CI, Burgess HJ (2009). How to travel the world without jet lag. *Sleep Med Clin* 4:241-255.
* Drake C e.a. (2013). Caffeine effects on sleep taken 0, 3, or 6 hours before going to bed. *J Clin Sleep Med* 9:1195-1200.
* Brooks A, Lack L (2006). A brief afternoon nap following nocturnal sleep restriction: which nap duration is most recuperative? *Sleep* 29:831-840.
* Monk TH (2005). The post-lunch dip in performance. *Clin Sports Med* 24:e15-e23.
* Strogatz SH e.a. (1987). Circadian pacemaker interferes with sleep onset at specific times each day: role in insomnia. *Am J Physiol* 253:R172-R178.
* Banks S e.a. (2010). Neurobehavioral dynamics following chronic sleep restriction: dose-response effects of one night for recovery. *Sleep* 33:1013-1026.
* Belenky G e.a. (2003). Patterns of performance degradation and restoration during sleep restriction and subsequent recovery: a sleep dose-response study. *J Sleep Res* 12:1-12.
* Kitamura S e.a. (2016). Estimating individual optimal sleep duration and potential sleep debt. *Sci Rep* 6:35812.
* Lavie P (1986). Ultrashort sleep-waking schedule. III. 'Gates' and 'forbidden zones' for sleep. *Electroencephalogr Clin Neurophysiol* 63:414-425.
* Ingre M e.a. (2006). Subjective sleepiness, simulated driving performance and blink duration: examining individual differences. *J Sleep Res* 15:47-53.
* Åkerstedt T e.a. (2010). Reaction of sleepiness indicators to partial sleep deprivation, time of day and time on task in a driving simulator – the DROWSI project. *J Sleep Res* 19:298-309.
* Wierwille WW e.a. (1994). Research on vehicle-based driver status/performance monitoring. NHTSA, DOT HS 808 247.
* Dinges DF e.a. (1998). Evaluation of techniques for ocular measurement as an index of fatigue and the basis for alertness management. NHTSA, DOT HS 808 762.
* Gardiner C e.a. (2023). The effect of caffeine on subsequent sleep: a systematic review and meta-analysis. *Sleep Med Rev* 69:101764.
* Stutz J e.a. (2019). Effects of evening exercise on sleep in healthy participants: a systematic review and meta-analysis. *Sports Med* 49:269-287.
* Lovato N, Lack L (2010). The effects of napping on cognitive functioning. *Prog Brain Res* 185:155-166.
* Waterhouse J e.a. (2007). Jet lag: trends and coping strategies. *Lancet* 369:1117-1129.
* Eastman CI e.a. (2005). Advancing circadian rhythms before eastward flight: a strategy to prevent or reduce jet lag. *Sleep* 28:33-44.
* Sack RL (2010). Jet lag. *N Engl J Med* 362:440-447.
* Minors DS, Waterhouse JM (1981). Anchor sleep as a synchronizer of rhythms on abnormal routines. *Int J Chronobiol* 7:165-188.
* Basner M, Mollicone D, Dinges DF (2011). Validity and sensitivity of a brief psychomotor vigilance test (PVT-B) to total and partial sleep deprivation. *Acta Astronaut* 69:949-959.
