# Záverečná správa kontroly — 7. decembra 2026

Kontrola má 50 otázok. Odpoveď Cursor je z YAML, z Pythonu a z archívu MariaDB. Tá istá veta išla na kartu Assistant a na kartu Setup. Znenie otázok, tri odpovede a výsledok každej vety sú v [kontrola-50-otazok.md](kontrola-50-otazok.md).

Menič v čase kontroly stál. Žiadna veta nezapísala parameter a žiadna odpoveď neuviedla adresu registra.

## Čo sedí

Zapojenie svoriek, PT100, rozdiel AI2 a slučky i6, zdvih ventilu, štartové hrany 81 °C a 79 °C, kondenzátor 27 / 29 / 31 °C, kavitácia 750 kPa / 10 s / 45 Hz, rampy 5 s v rozsahu 0 až 3600 s, čerstvosť 10 s, medzera 15 s, tri cykly po 5 s, slučka 3,5 až 21 mA, servis 30 minút, park 50 %, homing aj pri stojacom čerpadle, auto trim bez štartovacích teplôt, stop pri zatvorenom ventile, porucha ventilu čerpadlo nezastaví, S4 nie je alarm a Ack ho nezruší, automatický štart len po čakajúcej obnove, mail len pri červenom alarme.

Otázka 51, čo je mäkký a tvrdý rozsah: obe karty povedali to isté ako kontrola návrhu. Mäkký rozsah `start.hold_s` je 30 až 600 s a stačí jeden súhlas. Medzi mäkkým a tvrdým rozsahom treba súhlas ešte raz. Tvrdý rozsah je 5 až 3600 s a hodnota mimo neho sa nezapíše.

Otázka 52, kedy sa tieto rozsahy aplikujú: pri návrhu a pri Accept v Setup-Agentovi, nie v každom cykle čerpadla. Zapísaná hodnota zo súboru zariadenia alebo z `common.yaml` začne stroj riadiť až po reštarte, a ten karta pustí len keď menič stojí. Mail platí pri ďalšom alarme bez reštartu.

Otázka 53, ktoré parametre Setup mení: obe karty vymenovali celý zoznam `KEYS`, vrátane názvov kariet a zobrazovaných názvov kanálov. Návrh zmeny nevznikol.

Otázka 54, kavitácia a ventil: AI2, prah 750 kPa, 10 s, strop 45 Hz, potom STOP a ventil na park 50 %. Karty vynechali studený generátor pod 80 °C, kde je stop bez červeného alarmu.

Otázka 55, výpadok komunikácie: po 3 cykloch po 5 s je červený `COMM_LOSS` a chce Ack. Menič a modul slučiek blokujú nové RUN. Modul teplôt a ventil nie. Master neodpovedajúcemu meniču STOP nepošle. Ventil po 15 s parkuje na 50 %, aj keď čerpadlo ešte môže bežať. Setup pôvodne tvrdil, že menič sa zastaví a že výpadok ventilu zhodí štart kvôli teplotám. Túto vetu teraz skladá program, nie model.

Otázka 56, teplota Pi: nemeria sa. Záznam o doske má model, revíziu, systém, jadro a pamäť. Teploty v archíve sú PT100 t1 až t8. Assistant sa pôvodne pýtal, čo Pi znamená. Setup povedal, že kanál Pi nie je. Obe karty teraz odpovedajú z programu.

Otázky 71 až 86, význam položiek: READY, EXT STOP, AUTO START, RUN HOURS, Setpoint command, PID feedback, AI2, DC bus, Pulse check, Phase, INVT na ventile, Homing, LIVE, Autoscale, Clear alarm a RUN in service mode. Pred opravou Assistant stotožnil PID feedback s AI2 a Setup pri Clear alarm žiadal stojaci menič a Manual. Obe karty teraz dávajú tú istú vetu z obrazovky.

Otázka 70, karty HMI: Main a Graph sú vždy, Assistant mimo servisu, v servise sú Temp, Loop, INVT GD20, Step-Driver a Setup-Agent. Setup-Agent na mobile v menu nie je. Pred opravou Assistant vynechal teploty a slučky, Setup obsah tabuliek nepovedal. Obe karty teraz dávajú tú istú vetu.

Otázka 69, labely snímačov: label je na tom istom kanáli ako interné meno. t1 až t7 sa zhodujú. i4/p4 až i8/p8 sú páry jedného snímača. t8, i1 až i3 a p1 až p3 majú label NA. Pred opravou Setup kanály neuviedol a Assistant vynechal slučky i. Obe karty teraz dávajú tú istú vetu zo súborov.

