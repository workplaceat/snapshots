# Wetterseiten: Auswertungen

Womit die Regeln der Wetterseiten begründet sind. Die Regeln selbst stehen in `CLAUDE.md`, Abschnitt „Wetterseiten“; diese Datei
braucht nur, wer eine davon ändern oder neu nachrechnen will.

- Pfeile heißen „vorher → nachher“, also ohne und mit der Regel. „Gesichert“ heißt: Auch wenn man die Tage zufällig neu zieht, bleibt
  es in 95 % der Fälle ein Gewinn.
- „Wien“ sind vier Stationen (Innere Stadt, Hohe Warte und zwei weitere), „Österreich“ bis zu 41.
- „Falscher Tag“ heißt: Regen angesagt und es blieb trocken, oder umgekehrt.

**Berichtigt am 31.12.2026:** In allen Auswertungen für November und Dezember 2026 war der Regen von MET Norway eine Stunde zu früh
eingesetzt (siehe „Alte Vorhersagen“). Die Zahlen hier sind neu gerechnet. Die Regeln bleiben, der Gewinn der Mehrheit beim Regen ist
für heute kleiner als bis dahin angegeben. Der Code der Seiten und die Zahlen für alle früheren Monate waren nicht betroffen.

## Alte Vorhersagen: woher, und worauf zu achten ist

- Jeder Lauf der Modelle seit 1.11.2026 liegt im offenen Archiv von Open-Meteo
  (`https://openmeteo.s3.amazonaws.com/data_run/<modell>/…/<variable>.om`, CC BY 4.0, Python-Paket `omfiles`):
  `geosphere_claef_austria` ist das Modell der GeoSphere, `ecmwf_ifs` das hinter MET Norway (auf 1 % Bewölkung gleich),
  `dwd_icon_eu_native` und `dwd_icon_d2_native` sind zwei des DWD. Nur für Auswertungen, keine Quelle der Seiten.
- **Zeitachse:** Der Niederschlag von `ecmwf_ifs` beginnt dort eine Stunde nach dem Beginn des Laufs, also mit der ersten Stunde, für die
  es eine Menge gibt (72 Werte). Alle anderen Größen und Modelle beginnen mit dem Lauf selbst. Wer das übersieht, vergleicht den Regen
  um eine Stunde verschoben. Vor jeder Auswertung gegen `wetter-archiv/` prüfen: Dort steht, was MET Norway wirklich sagte.
- Mengen sind dort auf 0,1 mm gerundet, aus 0,05 wird also „nass“: Bei der GeoSphere zählt deshalb ihr Symbol.
- Aneinandergereihte neueste Läufe gibt es dort unter `data/` auch für frühere Jahre: ICON-D2 und ICON-EU ab Mai 2023, `ecmwf_ifs` ab
  2017, die GeoSphere nur vom 21.3. bis 5.11.2026 (noch ihr altes Modell AROME). Hier stimmt die Zeitachse aller Größen überein.
- Alte Vorhersagen des DWD stehen bei Meteostat (Hinweis des Nutzers, 30.12.2026; CC BY 4.0): In
  `https://data.meteostat.net/hourly/<Jahr>/11034.csv.gz` ist jeder Wert mit Quelle `dwd_mosmix` aus MOSMIX, vom Lauf um 9 Uhr UTC für
  die nächsten 24 Stunden (Temperatur und Wetter seit 2020, Sonnenschein und Bewölkung seit August 2022, die Menge erst seit Juli
  2025; „tmax“ ist dort nur der höchste Stundenwert, nicht `TX`). Vorsicht bei anderen Stationen: Dort stehen zum Teil Meldungen von
  Menschen darin.
- Vom Nowcast gibt es kein Archiv außer unserem.

## Welche Station zum Hauptbahnhof passt

Ein Jahr lang (Oktober 2025 bis September 2026) mit der Analyse der GeoSphere für den Hauptbahnhof verglichen: Die Temperatur der
Inneren Stadt lag im Mittel 0,5 °C daneben, mehr als 1 °C in 2 % der Stunden; die der Hohen Warte 0,9 °C (nachts 1,2) und 31 %. Auch
Feuchte, Wind, Regen und Sonnenschein passen in der Inneren Stadt besser, beide zu mischen bringt nichts.

