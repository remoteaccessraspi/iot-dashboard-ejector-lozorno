# Ejector Control – HMI Design System

## Zadanie pre Cursor
Implementuj jednotný vizuálny štýl existujúceho HMI. Najprv identifikuj frontend, šablóny, CSS, JS, existujúce komponenty a testy. Nevytváraj nový backend ani nový framework. Pred úpravou zaznamenaj git status, existujúce zmeny používateľa neprepisuj. Pracuj lokálne, bez sudo, nasadenia či reštartu služieb bez samostatného schválenia.

## Stav implementácie
Téma je nasadená na všetkých kartách vrátane Step-Driver a Setup-Agent (`body.hmi-theme`, v servise aj `hmi-service`). Kód je v `static/css/style.css`, `static/img/wave.svg` a `static/js/nav.js`. Obrázky `references/*` a `assets/theme.css` z tohto zadania nie sú v repozitári; sú iba v lokálnom `docs/HMI_Design_Cursor.zip`, ktorý sa necommituje. Odkazy na ne nižšie preto v repozitári nefungujú.

Odchýlky od pôvodného zadania, ktoré si vyžiadal zákazník:
- Navigácia je ľavý bočný panel, nie horná lišta. Otvára sa úchytkou na ľavom okraji (dotyk alebo klik) alebo dotykom myši na ľavý okraj obrazovky. Zatvorí ho ťuk mimo panela, Escape (fokus sa vráti na úchytku) alebo odchod myši z panela. Poradie a oprávnenia odkazov sa nezmenili.
- Stavový riadok (Auto refresh, Last update, DB) je vľavo hore a Close service a Alt+F4 sú vpravo v tom istom riadku. Indikátor Connected sa nezobrazuje na žiadnej karte. Na Main je na jeho mieste teplota a záťaž CPU Pi (`CPU 48.0 °C USE 5 %`; žltá od 70 °C alebo 75 %, červená od 80 °C alebo 90 %).
- Servisný režim je oranžová čiara pod stavovým riadkom. Rámy kariet ostávajú tyrkysové.
- Slider v Test-Plans sa nepridal.
- Stránka sa zmestí do šírky 1024 px kiosku (1009 px bez posuvníka); skrolovať smie len výška.

## 1. Vizuálny štandard
Primárna referencia: ![Test-Plans – schválená intenzita](references/test-plans.png)

Tmavý námornícky podklad, tyrkysové akcenty, stredné tieňovanie medzi pôvodnými silným a slabým návrhom. Použi `assets/theme.css` ako východisko a `assets/wave.svg` ako lokálny dekoratívny podklad. Ide o implementačné návrhy, nie presný pixelový export. CSS prispôsob existujúcemu DOM; neprepisuj existujúce funkčné selektory bez kontroly.

| Prvok | Špecifikácia |
|---|---|
| Pozadie | #061923, jemný radiálny gradient #103346 |
| Panel | #0d2b3c → #071e2b, rám 1 px #24627c |
| Akcent | #36c5ed, aktívna navigácia jemne svieti |
| Text | #edf5fa, sekundárny #a9c2d0 |
| Rámiky | 12 px radius panel, 9 px tlačidlo, 8 px alarm |
| Tieň | 0 5px 16px #0004 + modrý glow 12 px pri opacity .12 |
| Vlnky | statické SVG, iba hlavičky a vybrané KPI, nikdy cez text/graf |
| Typografia | system-ui, bežný text 14–16 px, hodnoty 28–48 px, tabular nums |
| Medzery | 8/12/16/24 px, tlačidlá min. 44 px |

Žiadne blikajúce efekty, animované pozadia, externé fonty, CDN ani veľké bitmapové pozadia. Ikony lokálne SVG alebo existujúca knižnica, jednotný obrys 1.8–2 px. Nav: dom, teplomer, slučka, menič, motor, banka, agent, graf, vypínač. Vlnky sú dekorácia, nie dáta. Zachovaj kontrast textu aspoň 4.5:1 a viditeľný focus.