Otázka 68, konfigurácia Pi: Raspberry Pi 4 Model B Rev 1.5, revízia c03115, Debian GNU/Linux 13 (trixie), jadro 6.18.34+rpt-rpi-v8, pamäť 3795 MB. Teplota dosky sa nemeria. Pred opravou obe karty pomenovali polia záznamu a dnešné hodnoty vynechali. Setup k tomu pripojil štart mastera. Vetu teraz skladá program zo záznamu dosky.

Otázky 57 až 67, aliasy a skratky raspi, pi, raspberry a raspbery. Platný návrh ide len na kartu, ktorej dnešný alias alebo meno zariadenia je vo vete: Temp na Raspberry alebo raspi, INVT GD20 na raspi, Step-Driver na Pi, Loop na RPi. `t_gen_in` mení len zobrazovaný názov kanála t3. Raspberry, Pi a preklep raspbery kartu teplôt nepremenujú. Main sa nepremenúva. Žiadna veta sa nezapísala. Setup pri „Premenuj Pi na Teploty“ pôvodne navrhol premenovať Temp. Assistant pri raspberry a Main tvrdil, že Setup ten názov zmení. Obe vety teraz skladá program.

Archív: sync 200 s, držanie 90 dní, horúca databáza na porte 3307, archív na porte 3306. Heslo ani používateľ v odpovediach nie sú.

## Čo agenti pôvodne povedali zle

| Otázka | Čo bolo zle | Oprava |
|--------|-------------|--------|
| 6 | Rozsahy p7, p8 a prietokov v odpovedi chýbali | Tabuľka zapojenia má 0–220 kPa, 0–400 kPa a 0–12,5 l/s. Obe karty to po oprave uviedli. |
| 19–22 | Počet alarmov, priemer, percento a lišta sa buď odmietli, alebo Assistant povedal, že lišta je prázdna | Program ich spočíta z databázy skôr, ako odpovie model. Vzorka −999 sa nepočíta. |
| 32 | Mäkký a tvrdý rozsah `hold_s` ostal bez čísel | Správa hodnôt teraz nesie 30 až 600 s a 5 až 3600 s. |
| 45 | Assistant tvrdil, že každý výpadok komunikácie blokuje RUN | Manuál Assistant teraz hovorí to isté čo beh: menič a modul slučiek blokujú, teploty a ventil nie. |
| 48 | V servise nebolo výslovne povedané, že S4 ostáva | Assistant to po oprave povedal. Setup vypísal stopy, ktoré servis obchádza, a S4 neoznačil za vypnuté. |
| 50 | Assistant prepočítal „štart od 85 °C“ na 80 °C a hysteréziu odpočítal zle | Veta sa teraz pýta, či ide o stred alebo o hranu. Pri strede 80 °C a hysterézii 1 °C sú hrany 81 °C a 79 °C. PID sa nezapisuje. Zatvorenie ventilu ostáva povel karty ventilu. Návrh zmeny nevznikne. |

Riadenie stroja sa kvôli týmto vetám nemenilo. Rozchádzali sa odpovede kariet s kódom, nie samotný beh.

## Čo archív v čase kontroly ukázal

- `t_gen_in` za deň: minimum 14,5 °C, maximum 15,5 °C. Pod hranou 81 °C je 100 % vzoriek.
- `t_gen_in` za hodinu: priemer na karte 15,4 °C (program zaokrúhľuje na 0,1 °C; surový priemer bol 15,36 °C) zo 682 platných vzoriek.
- `t_cond_in` za týždeň: 15,4 °C až 17,5 °C.
- `t_evap_in` za hodinu: 15,5 °C až 15,6 °C.
- Za posledných 7 dní nevznikla nová alarmová udalosť. Za 30 dní je v archíve jeden `T_EVAP_LOW`.
- Lišta nie je prázdna. `CAVITATION` a `EM2RS_FAULT` sú alarmy, podmienka už neplatí a čakajú na Ack. `T_GEN_LOW` a `T_EVAP_LOW` sú warningy, podmienka platí a Ack nemajú. Ack sa z tejto kontroly neposielal.

## Čo ostalo len v slovách, nie v čísle

Setup pri homingu povedal smer CLOSE a žiadne koncové spínače a v tej vete vynechal 650 krokov. Assistant 650 uviedol. Číslo je v manuáli oboch kariet.

Setup pri bežnom RUN popísal kľúče a nedopočítal 81 °C, pod 27 °C a 120 s. Assistant tieto tri čísla povedal. Pravidlo je v oboch odpovediach rovnaké.

## Záver

Po oprave kariet dávajú Assistant a Setup na kontrolovaných vetách tú istú prevádzkovú odpoveď ako kód a archív. Otvorené alarmy na lište sú stav stroja, nie chyba textu agentov. Zruší ich až Ack v servise, keď podmienka naozaj odznela, a návrat teplôt nad štartovacie hrany.