Kleine Unterschiede zwischen den Quellen sagen trotzdem nichts: Die GeoSphere sagt für den Hauptbahnhof vorher, gemessen wird 1,6 km
weiter. Am 29.12.2026 um 20 Uhr war es am Hauptbahnhof laut Analyse der GeoSphere rund 0,3 °C kühler.

## Temperatur

- **DWD über sieben Jahre** (2020 bis 2026, Innere Stadt, jede Stunde, 1 bis 24 Stunden voraus): in jedem Jahr im Mittel 0,60 bis
  0,69 °C daneben (Winter 0,6, Sommer 0,7), nie einseitig zu warm oder zu kalt, mehr als 2 °C in 3 bis 5 % der Stunden. Die GeoSphere
  lag dort im November und Dezember 2026 1,3 °C daneben (meist zu kalt), MET Norway 1,8 °C.
- **Direkt verglichen** am 29. und 30.12.2026, mit Läufen, die mindestens 4 Stunden alt waren: Innere Stadt GeoSphere 1,6 °C, DWD
  0,4 °C, der DWD in allen 26 Stunden näher; 39 Stationen in Österreich 2,0 und 1,2 °C, an 34 davon der DWD besser. Für die späteren
  Tage gibt es noch keine Zahlen.
- Vermutlicher Grund: MOSMIX ist eine statistisch nachbearbeitete Vorhersage für genau diese Station, GeoSphere und MET Norway liefern
  den Wert einer Rasterzelle ihres Modells.
- **Eine Mischung lohnt sich nicht:** Der DWD zur Hälfte, GeoSphere und MET Norway zu je einem Viertel wären in Wien höchstens 0,07 °C
  genauer, und das nur, wenn man deren Fehler laufend herausrechnet. Ohne das lag diese Mischung vom 27. bis 30.12.2026 in der Inneren
  Stadt für die Stunden 7 bis 24 um 0,76 °C daneben, der DWD allein um 0,50 °C. Am Abend des 30.12. allein war sie besser: Es wurde
  schneller kühl als vorhergesagt, der DWD lag um 1 bis 2 °C zu hoch, die GeoSphere um 2 bis 3 °C zu tief.

### Höchst- und Tiefstwert des Tages (`TX`, `TN`)

- Aus den Stundenwerten allein stand der Höchstwert im Mittel 0,8 °C zu tief auf den Seiten (2176 Tage seit 2020, Innere Stadt;
  Dezember 0,4, Juli 1,2), der Tiefstwert 0,4 °C zu hoch.
- Alte `TX` hebt niemand auf, geprüft ist es deshalb nur Ende Dezember 2026. Fehler vorher → nachher: 100 Stationen in Mitteleuropa Max
  1,05 → 0,72 °C (einseitig −0,85 → −0,08), Min 1,06 → 0,95; 27 Orte mit 15 bis 35 °C Max 0,67 → 0,55; 40 Stationen in Österreich
  (drei Tage, echter Code) Max 1,37 → 1,17 (einseitig −0,82 → +0,14), Min 1,05 → 0,91. In der Inneren Stadt allein stand es beim Max
  an diesen drei Tagen unentschieden: 0,4 °C zu tief, mit `TX` 0,2 zu hoch.
- `TX` lag dort für Jänner im Mittel 0,6 °C über den Stundenwerten, gefehlt haben im Jänner seit 2020 im Mittel 0,5. Im südlichen
  Afrika, wo gerade Sommer ist, sind es 1,3 °C: etwa so viel, wie in Wien im Sommer fehlt.
- Ein fester Zuschlag je Jahreszeit brächte in der Inneren Stadt 0,94 → 0,63 °C (Max) und 0,53 → 0,45 (Min). An den 100 Stationen war
  `TX` mindestens so gut wie der beste feste Zuschlag, also zählt `TX`. Ende Jänner nachsehen, ob er etwas zu hoch liegt (Archiv,
  „tage“).

### Übergang vom Messwert zur Vorhersage (75 %)

- Bestimmt an den Vorhersagen des DWD von 2020 bis 2025 (Innere Stadt): In jedem Jahr und jeder Jahreszeit war ein Wert zwischen 66 und
  76 % am besten, ebenso 2023 bis 2025 an 18 Stationen in Österreich und mit den zwölf Läufen vom 27. bis 30.12.2026.