## 2. Spoločná štruktúra
Navigácia sa zobrazuje v bočnom paneli (pozri Stav implementácie). Používateľská navigácia: Main, Assistant, Graph. Servisná: Main, Temp, Loop, INVT GD20, Step-Driver, Thermal, Test-Plans, Setup-Agent, Graph, Close service. Zachovaj pôvodné poradie a oprávnenia. Alt+F4 oznam a existujúci stav DB, refresh a časy zobrazuj iba podľa skutočných dát. Servisný režim označ oranžovo. Zelená = potvrdený normálny stav alebo dostupná akcia; červená = STOP akcia alebo existujúci kritický stav; žltá = warning; sivá = neaktívne. Stav STOP nie je tlačidlo STOP. Disabled musí byť funkčne aj vizuálne zachovaný. Alarm nesmie dostať možnosť zatvorenia, ak ju pôvodne nemal.

## 3. Karty
### Main – user
![Main](references/main.png)
Originál: [screenshot](references/original-1.webp). Dve rovnocenné teplotné KPI, pod nimi stavové indikátory a RUN/Service. RUN pri NOT READY sivé a neaktívne. Žiadne nové settings ani Close service v user režime. Zachovaj text blokovania a warning.

Panel THERMAL POWER (len Main v service mode, v user režime sa nezobrazuje a `/api/latest` mu `power` nevracia; mockup `docs/main_thermal_power_proposal.png`): štyri dlaždice Cooling power, Condenser power, Generator power (kW, 1 desatinné miesto) a EER thermal (2 desatinné miesta), medzi teplotnými KPI a stavovými indikátormi. Hodnoty sú len informatívny odhad z `/api/latest` → `power` (`iot_core/thermal_power.py`), bez alarmov, limitov a riadiacich akcií, bez nových tabuliek a stĺpcov v DB. Vzorce (voda, cp 4,2 kJ/kg/K, 1 kg/l): Q0 = 4,2·F_evap·(t_evap_in − t_evap_out), Qk = 4,2·F_cond·(t_cond_out − t_cond_in), Qgen = 4,2·F_gen·(t_gen_in − t_gen_out), EER = Q0/Qgen, energy_balance = Qk − Q0 − Qgen (kW, 1 desatinné miesto; nie je dlaždica, ale len informácia v hlavičke panelu vedľa nadpisu THERMAL POWER; zobrazí sa len keď sú platné všetky tri výkony, inak „-“ a dôvod v tooltipe). F_gen je manuálna hodnota `thermal_power.generator_flow_ls` v `config/common.yaml` (2,6 l/s). Ak hodnota nie je platná, zobrazí sa „-“ a krátky dôvod (no data, stale data, no flow ≤ 0,05 l/s, ΔT ≤ 0, drive stopped, generator power too low pod 5 kW). Generator power a EER sa počítajú len pri bežiacom GD20. F_gen sa dá zmeniť v Setup-Agente (kľúč `thermal.generator_flow_ls`, mäkký rozsah 1–4 l/s, tvrdý 0,1–10 l/s); platí hneď bez reštartu, lebo sa súbor `config/common.yaml` číta znova po každej zmene (`thermal_power.with_live_settings`). Ostatné hodnoty `thermal_power` vyžadujú reštart HMI.

