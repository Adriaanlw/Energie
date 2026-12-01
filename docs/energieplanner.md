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
   tussen 13:00 en 16:00 en een tweede piek in de vroege avond (Monk 2005). Een kleine
   12-uursgolf (amplitude 1,0, ongeveer 0,3-0,6 KSS-punt) geeft precies dat patroon. Hoe diep de
   dip is, verschilt per persoon; de kalibratie kiest 0,5, 1,0 of 1,5. Uitzetten kan met
   `energieplanner instellen --middagdip uit`.
   *Bewijs: redelijk dat de dip bestaat; de grootte is individueel.*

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
| wake maintenance zone | 3 tot 1 uur voor je bedtijd: je klok houdt je dan juist wakker, en in slaap vallen lukt slecht (Strogatz 1987; Lavie 1986) |
| avond | melatonine stijgt, slaapdruk wint |

**Hoe lang nog?** Het moment waarop je KSS boven 5 komt (niet meer alert) of boven 7 (slaperig).
De **bandbreedte** komt uit dezelfde berekening met je klok σ eerder en σ later. σ is de
onzekerheid over je klokstand: 1,25 uur zonder gegevens, ongeveer 0,5 uur na enkele weken, en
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

Indeling: **vroeg** (voor 4:00), **intermediair** (4:00-5:00), **laat** (vanaf 5:00). Die grenzen
worden in onderzoek vaak gebruikt. Daarnaast is er een fijnere indeling in vijf groepen met extra
eigen grenzen op 3:00 en 6:00. Dat is géén officiële MEQ-score (Horne & Östberg); die krijg je
alleen met de vragenlijst.

*Niet wetenschappelijk:* indelingen als "leeuw / beer / wolf / dolfijn" (Breus) komen uit
populaire boeken en worden hier niet gebruikt.

## 4. Slaapbehoefte, slaapschuld en "readiness"

* **Slaapbehoefte**: het gemiddelde op vrije dagen (minimaal 4 vrije nachten), begrensd tussen
  6,5 en 9,5 uur, of zelf ingesteld. Na een paar weken met de camera laat
  `energieplanner dagen` ook zien na hoeveel slaap je de volgende dag het alertst was.
* **Slaapschuld** is wetenschappelijk goed onderbouwd, maar het is geen bank die je uur voor uur
  terugbetaalt. Wie dagen achter elkaar te kort slaapt, gaat steeds slechter presteren
  (Van Dongen e.a. 2003; Belenky e.a. 2003), terwijl je zelf nauwelijks merkt dat je slaperiger
  wordt. Eén keer uitslapen herstelt dat niet volledig (Banks e.a. 2010; Depner e.a. 2019). De
  wetenschappers die zeggen "ritme constant houden" en die van "slaapschuld bestaat" spreken
  elkaar dus niet tegen. De beste aanpak is beide: een vaste wektijd, elke nacht genoeg slaap, en
  bij een tekort een paar nachten iets eerder naar bed in plaats van lang uitslapen. Zo rekent de
  planner het ook: een gewogen tekort over de laatste 14 gemeten nachten.
* **"Readiness"-scores** van Oura, Whoop en Garmin zijn eigen mengsels van hartslagvariabiliteit,
  rusthartslag en slaap, zonder onafhankelijke validatie als maat voor alertheid. De planner
  gebruikt in plaats daarvan de voorspelde KSS, waarin je slaapgeschiedenis al zit, plus de
  gemeten KSS van de camera.

## 5. Licht en slaapadvies

| Advies | Bewijs |
|---|---|
| Vaste wektijd, ook in het weekend (max. 1 uur later) | sterk |
| Licht binnen een uur na het opstaan; daglichtlamp van 10.000 lux voor 20-30 minuten als de zon later opkomt (in Groningen in de winter rond 8:45) | sterk |
| 's Avonds licht dimmen vanaf ~2,5 uur voor bedtijd (DLMO) en geen fel licht tussen 23:00 en 04:00 | sterk (licht remt melatonine en verschuift je klok); het effect van schermen zelf is klein |
| Geen cafeïne in de laatste 8 uur voor bedtijd | sterk (Drake e.a. 2013: 6 uur ervoor kost nog ~1 uur slaap) |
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

## 6. Wekplan met je agenda

* Zonder verplichtingen is het doel je **natuurlijke wektijd**: MSFsc + de helft van je slaapbehoefte.
* Vroege verplichting: uiterlijk (begin - voorbereidingstijd) op.
* De planner **plant vooruit**: maximaal een half uur per dag eerder (dat is comfortabel met
  ochtendlicht; een uur kan, maar is zwaar) en maximaal een uur per dag later.
* Bedtijd = wektijd - slaapbehoefte - tijd om in slaap te vallen (15 minuten).

## 7. Jetlag

| Situatie | Strategie | Bron |
|---|---|---|
| Minder dan 2 uur verschil | gewoon lokale tijd aanhouden | |
| Reis van 3 dagen of korter | op thuistijd blijven; thuistijden omgerekend naar lokaal | Waterhouse e.a. 2007 |
| Oostwaarts tot 8 uur | klok vervroegen, ~1 uur per dag, 1-2 dagen vooraf thuis beginnen | Eastman & Burgess 2009; Eastman e.a. 2005 |
| Oostwaarts 9 uur of meer | klok verlaten (de andere kant op) | Eastman & Burgess |
| Westwaarts | klok verlaten, ~1,5 uur per dag | |

De licht-vensters komen uit de fase-responscurve van licht (Khalsa e.a. 2003). Je
temperatuurminimum ligt ongeveer 2,5 uur voor je gewone wektijd. Om te vervroegen zoek je licht in
de 3 uur daarna en vermijd je licht in de 4 uur ervoor. Om te verlaten is het precies andersom.
Melatonine kan helpen, maar overleg dat met je huisarts; het staat daarom niet in het schema.

## 8. Kalibratie met de camera

De monitor schrijft elke 10 seconden een geschatte KSS weg (omgerekend uit PERCLOS,
knipperduur, geeuwen enz.). `energieplanner kalibreer` zoekt welke klokverschuiving (-3 tot +3
uur), welke diepte van de middagdip en welke schaal het best bij jouw metingen passen. Met
weinig gegevens wordt de correctie afgezwakt; pas vanaf ongeveer 40 uur meting telt hij volledig.
Daarnaast is er een **live correctie**: ben je het afgelopen half uur duidelijk slaperiger of
alerter dan voorspeld (0,5 KSS of meer), dan schuift de voorspelling mee. Dat effect dooft uit
binnen een paar uur.

*Eerlijk:* de omrekening van camerascore naar KSS is een eigen schatting, gebaseerd op het
bekende verband tussen PERCLOS en KSS, maar niet op jou gevalideerd. De kalibratie leert daarom
ook een schaal en verschuiving, en de uitkomst blijft "je KSS zoals de camera hem ziet".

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