- Mittlerer Fehler nach einer, drei und sechs Stunden: ohne Abgleich 0,63, 0,63 und 0,59 °C, mit ihm 0,41, 0,59 und 0,58 °C. Davor
  galten 85 % (0,41, 0,61 und 0,61 °C), bestimmt an drei Tagen und als Mittelweg für die GeoSphere, die gleichmäßiger danebenliegt.
- Warum der Nowcast hier nicht zählt: Er kennt zwar den Messwert, fällt aber binnen einer Viertelstunde zum Modell der GeoSphere zurück
  und bringt dessen Fehler mit. An denselben Stationen am 29.12.2026 abends, 60 bis 90 Minuten voraus (117 Vergleiche, noch mit 85 %):
  Vorhersage der GeoSphere ohne ihn 0,75 °C, mit einem Viertel seines Unterschieds 0,94, mit der Hälfte 1,23; DWD 0,45, 0,58 und 0,82.
  Das war nur ein Abend.

## Wind: das Mittel aus GeoSphere und DWD

Gerechnet am 1.1.2027, Innere Stadt, Zehn-Minuten-Mittel zur vollen Stunde in km/h. Klammern: im Mittel zu viel (+) oder zu wenig (−).

- **DWD über fünf Jahre** (2022 bis 2026, jede Stunde, 1 bis 24 Stunden voraus): in jedem Jahr im Mittel 2,8 bis 3,0 km/h daneben,
  kaum einseitig (−0,3 bis +0,5). Gemessen wurden im Mittel 12 km/h.
- **November und Dezember 2026**, 58 Tage, mit den Läufen, die jeweils schon da waren, Blick um :10 und :40 wie bei den Seiten:

| | GeoSphere | DWD | MET Norway | Mittel GeoSphere und DWD | dazu ab Messwert (so auf der Seite) |
| --- | --- | --- | --- | --- | --- |
| 1. Stunde | 3,3 (+0,7) | 3,1 (+0,2) | 4,3 (+2,6) | 2,9 (+0,5) | 2,4 (+0,2) |
| 2. und 3. Stunde | 3,4 (+0,7) | 3,2 (+0,2) | 4,5 (+2,6) | 3,0 (+0,4) | 2,9 (+0,4) |
| 4. bis 12. Stunde | 3,7 (+0,8) | 3,4 (+0,2) | 4,6 (+2,7) | 3,3 (+0,5) | 3,2 (+0,5) |

- Gegen die GeoSphere allein ist der Gewinn in allen drei Zeilen gesichert, gegen den DWD allein nur in der ersten Stunde.
- **Dass ein Mittel besser ist als der DWD allein**, zeigen die früheren Jahre. Alte Läufe der GeoSphere gibt es dafür nicht, an ihrer
  Stelle steht ICON-D2 (ebenfalls ein feines Modell für die Region): Mai 2023 bis Dezember 2026, 23.700 Stunden, DWD allein → Mittel
  2,86 → 2,62 (gesichert), in jedem Jahr (2,93 → 2,74, 2,95 → 2,66, 2,75 → 2,50, 2,77 → 2,59) und jeder Jahreszeit (Winter 2,93 → 2,59,
  Frühling 2,91 → 2,68, Sommer 2,87 → 2,65, Herbst 2,79 → 2,57).
- **MET Norway bleibt draußen:** Er sagt zu viel Wind voraus. In den ersten drei Tagen des eigenen Archivs (30.12. bis 1.1.) waren es 3,6
  bis 4,3 km/h zu viel, das Mittel aller drei war dort schlechter als das aus GeoSphere und DWD (3,2 bis 3,5 statt 2,8 bis 3,2).
  Vorsicht beim Nachrechnen: Seine Angaben liegen ein Drittel über `ecmwf_ifs` bei Open-Meteo, in der Tabelle ist das eingerechnet
  (Faktor 1,32, bei der GeoSphere 1,09). Mit den Werten von dort sähe das Mittel aller drei am besten aus.
- **Auch der Nowcast zählt nicht:** In denselben drei Tagen lag er in den ersten drei Stunden 5,8 km/h daneben, die GeoSphere 3,0.
- **Übergang vom Messwert (40 %):** mit dem DWD in jedem Jahr von 2022 bis 2026 bestimmt, am besten waren für die erste Stunde 30 bis
  40 %, für die zweite und dritte 40 bis 50 %. Erste Stunde 2,8 bis 3,1 → 2,3 bis 2,5, ab der vierten kein Unterschied mehr.