Karta Thermal Performance (`/thermal`, len service mode, v menu medzi Step-Driver a Test-Plans; mimo servisu presmerovanie na Main; mockup `docs/hmi_thermal_performance_proposal.png`): hmi-frame s titulkom a vlnkou, pilulka GD20 RUN/STOP/?, poznámka „estimate · Fgen = … l/s manual“ a výber okna 10 min / 30 min / 1 h / 12 h / 24 h (pamätá sa v `sessionStorage` `hmi_thermal_win`). Štyri dlaždice hmi-panel 2×2 (Cooling power modrá, Condenser power červená, Generator power oranžová, EER thermal zelená): hodnota, sparkline a popis „Calculated value“ alebo „Estimated · Manual flow“, vpravo ΔT a prietok. Riadok „Energy balance deviation“ v kW a % z (Q0 + Qgen), neutrálna farba (bez alarmových farieb). Neplatná hodnota = „-“, dôvod a šedý graf poslednej platnej histórie; chýbajúca vzorka alebo pauza dlhšia ako `gap_s` je diera v čiare, nikdy nula ani interpolácia. Pod 720 px sa dlaždice skladajú pod seba; Thermal dock sa tu nezobrazuje. Len na čítanie. Živé hodnoty: `/api/latest` → `power` (každých `REFRESH_MS`); história: `GET /api/thermal/history?minutes=1..1440` (len service, inak 401), každých 30 s (okná 12 h a 24 h každých 60 s), len keď je karta viditeľná. História sa dopočíta rovnakou funkciou `thermal_power.compute` zo záznamov `temperature` + `conversion_table` (p4, p5 prietoky) a stavu meniča z `invt_gd20.status_code`; len SELECT, bez novej tabuľky a stĺpca, živá DB drží 24 h, max. 360 bodov: pri dlhších oknách sa vzorky zlúčia do rovnako dlhých časových úsekov (pri 24 h zhruba 4 min) a v úseku sa spriemerujú len platné hodnoty, úsek bez platnej hodnoty je diera (krátky chod sa tak nestratí a nič sa nedopočítava). Pod grafmi je začiatok okna (pri 12 h a 24 h aj s dátumom) a „now“; osamotená hodnota sa ukáže ako bodka. Odpoveď sa drží v pamäti 5 s (okná nad 1 h 30 s); 24 h trvá na tomto HW okolo 3 s, preto sa obnovuje raz za minútu. Upozornenie: F_gen je ručná hodnota, história Qgen, EER a bilancie preto vždy používa aktuálne nastavený F_gen (označenie „Estimated“); zmena F_gen sa nezaznamenáva. Kód: `templates/thermal.html`, `static/js/thermal.js`, `iot_core/thermal_power.py` (`series`, `drive_flags`), `app.py`, `static/css/style.css`.

Thermal dock (len service mode, na všetkých kartách okrem Main, Test-Plans a Thermal; mockup `docs/hmi_thermal_dock_proposal.png`): pripnutý pás pri dolnom okraji so stavmi HIDDEN (predvolený; na pravom okraji je len úchytka), STRIP (jeden riadok Q0, Qk, Qgen, EER, balance) a EXPANDED (4 dlaždice s 10-minútovým trendom a energy balance). Ťuk na úchytku otvorí pás, `▲` rozbalí, `▼` zbalí, `✕` alebo Esc skryje (Esc má prednosť pred bočným menu a nereaguje vo vstupných poliach). Stránka dostane dolný okraj rovný nameranej výške docku (+ 12 px; záloha 72 px / 248 px), pri "-" sa jednotka nezobrazuje, takže dock nič neprekrýva a spodné riadky sa dosiahnu skrolovaním; z-index je pod alarmovým pruhom a bočným menu. Len na čítanie, bez vstupov a ovládania. Zdroj: `/api/latest` → `power`, každých 5 s a len keď je dock viditeľný (skrytý dock nič nenačítava). Stav a história (max. 10 min, 150 vzoriek, medzery bez interpolácie) sú v `sessionStorage`; zmaže ich Close service aj hlavička mimo servisu (odhlásenie, vypršanie), takže po novom vstupe do servisu je dock opäť skrytý. Kód: `templates/header.html`, `static/js/thermal_dock.js`, `static/css/style.css`.