- Starker Wind wird unterschätzt: In den Stunden mit mindestens 30 km/h (380 seit 2023) lagen DWD und ICON-D2 im Mittel 8 bis 9 km/h
  zu tief.
- Das eigene Archiv reicht dafür noch nicht weit genug zurück. Mit ihm nachrechnen, sobald ein paar Monate beisammen sind
  (`vergleiche_wetter.py`, „Wind“).

## UV-Index: klarer Himmel von MET Norway, Wolken aus der Sonnenstrahlung

Gerechnet am 1.1.2027 für Wien, 2023 bis 2026, jede volle Stunde mit Tageslicht (15.845).

- **Woran gemessen?** Offene UV-Messwerte für Wien gibt es nicht. Als Maßstab dient der UV-Index, der sich aus der gemessenen
  Sonnenstrahlung der Station Innere Stadt (zehn Minuten vor und nach der vollen Stunde) und dem Wert bei klarem Himmel ergibt. Er sagt
  also, wie gut eine Vorhersage die Wolken trifft, nicht, ob der Wert bei klarem Himmel stimmt. Unabhängig davon geprüft: Die
  Satellitendaten der NASA (CERES) laufen damit eng mit (Korrelation 0,95), und mit der Hohen Warte statt der Inneren Stadt kommt in 85 %
  der Stunden im Sommerhalbjahr dieselbe Zahl heraus.
- **Der Wert bei klarem Himmel** (`ultraviolet_index_clear_sky` von MET Norway) ist praktisch der von Copernicus (CAMS): an 18 Orten
  weltweit, 514 Stunden, 0,5 % Unterschied in der Summe. Der DWD sagte vom 1. bis 3.1.2027 an 61 wolkenlosen Punkten im Mittel 1,6 %
  mehr, die NASA nennt für Wien 13 % weniger.
- **Ergebnis:** Abweichung im Mittel, in Klammern die Stunden, in denen dieselbe ganze Zahl dasteht:

| | nur klarer Himmel | Copernicus mit Wolken (wie Open-Meteo) | unsere Rechnung |
| --- | --- | --- | --- |
| alle Stunden | 0,55 (62 %) | 0,28 (75 %) | 0,24 (78 %) |
| April bis September 2023 | 0,79 (56 %) | 0,37 (70 %) | 0,32 (72 %) |
| April bis September 2024 | 0,71 (56 %) | 0,36 (70 %) | 0,31 (74 %) |
| April bis September 2025 | 0,69 (59 %) | 0,37 (69 %) | 0,33 (71 %) |
| April bis September 2026 | 0,60 (64 %) | 0,36 (71 %) | 0,30 (75 %) |
| Winter | 0,25 (66 %) | 0,12 (83 %) | 0,10 (87 %) |
| Frühling | 0,63 (59 %) | 0,30 (73 %) | 0,27 (75 %) |
| Sommer | 0,72 (59 %) | 0,41 (69 %) | 0,35 (72 %) |
| Herbst | 0,41 (66 %) | 0,20 (79 %) | 0,16 (83 %) |
| Stunden mit mindestens 3 | 0,58 (61 %) | 0,48 (62 %) | 0,39 (65 %) |

- Der Gewinn gegen Copernicus ist in jeder Zeile gesichert. Um zwei oder mehr daneben lagen 2 statt 4 % der Stunden (ohne Wolken 11 %).
- **Stellvertreter:** Die Strahlung von GeoSphere und DWD (MOSMIX) hebt für diese Jahre niemand auf. In der Tabelle steht dafür das Mittel
  aus der Strahlung des ECMWF und dem Sonnenschein, den MOSMIX damals wirklich vorhergesagt hat. Einzeln, April bis September 2026: ICON-D2
  0,29, ECMWF 0,31, MOSMIX (Sonnenschein) 0,33, das frühere Modell der GeoSphere 0,35, Copernicus 0,36. Im November und Dezember 2026:
  das heutige Modell der GeoSphere 0,11, ICON-D2 0,09, ihr Mittel 0,09, Copernicus 0,11. Mit dem eigenen Archiv nachrechnen, sobald der
  Sommer darin steht (`vergleiche_wetter.py`, „UV-Index“).
- **Copernicus beimischen** bringt fast nichts: mit 20 oder 30 % 0,237 statt 0,241, im Sommerhalbjahr 2026 gar nichts.
- **Die Stunde davor und danach** zu mitteln ist besser als nur die davor, für die die Strahlung genannt wird (ICON-D2, April bis
  September 2026: 0,315 → 0,29).