### Main – service
![Service](references/service-main.png)
[Originál](references/original-4.webp). Zachovaj RUN in service mode, existujúci STOP podľa stavu, text „Service run ignores automatic stops. Use STOP to end it.“ Nepridávaj ďalšiu možnosť obídenia blokád. Oranžový servisný panel je iba vizuálne označenie. Nepridávaj text o blokovaní štartu, ak v tomto režime nie je pôvodne prítomný.

### Assistant
![Assistant](references/assistant.png)
[Originál](references/original-2.webp). Ľavý panel 76–80 %, Usage 20–24 % (min 220 px na desktope). Zachovaj miesto pre odpoveď a históriu, ak existujú. Usage 0/100 je príklad, progress vypočítaj z reálneho limitu. Enter/Shift+Enter a Send bez zmien. Advisory only: žiadne zápisy YAML, reštarty, Modbus príkazy ani zmeny parametrov.

### Graph
![Graph](references/graph.png)
[Originál](references/original-3.webp). Kompaktné horné skupiny Temp, Loop, INVT GD20, Range; zachovaj všetky checkboxy, Load, LIVE, Autoscale a pôvodné intervaly. Graf cez celú šírku, jemná mriežka, horizontálne časové popisy podľa priestoru. Krivky 1.5–2 px, bez glow ovplyvňujúceho čitateľnosť. Žiadne umelé dáta, zmena časovej osi, interpolácie či rozsahov. Text LIVE preber presne z originálu, nie z obrázka.

### Temp
![Temp](references/temp.png)
[Originál](references/original-5.webp). Tri skupiny: Evaporator (t_evap_in, t_evap_out, t_control), Generator (t_gen_in, t_gen_out), Condenser (t_cond_in, t_cond_out). Zachovaj PT100 a Last DB write. Žiadne nové Min/Max/Avg. Zvýrazni t_cond_in iba podľa existujúceho warning stavu; červené zvýraznenie t_gen_in na obrázku je nesprávne.

### Loop
![Loop](references/loop.png)
[Originál](references/original-6.webp). Read-only: päť riadkov condenser_flow, evaporator_flow, p_gen_prim, p_evap_prim, p_cond_prim. Dva zarovnané stĺpce Currents a Converted, prípadne spoločná tabuľka Signal | Current | Converted | Range. Zachovaj jednotky, rozsahy a chýbajúce hodnoty ako v origináli. Nepridávaj RUN, STOP, OFF, prepínače rozsahu ani konverzné akcie z mockupu. Zachovaj 4–20 mA a Last DB write.

### INVT GD20
[Originál](references/original-7.webp). Samostatný správny mockup nie je k dispozícii. Použi dvojstĺpcový vzor Test-Plans: Drive Control 35 %, Live Information 65 %. Vľavo ONLINE/STOP/NO FAULT, Setpoint kPa, SET, RUN in service mode, STOP. Vpravo všetkých deväť pôvodných veličín: Setpoint, Setpoint command, PID feedback, p_gen_prim_from_frq, Frequency, Set frequency, Current, Output voltage, DC bus. Zachovaj jednotky, servisné upozornenie a warning. Neprepájaj nové akcie ani nemeň PID.

### Test-Plans
[Originál](references/original-test-plans.webp). 36 % Settings / 34 % System Information / 30 % Energy (mockup `docs/hmi_test_plans_3col_proposal.png`; pod 720 px sa stĺpce skladajú pod seba). Stĺpec Energy je rovnaký pre všetky plány (Pump test, Valve test aj budúce): Cooling power, Condenser power, Generator power, EER thermal, Energy balance a pilulka GD20 RUN/STOP, len živé hodnoty z `/api/latest` → `power` (rovnaké volanie, ktoré karta už robí; bez nového pollingu a bez zmeny DB), informatívne, bez alarmov a ovládania; pri neplatnej hodnote „-“ a dôvod. Thermal dock sa na tejto karte nezobrazuje. Plan, Confirm, End test, RUN, STOP, vstup 0–100 %, mínus, plus, SET. Voliteľný slider iba upravuje návrh hodnoty a nikdy neposiela príkaz sám. Ak nie je možné bezpečne použiť existujúci handler, slider vynechaj. Pravý panel Actual position, Set position, State a kruhový ukazovateľ viazaný na existujúcu hodnotu. Neoznačuj odhadovanú polohu za nezávislé meranie. Obrázok ventilu je ilustračný, nenahrádza skutočný typ zariadenia; uprednostni jednoduchú SVG ikonu alebo existujúci asset.