- **„Jetzt“ nach der gemessenen Strahlung:** In der halben Stunde, in der die Seite so steht, lag der Wert von April bis September 0,39
  daneben, die Vorhersage 0,47. Beide gemischt (70 zu 30) wären es 0,37; der Einfachheit halber zählt nur die Messung.
- **Übergang zur Vorhersage (50 %):** Am besten waren 40 bis 60 %. Nach einer Stunde 0,34 → 0,28, nach zwei 0,36 → 0,34, nach drei 0,38
  → 0,37, danach kaum noch ein Unterschied.
- **Strahlung bei klarem Himmel** (`KLAR`, `STEILHEIT`): an den gleichmäßig wolkenlosen Stunden von 2022 bis 2026 bestimmt, 4.800 Werte
  der Inneren Stadt und 6.500 der Hohen Warte. Im Mittel auf 1 % genau, bei Sonnenhöhen unter 20° kommt in der Inneren Stadt bis zu 6 %
  mehr an.
- **Wolken:** Staiger u. a. 2008 ([Gleichungen 2 und 4](https://acp.copernicus.org/articles/8/2493/2008/)); danach rechnet auch der
  [DWD](https://kunden.dwd.de/uvi/data/UV_forecast.pdf). Offen gibt es dort nur den Höchstwert des Tages als Raster.
- Alle Vorhersagen in der Tabelle sind die jeweils neuesten Läufe, also nur wenige Stunden alt. Für die nächsten acht Stunden
  (bis 02.01.2027 zwölf) passt das.

## Regen: die Mehrheit aus drei Wetterdiensten

Mit den echten Vorhersagen des DWD, GeoSphere allein → Mehrheit. Nov/Dez mit allen Läufen von GeoSphere und MET Norway, Blick um 7 Uhr
auf heute und morgen; davor mit dem jeweils neuesten Lauf (im Herbst 2025 ICON-D2 an Stelle der GeoSphere).

| | Okt–Dez 2025 | Apr/Mai 2026 | Juni–Aug | Sep/Okt | Nov/Dez heute | Nov/Dez morgen |
| --- | --- | --- | --- | --- | --- | --- |
| Wien: Tage falsch (%) | 20 → 14 | 9 → 6 | 17 → 11 | 10 → 7 | 18,4 → 13,7 | 17,9 → 10,1 |
| Österreich: Tage falsch (%) | 14 → 12 | 15 → 8 | 18 → 13 | 11 → 7 | 14,6 → 11,2 | 13,2 → 10,5 |
| Wien: Tagesmenge daneben (mm) | 0,44 → 0,31 | 0,47 → 0,35 | 1,42 → 0,79 | 0,93 → 0,53 | 0,61 → 0,56 | 0,90 → 0,75 |
| Österreich: Tagesmenge daneben (mm) | 0,41 → 0,35 | 0,88 → 0,65 | 1,65 → 1,19 | 0,76 → 0,53 | 0,80 → 0,66 | 1,16 → 0,96 |
| Wien: gezeigte Menge zur gemessenen (%) | 131 → 107 | 136 → 78 | 161 → 81 | 203 → 125 | 87 → 78 | 106 → 91 |
| Österreich: gezeigte zur gemessenen (%) | 110 → 94 | 121 → 81 | 118 → 81 | 118 → 100 | 97 → 93 | 102 → 93 |

- In Österreich ist der Gewinn in jeder Spalte gesichert. In Wien ist er es im Nov/Dez für morgen, für heute nicht (4,7 Punkte, möglich
  sind 13 weniger bis 3 mehr). Dafür fehlen in Österreich etwas mehr Tage ab 1 mm (2 bis 8 → 4 bis 10 % davon).
- Gegen nur zwei Stimmen (GeoSphere und MET Norway, PR 65) sind es in Österreich im Nov/Dez für morgen 1,7 Punkte weniger falsche Tage
  (gesichert), für heute 0,7 (nicht gesichert). In Wien gibt es keinen gesicherten Unterschied: heute 2,4 Punkte mehr, morgen 0,5
  weniger.
- Alte Vorhersagen des DWD gibt es nur bis 24 Stunden voraus, hier ist er also frischer als in Wirklichkeit. Mit seinem Modell ICON-EU,
  so alt wie um 7 Uhr, kam aber dasselbe heraus (höchstens ein Punkt Unterschied).
- **Grenze 0,15 mm** (`EINIG_AB`): Falsche Tage im Nov/Dez mit 0,10, 0,15, 0,20 und 0,25: Österreich heute 12,4, 11,2, 11,2, 11,6,
  morgen 10,6, 10,5, 11,6, 12,7; Wien heute 13,7, 13,7, 12,3, 11,8, morgen 12,6, 10,1, 8,2, 8,2. In Wien wäre etwas mehr also besser
  gewesen, über mehrere Jahre bestätigt sich das nicht (nächster Punkt).
- **Gegenprobe über dreieinhalb Jahre** (Mai 2023 bis November 2026; Frage des Nutzers, 30.12.2026: „Ist es sinnvoll auch die letzten vier
  Jahre gegenrechnen zu lassen, um die optimale Regel zu finden?“), mit ICON-D2 an Stelle der GeoSphere, deren Vorhersagen erst ab März
  2026 vorliegen. Falsche Tage 2023, 2024, 2025, 2026: Wien 7,8, 9,2, 8,7, 7,1 % (beste einzelne Quelle 10,8, 11,7, 13,3, 10,1),
  Österreich 9,3, 10,3, 9,0, 7,9 % (10,4, 11,9, 11,2, 10,6). 0,15 mm ist in Österreich in jedem Jahr die beste Grenze, in Wien höchstens
  einen halben Punkt daneben; andere Gewichte oder „allein ab 1 mm“ ändern kaum etwas.
- **Ein lernendes Verfahren ist nicht besser** (drei Vorhersagen samt Nachbarstunden, an anderen Jahren trainiert): mit ICON-D2 in
  Österreich 9,1 → 8,7 % falsche Tage, in Wien kein gesicherter Unterschied. Auf die echten Vorhersagen der GeoSphere angewandt war es
  schlechter (Wien 8,1 → mindestens 9,2 %), an ihnen selbst trainiert nicht gesichert besser.
- **Gewitter stimmen mit ab** (vorher galt ein Gewitter der GeoSphere immer): Juni bis August an allen Stationen 14,9 → 13,4 % falsche
  Tage (gesichert), Tagesmenge 1,32 → 1,19 mm daneben, dafür fehlen 8,0 → 9,6 % der Tage ab 1 mm; in Wien 12,6 → 10,9 % und 1,01 → 0,79
  mm. Im Frühling und Herbst macht es kaum einen Unterschied. Gewitter selbst (fünf Stationen mit Beobachtern, April bis Oktober 2026):
  an 34 statt 40 von 89 Gewittertagen angesagt, umsonst an 39 statt 56 Tagen.
- Verworfen: ein Spielraum von ein bis drei Stunden, in denen die anderen den Regen sehen dürfen (kein Unterschied), und die vorigen
  Läufe der GeoSphere mitteln (kaum besser).
- Idee für Ende Jänner: MOSMIX nennt auch eine Regenwahrscheinlichkeit (`R101`). Sie war an drei Tagen etwas besser als die Menge. Sie
  steht seit 30.12.2026 im Archiv („regenchance“), damit sich das nachrechnen lässt.

### Wenn die GeoSphere ausfällt

Dann führt der DWD, und ihr letzter Lauf aus der Ablage stimmt mit. Falsche Tage im Nov/Dez 2026 in %, DWD allein → mit den anderen:

| Letzter Lauf der GeoSphere | Wien heute | Wien morgen | Österreich heute | Österreich morgen |
| --- | --- | --- | --- | --- |
| 6 Stunden älter als sonst | 13,9 → 11,5 | 15,5 → 9,7 | 13,4 → 11,1 | 11,7 → 10,9 |
| 12 Stunden älter | 13,9 → 12,0 | 15,5 → 13,0 | 13,4 → 11,3 | 11,7 → 11,3 |
| 18 Stunden älter | 13,9 → 11,5 | reicht nicht so weit | 13,4 → 10,6 | reicht nicht so weit |

Die Mengen treffen dann immer besser (Wien heute 0,74 → 0,52 bis 0,58 mm daneben).

### Warum der DWD keine Tage nach übermorgen liefert

Den Regen je Stunde (`RR1c`) nennt er nur für die nächsten Tage brauchbar. Weiter voraus steht dort meist 0, obwohl er für denselben Tag
insgesamt Regen ansagt (`RRdc`). Zwölf Läufe vom 27. bis 30.12.2026, 41 Stationen, Anteil der Tage ab 1 mm, an denen alle Stunden 0
nennen:

| morgen | übermorgen | in 3 Tagen | in 4 Tagen | in 5 Tagen | in 6 Tagen | in 7 Tagen |
| --- | --- | --- | --- | --- | --- | --- |
| 0 % | 11 % | 27 % | 46 % | 48 % | 51 % | 82 % |

- Auch die Mehrheit hilft dann nicht, denn MET Norway steht allein da: Von den Tagen, für die es mindestens 1 mm ansagt, blieben in
  denselben Läufen morgen 5 % trocken, übermorgen 12, in 3 Tagen 50 und in 4 Tagen 60.
- Für übermorgen lohnt sich die Mehrheit noch. Mit ICON-EU an Stelle des DWD waren im Nov/Dez 14,3 % (Wien) und 13,4 % (Österreich) der
  Tage falsch, mit den Blöcken von MET Norway allein 19,2 und 15,5 % (in Österreich gesichert). Die Grenze liegt deshalb zwischen
  übermorgen und dem Tag danach (`modell.TAGE_AUS_STUNDEN`), dort hören auch die Stundenwerte von MET Norway auf.
- So stand es vom 29. bis 31.12.2026 bei einem Ausfall falsch auf den Seiten. Mit den Daten vom 30.12., 23:46 Uhr: Samstag, 2.1.,
  „Bedeckt, 0 mm“ statt „Regen, 5,1 mm“.

## Wolken: bei Tag zählt der Sonnenschein

Mit dem echten Code, Innere Stadt, vorher → nachher. „Falsch“: Das Symbol zeigt Sonne bei unter 10 % gemessenem Sonnenschein oder keine
bei über 70 % (beim ganzen Tag unter 15 und über 60 %). Der DWD mit echten Vorhersagen, GeoSphere und MET Norway wie beim Regen.

| Falsche Symbole in % | Nov/Dez 2026 | Nov–Feb | März–Mai | Juni–Aug | Sep/Okt |
| --- | --- | --- | --- | --- | --- |
| 1 bis 3 Stunden voraus | 4,4 → 4,0 | 4,2 → 3,4 | 3,7 → 3,5 | 5,5 → 4,8 | 6,8 → 5,0 |
| 4 bis 6 Stunden voraus | 8,5 → 6,3 | 7,7 → 5,1 | 8,1 → 6,0 | 9,3 → 6,6 | 11,4 → 5,7 |
| 7 bis 9 Stunden voraus | 10,6 → 7,5 | 7,5 → 4,9 | 8,7 → 6,1 | 10,0 → 6,6 | 11,3 → 5,0 |
| trockener Tag, aus den Stunden (13 Stationen) | | 7,9 → 5,5 | 5,7 → 2,1 | 0,5 → 0,2 | 6,4 → 1,9 |
| trockener Tag von MET Norway (alle Stationen) | 25,0 → 24,2 | 14,9 → 14,1 | 7,4 → 3,6 | 2,1 → 0,4 | 12,2 → 6,1 |

- Die erste Spalte mit allen echten Läufen und ihrem Verzug (Tage von MET Norway 3 bis 4 Tage voraus). In den Jahreszeiten daneben ist
  der Gewinn ab der vierten Stunde überall gesichert; mit den Messwerten der Hohen Warte und von Schwechat kam dasselbe heraus. Am
  meisten bringt es von März bis Oktober; im Winter ist der Gewinn klein, und über alle Stationen in Österreich waren im November und
  Dezember 2026 etwa so viele Symbole falsch wie vorher.
- Gegenprobe von Mai 2023 bis November 2026 (trockene helle Stunden, alle Quellen gleich frisch), falsche Symbole vorher → nachher:
  Innere Stadt 2023 16,6 → 5,2 %, 2024 20,1 → 6,3, 2025 12,1 → 4,5, 2026 12,3 → 4,4; 23 Stationen 15,1 → 6,0, besser in jeder
  Jahreszeit jedes Jahres. Andere Grenzen, Gewichte oder geglättete Stunden bringen mit den echten Vorhersagen der GeoSphere keinen
  gesicherten Gewinn.
- Verworfen: die Gesamtbewölkung nur anders einteilen (selbst mit den besten Grenzen je Jahreszeit von März bis Oktober 8 bis 10 statt 5
  bis 6 % falsche Symbole), beim Tagessymbol der Mittelwert statt des Medians (nicht besser).

## „Jetzt“ und die nächsten Stunden

Mit dem echten Code, alle halben Stunden, in % der Fälle, vorher → nachher. Verglichen mit dem, was die Station danach maß („Jetzt“: die
nächste halbe Stunde). „Widerspricht“ heißt: Das Symbol zeigt Sonne bei unter 10 % Sonnenschein oder keine bei über 70 %.

| | Nov/Dez 2026 | Nov–Jän | Feb–Apr | Mai–Juli | Aug–Okt |
| --- | --- | --- | --- | --- | --- |
| „Jetzt“: Regen falsch | 5,6 → 3,1 | 3,4 → 2,6 | 5,3 → 3,0 | 4,7 → 2,5 | 4,7 → 3,0 |
| „Jetzt“: Symbol widerspricht der Sonne | 8,3 → 1,7 | 9,4 → 3,2 | 14,4 → 3,4 | 17,2 → 3,1 | 15,3 → 3,6 |

- Die erste Spalte mit allen echten Läufen, die Jahreszeiten (Oktober 2025 bis September 2026) mit ICON-D2, ICON-EU und ECMWF an Stelle
  unserer drei Vorhersagen. Jeder Gewinn ist gesichert; in Schwechat kam mit den dortigen Messwerten dasselbe heraus (Nov/Dez 2026).
- Auch den nächsten sechs Stunden hilft die Beobachtung: Das Symbol widersprach der Sonne danach in 6 bis 9 statt 7 bis 17 % der Fälle.
  Der Nowcast fehlt überall, weil es davon kein Archiv gibt.
- **`ABKLINGEN` in `himmel.py` (0,7):** bis 30.12.2026 0,8. Seit bei Tag der Sonnenschein zählt, ist die Vorhersage besser, und die
  Beobachtung darf schneller verblassen: Über ein Jahr sind 0,65 bis 0,75 an allen drei Wiener Stationen gleich gut, 0,8 und mehr
  schlechter. Mit den echten Läufen vom November und Dezember 2026 machen 0,7 bis 0,8 keinen Unterschied.
- Verworfen: Mittel des Sonnenscheins über 20, 30 oder 60 Minuten (in jeder Jahreszeit schlechter), eine Regel für gemeldeten Nebel (15
  Fälle, nach zwei Stunden nur noch ein Viertel davon), Regen an Nachbarstationen und gemessener Regen für die Stunden danach (hilft
  kaum).

## Weitere Quellen

- **ICON-D2 als vierte Stimme** (30.12.2026). Regen im Nov/Dez 2026 mit den echten Läufen, falsche Tage ohne → mit: Österreich heute
  11,2 → 10,2 % (gesichert), morgen 10,5 → 10,4 %; Wien heute 13,7 → 11,3 %, morgen 10,1 → 9,7 % (beides nicht gesichert). Wolken in der
  Inneren Stadt kein Unterschied, Österreich 13,0 → 12,2 % (nicht gesichert). Von März bis November, alle gleich frisch, wären es in Wien
  8,1 → 6,4 % falsche Tage, in Österreich 10,2 → 9,0 % (gesichert): Es sieht Schauer besser.
- **Ensemble der GeoSphere** (`ensemble-v2-1h-1km`, 30.12.2026): Die Temperatur lag an diesem Tag nicht näher als die von `nwp-v2`. Als
  vierte Stimme beim Regen brachte ein Ersatz dafür (der Median ihrer vier vorigen Läufe, zwei Monate) fast nichts: Trefferquote der
  Regenstunden (ETS) in Wien 0,63 → 0,63 heute und 0,55 → 0,54 morgen, in Österreich 0,57 → 0,57 und 0,51 → 0,51. Mit dem echten
  Ensemble ist der Regen noch nicht verglichen: Abrufbar sind nur die letzten vier Läufe, und an dem Tag regnete es nirgends.
- **Messwerte für den Vergleich** kommen aus dem Klimadatensatz der GeoSphere (`klima-v2-10min`, seit 1994), nicht aus dem der aktuellen
  Werte (`tawes-v1-10min`): Der reicht nur drei Monate zurück, und falsche Regenmengen bleiben dort stehen (von Oktober bis Dezember 2026
  waren 58 von 13.202 Werten anders, um bis zu 4,9 mm in zehn Minuten).