### Step-Driver a Setup-Agent
Bez screenshotov: najprv inventarizuj existujúce polia a akcie. Použi rovnaké komponenty a dvojstĺpcový vzor nastavenia/informácie, pokiaľ je vhodný. Zachovaj všetky existujúce potvrdenia, oprávnenia, limity a bezpečnostné podmienky. Nevymýšľaj nové funkcie.

Karta návrhu Setup-Agenta má okrem tabuľky zmien kľúčov aj riadok akcie (`proposal.actions`) a oranžové upozornenie (`proposal.warnings`, trieda `setup-warn`). Upozornenie sa zobrazí pri zmene `thermal.generator_flow_ls` (história Thermal sa prepočíta celá) a pri vynulovaní RUN HOURS. Akcia RUN HOURS (`iot_core/setup/actions.py`, `POST /api/setup/action`) nastaví `run_seconds` na 0 v RAM databáze aj na karte SD, ide len pri stojacom meniči, vždy chce dvakrát Accept a zapíše sa do `var/setup-changes.jsonl` so starou hodnotou. Revert pripočíta starú hodnotu späť a ide len raz. Bez nových tabuliek a stĺpcov.

## 4. Hranice zmien
Povolené: CSS, lokálne SVG, vizuálne HTML šablóny, prezentačné komponenty a testy vzhľadu. Zakázané: zmeny API, Modbus registrov, DB, konfigurácie, PID, bezpečnostných limitov, autentifikácie, režimov, polling intervalov, servisných príkazov a handlerov. Ak treba funkčnú zmenu, zastav danú časť a vyžiadaj schválenie. Mockupy nie sú zdrojom prevádzkových hodnôt ani logiky. Všetky hodnoty musia zostať dynamické.

## 5. Postup a akceptácia
1. Inventarizuj karty, identifikátory a event handlery; vytvor mapu pôvodných a nových komponentov.
2. Implementuj spoločnú tému, navigáciu, panel, tlačidlo, status, warning, KPI a dátový riadok.
3. Migruj postupne Main user/service, Assistant, Graph, Temp, Loop, GD20, Test-Plans, Step-Driver, Setup-Agent.
4. Testuj offline na mock dátach alebo existujúcom testovacom prostredí; žiadne reálne RUN/SET/STOP príkazy počas vizuálnych testov.
5. Over rozlíšenia 1366×768, 1280×720 a 1920×1080; pri menšej šírke zalom panely, bez orezania textu. Na slabom HW žiadne náročné filtre a animácie. Over, že refresh nespôsobuje blikanie ani stratu focusu.
6. Porovnaj počet polí, akcií, disabled stavy, oprávnenia, alarmy, jednotky a dátové väzby pred/po. Otestuj regresiu existujúcich handlerov a API kontraktov bez fyzického zariadenia.
7. Vytvor screenshoty všetkých kariet a `report_hmi_design.md`: zmenené súbory, testy a výsledky, odchýlky, riziká, rollback postup. Ak niečo nebolo testované, označ NOT TESTED. Nasadenie až po schválení.

## 6. Priorita podkladov
Originálny screenshot a existujúci funkčný kód majú prednosť pred generovaným mockupom. Mockupy určujú výhradne estetiku. `assets/theme.css` a `assets/wave.svg` sú štartovacie implementačné podklady; nie sú otestované v cieľovom HMI. Presné farby a pomery sú návrhové rozhodnutia, ktoré možno doladiť po vizuálnom teste.
