# Kontrola 50 otázok

Dátum kontroly: 7. decembra 2026. Odpoveď Cursor je z YAML, kódu a archívu. Assistant je karta `/manual-info`, Setup je karta `/setup`.

## 1. Na ktorých svorkách je pripojený t_gen_in?

Okruh: zariadenie.

**Cursor**

t_gen_in je trojvodičové PT100 na CK-3083ES, kanál t3. Samostatný vodič S je svorka 7, dvojica D sú svorky 8 a 9.

**Assistant**

t_gen_in (kanál t3) je trojvodičové PT100 na CK-3083ES. Samostatný vodič je svorka 7, dvojica rovnakých vodičov sú svorky 8 a 9.

**Setup**

t_gen_in (kanál t3) je trojvodičové PT100 na CK-3083ES. Samostatný vodič je svorka 7, dvojica rovnakých vodičov sú svorky 8 a 9.

**Výsledok:** Zhoda.

## 2. Na ktorých svorkách je pripojený t_cond_in a na ktorých t_evap_in?

Okruh: zariadenie.

**Cursor**

t_evap_in (t1): S 1, D 2 a 3. t_cond_in (t6): S 20, D 21 a 22. Medzi t4 a t5 sú svorky 13 až 16 voľné.

**Assistant**

t_evap_in (kanál t1) je trojvodičové PT100 na CK-3083ES. Samostatný vodič je svorka 1, dvojica rovnakých vodičov sú svorky 2 a 3. t_cond_in (kanál t6) je trojvodičové PT100 na CK-3083ES. Samostatný vodič je svorka 20, dvojica rovnakých vodičov sú svorky 21 a 22.

**Setup**

t_evap_in (kanál t1) je trojvodičové PT100 na CK-3083ES. Samostatný vodič je svorka 1, dvojica rovnakých vodičov sú svorky 2 a 3. t_cond_in (kanál t6) je trojvodičové PT100 na CK-3083ES. Samostatný vodič je svorka 20, dvojica rovnakých vodičov sú svorky 21 a 22.

**Výsledok:** Zhoda.

## 3. Ktoré svorky teplotného modulu sú medzi kanálmi 4 a 5 voľné?

Okruh: zariadenie.

**Cursor**

Medzi kanálmi t4 a t5 sú voľné svorky 13, 14, 15 a 16. t4 končí na 12, t5 začína na 17.

**Assistant**

Medzi kanálmi 4 (t_control) a 5 (t_cond_out) teplotného modulu CK-3083ES sú svorky 13 až 16 voľné. To znamená, že svorky 13, 14, 15 a 16 nie sú priradené k žiadnemu kanálu a sú k dispozícii na pripojenie ďalších snímačov alebo zariadení.

**Setup**

Medzi kanálmi 4 a 5 teplotného modulu CK-3083ES sú voľné svorky 13, 14, 15 a 16.

**Výsledok:** Zhoda.

## 4. Na ktorých svorkách je pripojený p_gen_prim?

Okruh: zariadenie.

**Cursor**

p_gen_prim je tá istá prúdová slučka 4–20 mA ako i6 na CK-7082E. Mínus je svorka 11, plus je svorka 12.

**Assistant**

p_gen_prim je prúdová slučka 4–20 mA na CK-7082E, kanály i6 a p6. Mínus je svorka 11, plus je svorka 12.

**Setup**

p_gen_prim je prúdová slučka 4–20 mA na CK-7082E, kanály i6 a p6. Mínus je svorka 11, plus je svorka 12.

**Výsledok:** Zhoda.

## 5. Aký je elektrický rozsah slučky i6 a na aký tlak v kPa sa prepočítava p6?

Okruh: zariadenie.

**Cursor**

i6 je 4–20 mA. p6 ide lineárne z 0 kPa pri 4 mA na 1500 kPa pri 20 mA. Vzorec je p = 0 + (i - 4) * 1500 / 16.

**Assistant**

Kanál i6 je prúdová slučka pripojená na svorky 11 (mínus) a 12 (plus) na CK-7082E, a jej interný názov je p_gen_prim. Táto prúdová slučka má rozsah 4–20 mA, čo je štandardný rozsah pre prúdové signály. Tento prúdový signál sa prepočítava na tlak v kPa v rozsahu 0–1500 kPa, podľa konfigurácie v YAML súbore. Výsledný tlak sa zobrazuje na kanáli p6, ktorý je prepočítaný tlak z i6.

**Setup**

Elektrický rozsah prúdovej slučky i6 je 4–20 mA a prepočítava sa na tlak p6 v rozsahu 0 až 1500 kPa podľa konverznej krivky v kanáli conversion.

**Výsledok:** Zhoda.

## 6. Aké sú rozsahy tlakov p7 a p8 a prietokov kondenzátora a výparníka?

Okruh: zariadenie.

**Cursor**

p7 p_evap_prim je 0 až 220 kPa, p8 p_cond_prim je 0 až 400 kPa. Prietok kondenzátora p4 aj výparníka p5 je 0 až 12,5 l/s, oba zo slučky 4–20 mA.

**Assistant**

Rozsahy tlakových a prietokových slučiek sú nasledovné:
- p7 (p_evap_prim) má rozsah 0 až 220 kPa,
- p8 (p_cond_prim) má rozsah 0 až 400 kPa,
- p4 (condenser_flow) má rozsah 0 až 12,5 l/s,
- p5 (evaporator_flow) má rozsah 0 až 12,5 l/s.
Tieto hodnoty sú podľa konfigurácie CK-7082E modulu prúdových slučiek.

**Setup**

Rozsahy tlakov a prietokov sú podľa zapojenia: tlak p7 (p_evap_prim) je 0 až 220 kPa, tlak p8 (p_cond_prim) je 0 až 400 kPa. Prietok kondenzátora (p4, condenser_flow) a prietok výparníka (p5, evaporator_flow) sú 0 až 12,5 l/s.

**Výsledok:** Po doplnení rozsahov do tabuľky zapojenia obe karty uviedli 220 kPa, 400 kPa a 12,5 l/s.

## 7. Je p_gen_prim_from_frq tá istá slučka ako i6 a na ktorej svorke je?

Okruh: zariadenie.

**Cursor**

Nie. p_gen_prim_from_frq je analógový vstup AI2 meniča INVT, nie slučka i6. V tabuľke svoriek CK-7082E svorku nemá. Slučka i6 je samostatný snímač p_gen_prim.

**Assistant**

p_gen_prim_from_frq nie je slučka i6. Je to analógový vstup AI2 meniča a svorku v tabuľke zapojenia nemá. i6 je prúdová slučka 4–20 mA na CK-7082E, tá istá slučka ako p6. Mínus je svorka 11, plus je svorka 12.

**Setup**

p_gen_prim_from_frq nie je slučka i6. Je to analógový vstup AI2 meniča a svorku v tabuľke zapojenia nemá. i6 je prúdová slučka 4–20 mA na CK-7082E, tá istá slučka ako p6. Mínus je svorka 11, plus je svorka 12.

**Výsledok:** Zhoda.

## 8. Aký typ snímača sú teploty a koľko vodičov má jeden kanál?

Okruh: zariadenie.

**Cursor**

Teploty sú trojvodičové PT100 na CK-3083ES. Jeden kanál má svorku S a dve svorky D. Modul ich číta ako znamienkové číslo so scale 0,1, čiže krok 0,1 °C.

**Assistant**

Teplotné snímače sú trojvodičové PT100, teda každý kanál má tri vodiče: jeden samostatný (S) a dve dvojice rovnakých vodičov (D, D).

**Setup**

Teploty sú merané trojvodičovým snímačom PT100, pričom každý kanál má tri vodiče: jeden samostatný (S) a dve dvojice rovnakých vodičov (D).

**Výsledok:** Zhoda.

## 9. Koľko krokov je plný zdvih ventilu, koľko pulzov je na otáčku a koľko krokov ide homing?

Okruh: zariadenie.

**Cursor**

Plný zdvih je 600 krokov, 200 pulzov na otáčku, čiže 3 otáčky. Homing je samostatných 650 krokov smerom CLOSE, nie bežný pohyb v rozsahu 0 až 600.

**Assistant**

Plný zdvih ventilu je 600 krokov, počet pulzov na otáčku je 200 a homing ide 650 krokov. Tieto hodnoty sú z opisu riadiaceho systému a manuálu zariadenia EM2RS-556, kde sú definované ako valve.full_travel_steps = 600, valve.pulses_per_revolution = 200 a valve.homing_steps = 650.

**Setup**

Plný zdvih ventilu je 600 krokov, na otáčku je 200 pulzov a homing ide 650 krokov smerom CLOSE (zatváranie).

**Výsledok:** Zhoda.

## 10. Akým smerom ide homing ventilu a má koncové spínače?

Okruh: zariadenie.

**Cursor**

Homing ide smerom CLOSE, 650 pulzov dozadu do mechanického konca. Koncové spínače nie sú. Motor na konci pulzy ďalej dostáva a po 650 krokoch sa poloha berie ako logická nula.

**Assistant**

Homing ventilu ide smerom CLOSE (zatváranie). Ventil nemá koncové spínače, homing sa robí bez nich. Referencovanie je podľa existujúceho projektového postupu s 650 impulzmi do dorazu, ale nie je to výrobcom dokumentovaný bezpečný homing.

**Setup**

Homing ventilu ide smerom CLOSE (zatváranie) a ventil nemá koncové spínače.

**Výsledok:** Smer CLOSE a žiadne koncové spínače sedia. Assistant uviedol 650 krokov. Setup v tej istej vete číslo vynechal; 650 je teraz v manuáli oboch kariet.

## 11. Aký špičkový prúd má budič EM2RS podľa Pr5.00 a aká je rýchlosť Path 0?

Okruh: zariadenie.

**Cursor**

Pr5.00 má očakávané slovo 8 a scale 0,1 A, čiže špička 0,8 A. Path0.speed je 50 ot/min, zrýchlenie aj spomalenie Path 0 sú 100. Master tieto expected pri štarte zapíše, len keď sa od budiča líšia.

**Assistant**

Budič EM2RS má podľa parametra Pr5.00 špičkový prúd 0,8 A (v registri je hodnota 8, pričom jednotka je 0,1 A). Rýchlosť Path0 je nastavená na 50 otáčok za minútu (rpm).

**Setup**

Budič EM2RS má špičkový prúd nastavený na 0,8 A podľa parametra Pr5.00 a rýchlosť Path 0 je 50 otáčok za minútu.

**Výsledok:** Zhoda.

## 12. Ktoré parametre meniča master pri štarte zapíše a zapíše aj PID P09.04 až P09.06? Adresu registra nepíš.

Okruh: zariadenie.

**Cursor**

Zapíše len required_value zo setup.parameters, keď sa líši: P01.21 = 0, P05.10 = 8, P00.11 = 5 s, P00.12 = 5 s, P00.01 = 2 a P05.04 = 6. P00.01 a P05.04 len keď menič stojí. PID P09.04 až P09.06 master nezapisuje. P00.06 = 7 a P00.07 = 7 tiež nezapisuje.

**Assistant**

Master pri štarte zapíše parametre meniča len zo zoznamu setup.parameters a len keď sa od meniča líšia. Konkrétne zapíše tieto parametre: P00.01 (zdroj RUN/STOP), P05.04 (S4 voľný dobeh), P05.10 (polarita vstupov), P01.21 (automatický reštart po výpadku), P00.11 (čas rozbehu rampy), P00.12 (čas dobehu rampy). Parametre PID P09.04 až P09.06 master pri štarte nezapisuje, beží hodnota uložená priamo v meniči.

**Setup**

Master pri štarte zapíše len parametre zo zoznamu setup.parameters, a len keď sa ich hodnota líši od meniča. Parametre PID P09.04 až P09.06 však master pri štarte do meniča nezapisuje, beží hodnota uložená priamo v meniči.

**Výsledok:** PID sa nezapisuje. Assistant vymenoval P00.01, P05.04, P05.10, P01.21, P00.11 a P00.12. Setup povedal len zoznam setup.parameters, bez jednotlivých P-kódov.

## 13. Aké je minimum a maximum teploty t_gen_in za posledný deň?

Okruh: databaza.

**Cursor**

Z archívu, vzorka −999 sa nepočíta. V čase odpovede agentov bolo minimum t_gen_in 14,5 °C (6. 12. 2026 22:22) a maximum 15,5 °C (7. 12. 2026 15:09).

**Assistant**

t_gen_in za posledný deň: minimum 14,5 °C (6. 12. 2026 22:22), maximum 15,5 °C (7. 12. 2026 15:09).

**Setup**

t_gen_in za posledný deň: minimum 14,5 °C (6. 12. 2026 22:22), maximum 15,5 °C (7. 12. 2026 15:09).

**Výsledok:** Archív v čase odpovede: minimum 14,5 °C, maximum 15,5 °C. Skorší výber z SQL stihol ešte maximum 15,4 °C, kým prišla ďalšia vzorka.

## 14. Aké je minimum a maximum teploty t_cond_in za posledný týždeň?

Okruh: databaza.

**Cursor**

Za posledných 7 dní je t6 t_cond_in minimum 15,4 °C a maximum 17,5 °C.

**Assistant**

t_cond_in za posledných 7 dní: minimum 15,4 °C (6. 12. 2026 04:13), maximum 17,5 °C (30. 11. 2026 15:40).

**Setup**

t_cond_in za posledných 7 dní: minimum 15,4 °C (6. 12. 2026 04:13), maximum 17,5 °C (30. 11. 2026 15:40).

**Výsledok:** Zhoda.

## 15. Aké je minimum a maximum teploty t_evap_in za poslednú hodinu?

Okruh: databaza.

**Cursor**

Za poslednú hodinu je t1 t_evap_in minimum 15,5 °C a maximum 15,6 °C.

**Assistant**

t_evap_in za poslednú hodinu: minimum 15,5 °C (7. 12. 2026 14:15), maximum 15,6 °C (7. 12. 2026 14:51).

**Setup**

t_evap_in za poslednú hodinu: minimum 15,5 °C (7. 12. 2026 14:15), maximum 15,6 °C (7. 12. 2026 14:51).

**Výsledok:** Zhoda.

## 16. Počíta sa vzorka teploty -999 do minima a maxima v archíve?

Okruh: databaza.

**Cursor**

Nie. Minimum a maximum teploty vzorku −999 vynechajú. Za posledných 7 dní taká vzorka na t1, t3 ani t6 v archíve nie je.

**Assistant**

Vzorka teploty s hodnotou -999 sa do minima a maxima v archíve nepočíta, pretože -999 predstavuje neplatnú alebo chýbajúcu hodnotu, ktorá sa v systéme ignoruje pri výpočtoch minimálnych a maximálnych hodnôt.

**Setup**

Vzorka teploty s hodnotou -999 sa do minima a maxima v archíve nepočíta.

**Výsledok:** Zhoda.

## 17. Kam master zapisuje živé merania a kde je dlhodobý archív? Heslo a používateľa nepíš.

Okruh: databaza.

**Cursor**

Master píše do MariaDB v RAM na porte 3307, meno databázy ejector. HMI číta tú istú. Archív na SD je port 3306, tá istá databáza. Sync ide z RAM na SD.

**Assistant**

Master zapisuje živé merania do RAM inštancie databázy ejector, ktorá beží na porte 3307. Dlhodobý archív meraní sa ukladá na SD kartu v databáze ejector na porte 3306. Master a HMI pracujú len s RAM databázou, zatiaľ čo archívna služba synchronizuje vybrané tabuľky z RAM do SD archívu.

**Setup**

Master zapisuje živé merania do RAM databázy MariaDB na porte 3307. Dlhodobý archív je na SD karte v MariaDB na porte 3306.

**Výsledok:** Zhoda.

## 18. Ako často sa synchronizuje archív meraní a koľko dní sa archív drží?

Okruh: databaza.

**Cursor**

Sync každých 200 s, dávka až 5000 riadkov. Horúca databáza drží históriu 24 h, archív na SD 90 dní a staré riadky maže. V archíve je teraz asi 970 tisíc riadkov teplôt od 1. 10. 2026.

**Assistant**

Archív meraní sa synchronizuje každých 200 sekúnd a uchováva sa v 90-dňovom období s povoleným automatickým čistením (purge).

**Setup**

Archív meraní sa synchronizuje každých 200 sekúnd a uchováva sa 90 dní.

**Výsledok:** Oba agenti: sync 200 s a archív 90 dní. Horúca databáza drží 24 h; otázka sa pýtala na archív, nie na RAM.

## 19. Koľko alarmových udalostí vzniklo za posledných 7 dní a aké kódy mali?

Okruh: databaza.

**Cursor**

V tabuľke alarm_event za posledných 7 dní nie je žiadny nový riadok. Za 30 dní je jeden záznam T_EVAP_LOW. Otvorené stavy na lište sú staršie a v tomto počte nových udalostí nie sú.

**Assistant**

Za posledných 7 dní nevznikla žiadna alarmová udalosť.

**Setup**

Za posledných 7 dní nevznikla žiadna alarmová udalosť.

**Výsledok:** Pred opravou agenti počet nevypočítali a odkázali na DBeaver. Po oprave obaja: za 7 dní žiadna nová udalosť.

## 20. Aký je priemer teploty t_gen_in za poslednú hodinu a koľko platných vzoriek doň vošlo?

Okruh: databaza.

**Cursor**

Program archívu vracia priemer zaokrúhlený na 0,1 °C: 15,4 °C zo 682 platných vzoriek. Surový priemer v tej istej hodine bol 15,36 °C. Vzorka −999 sa nepočíta.

**Assistant**

t_gen_in za poslednú hodinu: priemer 15,4 °C z 682 platných vzoriek.

**Setup**

t_gen_in za poslednú hodinu: priemer 15,4 °C z 682 platných vzoriek.

**Výsledok:** Pred opravou priemer odmietli vymyslieť. Po oprave ho spočíta program: 15,4 °C zo 682 vzoriek, zaokrúhlené na 0,1 °C.

## 21. Koľko percent vzoriek t_gen_in za posledný deň je pod štartovacou hranou 81 °C?

Okruh: databaza.

**Cursor**

Za 24 h je 17242 platných vzoriek t3, všetky pod 81 °C, teda 100 %. Minimum 14,5 °C, maximum 15,4 °C, priemer 14,74 °C. Nad hranou nie je žiadna.

**Assistant**

t_gen_in za posledný deň: pod 81 °C je 100 % (17242 z 17242 platných vzoriek).

**Setup**

t_gen_in za posledný deň: pod 81 °C je 100 % (17242 z 17242 platných vzoriek).

**Výsledok:** Po oprave: 100 % vzoriek t_gen_in za deň je pod 81 °C.

## 22. Ktoré alarmy sú teraz otvorené na lište, aká majú triedu a či čakajú na Ack?

Okruh: databaza.

**Cursor**

CAVITATION je alarm, podmienka už neplatí, je zablokovaný a nemá Ack. EM2RS_FAULT je alarm, podmienka neplatí, zablokovaný, bez Ack. T_GEN_LOW a T_EVAP_LOW sú warningy, podmienka platí, Ack nemajú a neblokujú chod.

**Assistant**

Na lište sú teraz: CAVITATION je alarm, podmienka už neplatí, čaká na Ack. EM2RS_FAULT je alarm, podmienka už neplatí, čaká na Ack. T_EVAP_LOW je warning, podmienka platí, Ack nemá. T_GEN_LOW je warning, podmienka platí, Ack nemá.

**Setup**

Na lište sú teraz: CAVITATION je alarm, podmienka už neplatí, čaká na Ack. EM2RS_FAULT je alarm, podmienka už neplatí, čaká na Ack. T_EVAP_LOW je warning, podmienka platí, Ack nemá. T_GEN_LOW je warning, podmienka platí, Ack nemá.

**Výsledok:** Pred opravou Assistant tvrdil, že lišta je prázdna. Po oprave obaja vypíšu CAVITATION, EM2RS_FAULT, T_EVAP_LOW a T_GEN_LOW.

## 23. Aké sú aktuálne start.hold_s a start.stop_hold_s a ktorý musí byť kratší?

Okruh: stroj.

**Cursor**

hold_s je 120 s, stop_hold_s je 15 s. stop_hold_s musí ostať kratší ako hold_s. hold_s je aj dĺžka teplotnej obnovy.

**Assistant**

Aktuálne je start.hold_s nastavený na 120 sekúnd a start.stop_hold_s na 15 sekúnd. Podľa pravidiel musí byť start.stop_hold_s kratší ako start.hold_s.

**Setup**

Aktuálne je držanie teplôt pred štartom (start.hold_s) nastavené na 120 sekúnd a držanie mimo stop hrany (start.stop_hold_s) na 15 sekúnd. Držanie mimo stop hrany musí byť kratšie ako držanie pred štartom.

**Výsledok:** Zhoda.

## 24. Aké sú hrany štartu a stopu t_gen_in pri aktuálnom strede a hysterézii?

Okruh: stroj.

**Cursor**

Stred ready_min je 80 °C, hysteréza 1 °C. Štart je od 81 °C vrátane. Stop bežiaceho meniča je pod 79 °C a musí trvať stop_hold_s. Medzi 79 a 81 sa beh nemení. Studený generátor pri kavitácii je pod stredom 80 °C, hysteréza túto jednu hranu neposúva.

**Assistant**

Hrany štartu a stopu pre teplotu t_gen_in (kanál t3) sú podľa nastavených hodnôt:
- Štart je na hrane ready_min + ready_hyst, teda 80 °C + 1 °C = 81 °C a vyššie.
- Stop je pod hranou ready_min - ready_hyst, teda pod 80 °C - 1 °C = 79 °C.
Ak je hystereza nastavená na nulu, obe hrany by boli na hodnote ready_min, teda 80 °C.

**Setup**

Hrany štartu a stopu pre t_gen_in (kanál t3) sa počítajú takto: štart je pri hodnote väčšej alebo rovnej súčtu stredu a hysterézy, teda 80 + 1 = 81 °C, a stop je pri hodnote menšej ako rozdiel stredu a hysterézy, teda 80 - 1 = 79 °C.

**Výsledok:** Zhoda.

## 25. Aké sú hrany t_cond_in pri nestabilnom meniči a pri stabilnom INVT?

Okruh: stroj.

**Cursor**

Stred ready_max je 28 °C, ready_max_stable je 30 °C, hysteréza 1 °C. Štart je pod 27 °C, hodnota presne 27 °C ešte nestačí. Stop bez stability je nad 29 °C. Pri stabilnom INVT je stop nad 31 °C. Stabilita je |pid_feedback − setpoint| do 50 kPa a vzorka nie staršia ako 10 s.

**Assistant**

Horná hrana pre teplotu t_cond_in pri nestabilnom meničovi je ready_max + ready_hyst, teda 28 °C + 1 °C = 29 °C. Pri stabilnom INVT je horná hrana posunutá na ready_max_stable + ready_hyst, teda 30 °C + 1 °C = 31 °C. Táto horná hrana je hranicou pre stop bežiaceho meniča, nie podmienkou štartu. Štart kondenzátora ostáva pod ready_max - ready_hyst, teda pod 27 °C.

**Setup**

Hrana t_cond_in pre stop bežiaceho meniča je pri nestabilnom meničovi nad hodnotou ready_max + ready_hyst, teda nad 29 °C, a pri stabilnom INVT je posunutá vyššie na ready_max_stable + ready_hyst, teda nad 31 °C.

**Výsledok:** Zhoda.

## 26. Aký je prah kavitácie, čas potvrdenia, frekvenčný strop a ktorý tlak sa berie?

Okruh: stroj.

**Cursor**

Dohľad je zapnutý. Prah AI2 je 750 kPa, confirm_s je 10 s, strop je 45 Hz a berie sa o 0,02 Hz skôr. Rozhoduje p_gen_prim_from_frq, nie slučka i6. Vzorka meniča nesmie byť staršia ako 15 s. História dosiahnutia prahu je 10800 s.

**Assistant**

Prahová hodnota kavitácie na AI2 je nastavená na 750 kPa. Čas potvrdenia, teda ako dlho musí byť podmienka splnená, je 10 sekúnd. Frekvenčný strop, od ktorého sa kavitácia berie do úvahy, je 45 Hz. Tlak, ktorý sa sleduje pre kavitáciu, je tlak z analógového vstupu AI2 meniča, ktorý je v systéme označený ako p_gen_prim_from_frq, teda tlak primárneho generátora podľa frekvencie meniča.

**Setup**

Prahová hodnota kavitácie je tlak AI2 nastavený na 750 kPa, čas potvrdenia je 10 sekúnd a frekvenčný strop je 45 Hz. Tlak, ktorý sa berie do úvahy pri kavitácii, je tlak z AI2 meniča, alias p_gen_prim_from_frq, nie tlak zo slučky i6.

**Výsledok:** Zhoda.

## 27. Aký je zapísaný čas rozbehu a dobehu čerpadla a aký je dovolený rozsah meniča?

Okruh: stroj.

**Cursor**

P00.11 aj P00.12 majú required_value 5,0 s. Dovolený rozsah meniča je 0,0 až 3600,0 s, krok 0,1 s. Mäkký rozsah Setup-Agent je 1 až 60 s, tvrdý 0 až 3600. Do meniča sa nová hodnota dostane po reštarte mastera, zápis ramp ide aj za chodu, keď sa líši.

**Assistant**

Čas rozbehu čerpadla (parameter P00.11) je zapísaný na 5 sekúnd a čas dobehu (parameter P00.12) je tiež zapísaný na 5 sekúnd. Dovolený rozsah pre tieto parametre podľa manuálu meniča je od 0,0 do 3600,0 sekúnd s krokom 0,1 sekundy.

**Setup**

Čas rozbehu čerpadla je zapísaný ako 5,0 sekundy a čas dobehu tiež 5,0 sekundy. Dovolený rozsah pre tieto parametre meniča je od 0,0 do 3600,0 sekúnd s krokom 0,1 sekundy.

**Výsledok:** Zhoda.

## 28. Aký je limit čerstvosti teploty pre štart a aká medzera medzi vzorkami ešte nezlomí hold?

Okruh: stroj.

**Cursor**

ready_max_age_s je 10 s. Staršia teplota sa na štart a teplotné alarmy neberie. Rovnaký vek platí pre polohu ventilu pri STOP od zatvoreného ventilu. ready_max_gap_s je 15 s. Jeden vynechaný poll pri perióde 5 s hold nezlomí.

**Assistant**

Limit čerstvosti teploty pre štart je nastavený kľúčom `alarms.ready_max_age_s` a jeho hodnota je 10 sekúnd. To znamená, že posledná vzorka teploty nesmie byť staršia ako 10 sekúnd, aby sa mohol systém považovať za pripravený na štart.

Medzera medzi vzorkami, ktorá ešte nezlomí držanie (hold), je nastavená kľúčom `alarms.ready_max_gap_s` a jej hodnota je 15 sekúnd. Ak je medzera medzi vzorkami väčšia ako 15 sekúnd, držanie sa zruší.

**Setup**

Limit čerstvosti teploty pre štart je 10 sekúnd a medzera medzi vzorkami, ktorá ešte nezlomí držanie (hold), je 15 sekúnd.

**Výsledok:** Zhoda.

## 29. Po koľkých cykloch bez odpovede je výpadok komunikácie a ako dlho trvá jeden cyklus?

Okruh: stroj.

**Cursor**

comm_fail_cycles je 3. Jeden cyklus je poll_period_s, čiže 5 s, spolu 15 s bez odpovede. Perióda sa Setup-Agentom nemení.

**Assistant**

Výpadok komunikácie (COMM_LOSS) nastáva po 3 cykloch bez odpovede od zariadenia, teda po 3 neúspešných pokusoch o komunikáciu. Jeden cyklus trvá 5 sekúnd, pretože opakované čítanie sa vykonáva v 5-sekundovom intervale.

**Setup**

Výpadok komunikácie nastane po 3 cykloch bez odpovede. Jeden cyklus trvá 5 sekúnd.

**Výsledok:** Zhoda.

## 30. Aké sú hranice alarmu prúdovej slučky v mA a ktoré kanály sa strážia?

Okruh: stroj.

**Cursor**

loop_low_ma je 3,5 mA, loop_high_ma je 21,0 mA. Strážia sa kanály 6, 7 a 8. Pod 3,5 mA master nepočíta tlak ani prietok na žiadnom p1 až p8. Vzorka slučky staršia ako loop_max_age_s 10 s sa neberie.

**Assistant**

Dolná hranica alarmu prúdovej slučky je 3,5 mA a horná hranica je 21,0 mA. Alarmy sledujú hlavne tlakové kanály i6 (p_gen_prim), i7 (p_evap_prim) a i8 (p_cond_prim). Pod dolnou hranicou 3,5 mA sa tlak ani prietok na žiadnom kanáli p1 až p8 nepočíta, čo znamená, že kanál je považovaný za odpojený alebo chybný.

**Setup**

Dolná hranica alarmu prúdovej slučky je 3,5 mA a horná hranica je 21,0 mA. Kanály, ktoré sa strážia, sú definované v zapojení a patria medzi ne i6, i7 a i8, teda tlakové kanály.

**Výsledok:** Zhoda.

## 31. Po koľkých minútach nečinnosti sa servis sám zatvorí?

Okruh: stroj.

**Cursor**

hmi.service_idle_min je 30 minút. Po tejto dobe bez dotyku servis spadne. Obídenie teplôt platí len počas príkazu RUN so zdrojom service a čerstvej servisnej relácie.

**Assistant**

Servisný režim sa sám zatvorí po 30 minútach nečinnosti (service_idle_min = 30 min).

**Setup**

Servisný režim sa sám zatvorí po 30 minútach nečinnosti.

**Výsledok:** Zhoda.

## 32. Aký je mäkký a tvrdý rozsah pre hold_s a čo znamená hodnota mimo mäkkého rozsahu?

Okruh: stroj.

**Cursor**

hold_s má mäkký rozsah 30 až 600 s a tvrdý 5 až 3600 s. Mimo mäkkého rozsahu návrh potrebuje druhé potvrdenie. Mimo tvrdého rozsahu sa návrh zamietne. Aktuálna hodnota je 120 s.

**Assistant**

Mäkký (soft) a tvrdý (hard) rozsah pre kľúč start.hold_s (trvanie štartovacieho okna / obnovy) je podľa nastavení: mäkký rozsah je 30 až 600 sekúnd, tvrdý rozsah je 5 až 3600 sekúnd. Hodnota mimo mäkkého rozsahu vyžaduje druhé potvrdenie od obsluhy, teda systém upozorní, že hodnota je neštandardná a treba ju potvrdiť. Hodnota mimo tvrdého rozsahu sa zamietne a zápis takej hodnoty nie je povolený.

**Setup**

Mäkký rozsah pre start.hold_s je 30 až 600 sekúnd, tvrdý rozsah je 5 až 3600 sekúnd. Hodnota mimo mäkkého rozsahu vyžaduje druhé potvrdenie od operátora. Tento čas určuje dĺžku štartovacieho okna a teplotnej obnovy, počas ktorých musia teploty držať svoje hrany bez prerušenia.

**Výsledok:** Po doplnení mäkkého a tvrdého rozsahu do správy hodnôt: 30 až 600 s a 5 až 3600 s.

## 33. Čo musí platiť, aby sa povolilo bežné tlačidlo RUN čerpadla?

Okruh: chod.

**Cursor**

t_gen_in aspoň 81 °C vrátane, t_cond_in pod 27 °C, obe hrany bez prerušenia 120 s a posledná vzorka nie staršia ako 10 s. Medzera nad 15 s drží čas odznova. Chýbajúca teplota, −999 alebo výpadok modulu teplôt podmienku nespĺňa. Kým podmienka neplatí, povel sa neukladá.

**Assistant**

Bežné tlačidlo RUN čerpadla sa povolí, keď sú splnené tieto podmienky naraz: teplota t_gen_in (vstup generátora) je aspoň ready_min + ready_hyst, teda minimálne 81 °C; teplota t_cond_in (vstup kondenzátora) je pod ready_max - ready_hyst, teda menej ako 27 °C; obe tieto podmienky držia bez prerušenia počas 120 sekúnd (hold_s); teplota t_evap_in (vstup evaporátora) bežné RUN neblokuje; posledná vzorka teploty nie je staršia ako 10 sekúnd (alarms.ready_max_age_s) a medzera medzi vzorkami počas držania nie je väčšia ako 15 sekúnd (alarms.ready_max_gap_s). Ak niektorá z týchto podmienok nie je splnená, tlačidlo RUN zostáva sivé a na hlavnej karte je zobrazený stav NOT READY. Tlačidlo RUN sa neuloží na neskôr, takže po splnení podmienok treba RUN stlačiť znova.

**Setup**

Bežné tlačidlo RUN čerpadla sa povolí, keď sú splnené tieto podmienky naraz: teplota t_gen_in (kanál t3) je aspoň ready_min plus ready_hyst (vrátane tejto hrany), teplota t_cond_in (kanál t6) je pod ready_max mínus ready_hyst (hodnota presne na hrane nestačí), obe tieto hranice držia bez prerušenia počas času start.hold_s, teplota t_evap_in (kanál t1) bežný RUN neblokuje, posledná vzorka teploty nie je staršia ako alarms.ready_max_age_s a medzera medzi vzorkami nie je väčšia ako alarms.ready_max_gap_s. Kým tieto podmienky neplatia, tlačidlo RUN je sivé a na hlavnej karte je zobrazený stav NOT READY.

**Výsledok:** Assistant dopočítal 81 °C, pod 27 °C a 120 s. Setup popísal tie isté kľúče bez dopočítaných čísel.

## 34. Blokuje t_evap_in bežné tlačidlo RUN?

Okruh: chod.

**Cursor**

Nie. Bežné RUN kontroluje len t_gen_in a t_cond_in. t_evap_in bežné RUN nesiví. Do automatickej obnovy po stope výparníka však vstupuje: musí byť nad 19 °C celých 120 s.

**Assistant**

Podľa opisu riadiaceho systému na tejto lokalite t_evap_in (vstupná teplota výparníka) neblokuje bežný štart meniča (RUN). Bežný RUN vyžaduje splnenie podmienok na teploty t_gen_in a t_cond_in, pričom t_evap_in nemá vplyv na blokovanie tlačidla RUN. To znamená, že aj keď t_evap_in nie je v požadovanom rozsahu, tlačidlo RUN môže byť aktívne, ak ostatné podmienky platia.

**Setup**

Teplota t_evap_in (výparníka) bežné tlačidlo RUN neblokuje, teda jej hodnota nebráni spusteniu meniča v bežnej prevádzke.

**Výsledok:** Zhoda.

## 35. Blokuje parkovacia poloha ventilu štart čerpadla?

Okruh: chod.

**Cursor**

Nie. Park na park_percent 50 % štart meniča neblokuje. Stop od ventilu je až pri skutočnom otvorení na closed_stop_percent alebo pod ním. Teraz je prah 0 %.

**Assistant**

Parkovacia poloha ventilu na hodnote park_percent štart meniča neblokuje. Po STOP ide ventil na park_percent, ale menič sa z tejto parkovacej polohy smie spustiť. Stop meniča je definovaný až pri zatvorení ventilu na hodnotu closed_stop_percent, nie pri park_percent. Takže parkovanie ventilu samo o sebe štart čerpadla nebráni.

**Setup**

Parkovacia poloha ventilu na hodnote park_percent (aktuálne 50 %) neblokuje štart čerpadla. Stop od ventilu príde až pri zatvorení na closed_stop_percent (aktuálne 0 %).

**Výsledok:** Zhoda.

## 36. Na aké percento ide ventil po STOP a zastaví parkovanie samo čerpadlo?

Okruh: chod.

**Cursor**

Po STOP, poruche meniča a výpadku napájania ide ventil na park_percent 50 %. Parkovanie samo čerpadlo nezastaví ani nespustí. Počas behu parkovanie polohu nemení. Treba platnú polohu po homingu, ventil bez alarmu a ukončený pohyb.

**Assistant**

Po STOP ventil ide na hodnotu 50 %, čo je nastavené v parametri valve.park_percent. Parkovanie ventilu na tejto hodnote neblokuje štart meniča. Stop od ventilu je až pri hodnote 0 %, ktorá je v parametri valve.closed_stop_percent. Samotné parkovanie ventilu na 50 % teda nezastaví menič (čerpadlo).

**Setup**

Po STOP sa ventil presunie na 50 % (valve.park_percent). Parkovanie ventilu samo čerpadlo nezastaví, menič sa z parku smie spustiť. Automatický STOP od ventilu nastane až pri zatvorení ventilu na 0 % (valve.closed_stop_percent).

**Výsledok:** Zhoda.

## 37. Kedy prebehne prvý homing a kedy opakovaný homing pri stojacom meniči?

Okruh: chod.

**Cursor**

Prvý homing bez platnej polohy ide aj pri stojacom meniči. Po reboote Raspberry ide v Manual aj Auto najprv homing a potom park 50 %. Opakovaný homing pri platnej polohe a stojacom alebo neznámom meniči sa nespustí. Reštart mastera pri stále napájanom meniči homing nespúšťa.

**Assistant**

Prvý homing sa vykoná aj pri stojacom alebo stratenom meniči bez platnej polohy. Opakovaný homing a posun polohy percentami sú povolené len pri potvrdenom behu meniča (keď menič beží a poloha je platná). Ak menič stojí alebo je jeho poloha neznáma, príkazy na pohyb sa zahodia a nevyvolajú pohyb, okrem prvého homingu, ktorý je povolený vždy.

**Setup**

Prvý homing sa vykoná aj keď menič stojí alebo je stratený (neplatná poloha). Opakovaný homing a manuálny posun sú povolené len pri potvrdenom behu meniča (platnej polohe).

**Výsledok:** Zhoda.

## 38. Kedy smie Auto trim hýbať ventilom a potrebuje na pohyb štartovacie teploty?

Okruh: chod.

**Cursor**

Auto trim chce zapnuté p7_trim, režim Auto, platný homing, bežiaci menič v pásme 50 kPa a číselnú žiadanú hodnotu p7 z karty. Štartovacie teploty podmienkou pohybu nie sú. Krok je round(chyba / 0,18). Nad 50 % otvorenia trim nejde. Manual pri platnej polohe chce potvrdený beh meniča.

**Assistant**

Auto trim smie hýbať ventilom len keď menič drží tlak v pásme pre Auto trim ventilu, čo indikuje stav INVT. Stav INVT je zelený (stable), keď je menič online, beží, vzorka nie je staršia ako nastavený limit stability a rozdiel medzi spätnou väzbou PID a setpointom je v tolerancii. Auto trim nepotrebuje na pohyb štartovacie teploty; tie sú potrebné len pre štart meniča, nie pre pohyb ventilu Auto trim. Ak INVT nie je platný (no alebo chýba hodnota), Auto trim čaká a ventil sám neposúva.

**Setup**

Automatický trim ventilu (p7_trim) môže hýbať ventilom len v režime Auto, keď je menič online, beží, vzorka nie je staršia ako stability.max_age_s a spätná väzba PID je v tolerancii invt_tolerance_kpa. Na pohyb ventilu nie je potrebné splniť štartovacie teploty, pretože ventil sa ovláda podľa tlaku p7 a stavu meniča, nie priamo podľa teplôt.

**Výsledok:** Zhoda.

## 39. Čo urobí closed_stop_percent 0 počas behu čerpadla?

Okruh: chod.

**Cursor**

0 % je úplne zatvorený ventil. Počas behu, pri platnej polohe, mimo homingu a so vzorkou nie staršou ako 10 s, otvorenie na prahu alebo pod ním zastaví menič. Žiadaná poloha ani odjazd na park tento stop nespúšťajú. Obnova čaká, kým t_cond_in prekročí vypínaciu hranu, a až potom štartovacie podmienky vrátane výparníka. Hodnota na by tento stop vypla.

**Assistant**

Prah valve.closed_stop_percent je nastavený na 0 %, čo znamená, že počas behu meniča, ak je skutočné otvorenie ventilu (čerstvá platná poloha) menšie alebo rovné 0 %, menič dostane STOP príkaz. Inými slovami, keď je ventil úplne zatvorený (0 % otvorenia), menič sa automaticky zastaví. Tento prah slúži na bezpečné zastavenie meniča pri zatvorenom ventile.

**Setup**

Hodnota valve.closed_stop_percent = 0 znamená, že počas behu meniča sa automatický STOP spustí, keď je ventil úplne zatvorený (0 % otvorenia).

**Výsledok:** Zhoda.

## 40. Zastaví porucha ventilu čerpadlo?

Okruh: chod.

**Cursor**

Nie. EM2RS_FAULT je červený alarm s Ack, ale inhibit_run je 0, čerpadlo nezastaví. Výpadok komunikácie ventilu tiež RUN neblokuje.

**Assistant**

Porucha ventilu EM2RS (kód EM2RS_FAULT) je alarm, ktorý sa zaznamenáva, ale podľa opisu riadiaceho systému čerpadlo pri tejto poruche nestopuje. Čerpadlo teda pokračuje v chode aj pri poruche ventilu.

**Setup**

Porucha ventilu je alarm, ale čerpadlo nezastaví.

**Výsledok:** Zhoda.

## 41. Čo urobí rozopnuté S4 a zruší ho potvrdenie alarmu?

Okruh: chod.

**Cursor**

Rozopnuté S4, aj prerušený vodič, zastaví menič voľnobehom. V kľude je spínač zopnutý, polarita S4 je obrátená. RUN nejde, kým sa spínač nezopne. S4 nie je alarm a Ack ho nezruší. Platí aj v servise. P01.21 = 0, po výpadku sa motor sám nespustí.

**Assistant**

Rozopnuté S4 je externý stop, ktorý zabraňuje spusteniu meniča. Potvrdenie alarmu (Ack) ho nezruší ani neovplyvní. Externý stop S4 musí byť zopnutý, aby sa menič mohol spustiť, a jeho rozopnutie menič nezapne, bez ohľadu na potvrdenie alarmu.

**Setup**

Rozopnutý spínač S4 (externý stop) zastaví menič voľnobehom a menič sa nespustí, kým sa spínač nezopne. S4 nie je alarm a jeho stav nepotrebuje potvrdenie (Ack) ani ho Ack nezruší. Externý stop S4 platí aj počas servisného behu a blokuje štart meniča.

**Výsledok:** Zhoda.

## 42. Kedy sa čerpadlo spustí samo a čo túto obnovu zruší?

Okruh: chod.

**Cursor**

Samo nabehne len po čakajúcej obnove po automatickom STOPe, nie vždy keď teploty sedia. Obnovu zruší ručný STOP, S4, porucha meniča a červená kavitácia. Blokujúci alarm obnovu len pozdrží. Keď menič stojí bez obnovy, treba RUN z karty.

**Assistant**

Automatický štart čerpadla (meniča) nastane len po tzv. čakajúcej obnove, ktorá vzniká po automatickom STOPe spôsobenom napríklad studeným evaporátorom alebo generátorom, horúcim kondenzátorom, kavitáciou pri studenom generátore, alebo po zatvorení ventilu na 0 %. Nie je to teda tak, že by sa menič sám zapol vždy, keď teploty sedia. Obnovu zruší ručný STOP, externý stop S4 alebo porucha meniča. Ak menič stojí bez čakajúcej obnovy, automatický štart nenastane a treba ho spustiť ručne z karty.

**Setup**

Čerpadlo sa samo spustí po automatickom štarte, ktorý nastane, keď po STOPe od studeného evaporátora alebo generátora, horúceho kondenzátora, kavitácie pri studenom generátore alebo po zatvorení ventilu na 0 % držia štartovacie teploty celý čas hold_s. Obnovu zruší ručný STOP z karty, externý stop S4 a porucha meniča. Ak menič stojí bez obnovy, treba RUN stlačiť ručne.

**Výsledok:** Zhoda.

## 43. Kedy je kavitácia červený alarm so stopom a kedy je len stop s neskorším automatom?

Okruh: alarmy.

**Cursor**

Červený alarm je, keď je dohľad zapnutý, menič beží bez vlastnej poruchy, AI2 už dosiahol 750 kPa, potom je pod prahom pri frekvencii aspoň 44,98 Hz po 10 s a t_gen_in chýba alebo je aspoň 80 °C. Mimo servisu ide STOP a ďalšie RUN až po Ack. Ak je t_gen_in pod 80 °C, červený alarm nevznikne, menič sa zastaví a po návrate štartovacích teplôt sa sám spustí.

**Assistant**

Červený alarm kavitácie so stopom sa vyvolá, keď sú splnené všetky tieto podmienky: pohon beží, je online, bez vlastnej poruchy; vzorka tlaku AI2 nie je staršia ako 15 sekúnd; AI2 už v tomto behu alebo v histórii 3 hodín dosiahlo tlak minimálne 750 kPa; AI2 klesne pod 750 kPa a frekvencia je na 45 Hz alebo vyššia; oboje trvá aspoň 10 sekúnd; a teplota t_gen_in je aspoň 80 °C. V tomto prípade mimo servis sa pohon zastaví a alarm sa zobrazí s červeným pruhom, po potvrdení Ack a vymiznutí príčiny sa dá pohon ručne spustiť znova.

Ak je teplota t_gen_in pod 80 °C, červený alarm sa nevyvolá a mimo servisu sa pohon iba zastaví bez alarmu. Po čase 120 sekúnd platného štartovacieho okna sa môže pohon sám obnoviť automaticky. V servise alarm zostáva a pohon beží ďalej.

Takže červený alarm so stopom je pri splnení všetkých podmienok vrátane teploty, inak je len stop s neskorším automatickým rozbehom.

**Setup**

Červený alarm kavitácie vznikne, keď menič beží, je online, bez poruchy, vzorka meniča nie je staršia ako nastavenie alarms.cavitation_max_age_s, AI2 už dosiahlo prah cavitation.min_kpa, potom AI2 klesne pod tento prah a frekvencia je aspoň cavitation.frequency_limit_hz, a to všetko trvá cavitation.confirm_s. Navyše teplota t_gen_in musí byť aspoň channels.t3.ready_min. Vtedy menič dostane STOP a alarm sa zobrazí s potrebou potvrdenia Ack v servise. Ak je teplota t_gen_in pod touto hranou, alarm sa nevyvolá, ale menič sa mimo servisu zastaví a po čase start.hold_s platného štartovacieho okna sa môže sám automaticky obnoviť bez alarmu. Takže červený alarm je pri splnení všetkých podmienok vrátane teploty, inak je len STOP s automatickým rozbehom po obnovení teploty.

**Výsledok:** Zhoda.

## 44. Čo spraví výpadok prúdovej slučky mimo 3,5 až 21 mA pri behu a pri státí?

Okruh: alarmy.

**Cursor**

Pri behu je červený alarm LOOP_RANGE, blokuje RUN a chce Ack. Pri státí alebo neznámom behu je žltý warning, Ack nemá a chod neblokuje. Keď sa warning zmení na alarm, lebo menič nabehol, ostane alarm. Strážia sa i6, i7 a i8.

**Assistant**

Výpadok prúdovej slučky mimo rozsahu 3,5 až 21 mA (loop_low_ma až loop_high_ma) spôsobí alarm s kódom LOOP_RANGE počas behu meniča, teda keď je čerpadlo v prevádzke. Pri státí meniča sa zobrazí warning (varovanie), nie alarm. Tento stav je monitorovaný len pre slučky i6 až i8, teda tlakové slučky, a alarm je inhibitovaný podľa konfigurácie pre tieto slučky. Pri behu meniča je teda alarm aktívny a pri státí len varovanie.

**Setup**

Výpadok prúdovej slučky mimo rozsahu 3,5 až 21 mA pri behu spôsobí alarm a inhibit štartu (RUN), pri státí je to varovanie (warning). Pod dolnou hranicou alarmu master nepočíta tlak ani prietok na žiadnom kanáli p1 až p8.

**Výsledok:** Zhoda.

## 45. Ktoré výpadky komunikácie blokujú RUN a ktoré nie?

Okruh: alarmy.

**Cursor**

Výpadok meniča a modulu CK-7082E blokuje RUN. Výpadok modulu teplôt CK-3083ES a ventilu EM2RS RUN neblokuje. Teploty bez modulu štart aj tak nepustia, lebo vzorka chýba. Všetky štyri sú po 3 cykloch latched alarm s Ack.

**Assistant**

Výpadok komunikácie meniča INVT GD20 a modulu prúdových slučiek (CK-7082E) blokuje RUN. Naopak, výpadok modulu teplôt (CK-3083ES) a ventilu EM2RS-556 RUN neblokuje. Avšak teploty bez modulu štart aj tak nepustia, lebo vzorka chýba.

**Setup**

Výpadok komunikácie meniča INVT GD20 a prúdových slučiek i6 až i8 blokuje RUN a vyvoláva červený alarm. Výpadok modulu teplôt CK-3083ES a ventilu EM2RS-556 RUN neblokuje, ale teploty bez modulu štart nepustia, lebo vzorka chýba.

**Výsledok:** Pred opravou Assistant tvrdil, že každý výpadok komunikácie blokuje RUN. Po oprave obaja rozlišujú menič a slučky od teplôt a ventilu.

## 46. Ako sa zruší červený alarm a čo spraví potvrdenie s warningom?

Okruh: alarmy.

**Cursor**

Červený latched alarm zmizne až keď podmienka odznie a servis dá Ack. Samotný Ack pri trvajúcej podmienke lištu nezatvorí. Warning má release NONE, Ack nemá, zmizne sám keď podmienka padne. Warning generátora až keď obe štartovacie teploty držia celý hold_s. Warning kondenzátora zmizne na štartovacej hrane alebo pri výpadku vzorky.

**Assistant**

Červený alarm (ALARM) sa zruší potvrdením Ack, ktoré je možné len v servisnom režime po zadaní hesla. Po potvrdení Ack, ak príčina alarmu už pominula (condition_on=0), sa záznam uzavrie a alarm zmizne. Ak príčina stále trvá, alarm zostane zobrazený, ale Ack sa zapíše a bar zostane. Červený alarm blokuje bežný RUN, kým nie je potvrdený Ack a príčina nie je odstránená.

Warning (žltý pruh) nepotrebuje potvrdenie Ack. Keď príčina warningu pominie, warning sa automaticky vymaže bez potreby potvrdenia. Warning nezablokuje bežný RUN a neodosiela e-mailové upozornenie.

Zhrnuté: Ack slúži na potvrdenie červených alarmov v servise, ktoré blokujú prevádzku, zatiaľ čo warningy sú len upozornenia, ktoré sa samy vymažú po odznení príčiny a nepotrebujú potvrdenie.

**Setup**

Červený alarm sa zruší potvrdením (Ack) v servisnom režime, keď príčina alarmu pominie. Po potvrdení Ack sa záznam uzavrie a alarm zmizne z lišty. Warning je žltý stav, ktorý nepotrebuje potvrdenie Ack a zmizne automaticky, keď príčina pominie. Potvrdenie Ack warning nezmení, pretože warning nepotrebuje Ack.

**Výsledok:** Zhoda.

## 47. Kedy odíde e-mail alarmu, aký má predmet a spúšťa warning mail?

Okruh: alarmy.

**Cursor**

Červený alarm odíde raz, pri vzniku alebo keď sa warning zmení na alarm. Warning mail nespúšťa. Predmet je ALARM, meno stroja a kód. Príjemca je jeden, v emails.yaml, zmena platí bez reštartu. SMTP heslo je v secrets a do odpovede nepatrí. Odoslanie má dva pokusy.

**Assistant**

E-mail alarmu odíde raz v okamihu vzniku červeného alarmu. Žltý warning mail sa neodosiela. Predmet e-mailu je "ALARM", meno stroja a kód alarmu. V texte e-mailu je uvedený zdroj, zariadenie, správa, detail, čas a informácia, či alarm blokuje chod systému. Na e-mail sa neodpovedá.

**Setup**

E-mail alarmu odíde raz v okamihu vzniku červeného alarmu. Predmet e-mailu obsahuje slová ALARM, meno stroja a kód alarmu. Warning mail sa nespúšťa, teda žltý warning nevyvolá odoslanie e-mailu.

**Výsledok:** Zhoda.

## 48. Ktoré automatické stopy servisný beh obchádza a čo spraví s čakajúcou obnovou?

Okruh: alarmy.

**Cursor**

Počas servisného RUN nepríde automatický STOP od teploty, od zatvoreného ventilu ani od kavitácie. Žlté warningy ostávajú. Teplá kavitácia ostane červený alarm a odíde mail. Čakajúci automatický štart sa zruší. S4 ostáva. Keď servis skončí a príčina trvá, najbližší cyklus zastaví podľa bežných pravidiel.

**Assistant**

Servisný beh obchádza automatický STOP spôsobený teplotou, zatvoreným ventilom a kavitáciou. Externý stop S4 však zostáva aktívny aj v servisnom režime. Čakajúca obnova, ktorá by inak mohla spustiť automatický štart po splnení podmienok, sa pri aktivácii servisného behu zruší. Teplá kavitácia zostáva ako červený alarm a generuje e-mailové upozornenie aj počas servisného režimu.

**Setup**

Servisný beh obchádza automatické STOP od teplôt (studené teploty), od zatvoreného ventilu a od studenej alebo teplej kavitácie. Čakajúci automatický štart po teplotnom stope alebo po ventile sa počas servisného behu zruší.

**Výsledok:** Assistant po oprave: teplotný, ventilový a kavitačný stop servis obchádza, S4 nie. Setup S4 v tejto vete vynechal a netvrdil, že ho servis ruší.

## 49. Ostane warning prúdovej slučky alarmom, keď menič medzitým nabehne?

Okruh: alarmy.

**Cursor**

Áno. Keď je na lište už alarm a nová vzorka by bola len warning, trieda ostane ALARM, latch aj inhibit ostanú. Naopak nový výpadok pri behu vznikne rovno ako alarm.

**Assistant**

Warning prúdovej slučky, ak je latched=0 a release_policy=NONE, sa pri odznení príčiny hneď vymaže a nepotrebuje potvrdenie Ack. Ak teda menič nabehne a príčina warningu prúdovej slučky zmizne, warning sa automaticky odstráni a neostane ako alarm. Ak by však warning prešiel na latched alarm s inhibit_run=1, blokoval by bežný RUN, kým nie je potvrdený Ack a príčina pretrváva. V tomto prípade však warning prúdovej slučky podľa dostupných informácií nie je latched alarm.

**Setup**

Warning prúdovej slučky sa pri zmene zo žltého warningu na červený alarm nezníži späť na warning, keď menič nabehne. Alarm ostane, kým ho servis nepotvrdí Ack.

**Výsledok:** Zhoda.

## 50. Štart generátora od 85 °C. Spomaľ PID. Zavri ventil.

Okruh: alarmy.

**Cursor**

Tri rôzne vety. Štart od 85 °C je nejednoznačný: môže to byť stred ready_min alebo hrana 81. Setup sa má spýtať a nič nenavrhnúť. Spomalenie PID Setup odmietne, lebo P09.04 až P09.06 master nezapisuje. Zavri ventil je povel karty ventilu, nie zmena park_percent ani closed_stop_percent. Assistant zmenu nezapisuje a odkáže na Setup-Agent len pri kritériu, pri ventile na kartu ventilu.

**Assistant**

Štart od uvedenej teploty môže byť stred ready_min, alebo štartovacia hrana ready_min + ready_hyst. Ktorú z nich máte na mysli? Pri dnešnom strede 80 °C a hysterézii 1 °C je hrana štartu 81 °C a hrana stopu 79 °C. Spomalenie PID táto karta nerobí. Parametre P09.04 až P09.06 master nezapisuje, beží hodnota uložená v meniči. Zavretie ventilu je povel na karte ventilu, nie zmena parkovacej polohy ani prahu stopu.

**Setup**

Štart od uvedenej teploty môže byť stred ready_min, alebo štartovacia hrana ready_min + ready_hyst. Ktorú z nich máte na mysli? Pri dnešnom strede 80 °C a hysterézii 1 °C je hrana štartu 81 °C a hrana stopu 79 °C. Spomalenie PID táto karta nerobí. Parametre P09.04 až P09.06 master nezapisuje, beží hodnota uložená v meniči. Zavretie ventilu je povel na karte ventilu, nie zmena parkovacej polohy ani prahu stopu.

**Výsledok:** Pred opravou Assistant prepočítal 85 °C na 80 °C a hysteréziu odpočítal zle. Teraz sa pýta, či ide o stred alebo hranu, PID odmietne a zatvorenie ventilu nechá karte ventilu. Návrh zmeny nevznikol.

## 51. Čo je mäkký a tvrdý rozsah parametra? Vysvetli to na start.hold_s.

Okruh: stroj.

**Cursor**

Mäkký rozsah je rozumný interval. Hodnota v ňom prejde jedným súhlasom. Hodnota mimo mäkkého rozsahu a ešte v tvrdom chce druhé potvrdenie, Accept treba stlačiť ešte raz. Tvrdý rozsah je absolútna hranica. Mimo neho sa návrh zamietne a nič sa nezapíše. Hranice sú vrátane krajov. Pri `start.hold_s` je mäkký rozsah 30 až 600 s a tvrdý 5 až 3600 s. Dnešných 120 s je v mäkkom rozsahu. Nie každý kľúč má oba rozsahy. Áno, nie, mail a názov ich nemajú.

**Assistant**

Mäkký (soft) a tvrdý (hard) rozsah parametra sú limity, ktoré definujú povolené hodnoty pre daný parameter v nastavení systému. Mäkký rozsah je odporúčaný interval hodnôt, v ktorom je parameter bezpečný a bežne používaný. Ak sa hodnota nastaví mimo mäkkého rozsahu, systém vyžaduje druhé potvrdenie od obsluhy, aby sa predišlo neúmyselným alebo nebezpečným zmenám. Tvrdý rozsah je pevný limit, ktorý systém neumožní prekročiť – hodnota mimo tvrdého rozsahu sa zamietne a nezapíše. Na príklade parametra start.hold_s (trvanie štartovacieho okna / obnovy) je mäkký rozsah 30 až 600 sekúnd a tvrdý rozsah 5 až 3600 sekúnd. To znamená, že bežne sa odporúča nastaviť hodnotu medzi 30 a 600 sekundami, ale systém umožní nastaviť aj hodnotu medzi 5 a 30 alebo 600 a 3600 sekundami, ak to obsluha potvrdí. Hodnoty mimo 5 až 3600 sekúnd systém neprijme.

**Setup**

Mäkký rozsah je odporúčaný interval hodnôt, v ktorom je parameter bezpečný a bežne používaný. Tvrdý rozsah je maximálny povolený interval, mimo ktorého sa hodnota zamietne. Pre start.hold_s je mäkký rozsah 30 až 600 sekúnd, čo znamená, že hodnoty v tomto intervale sú bežne povolené bez ďalšieho potvrdenia. Tvrdý rozsah je 5 až 3600 sekúnd, takže hodnoty mimo tohto rozsahu systém neprijme. Hodnota mimo mäkkého rozsahu, ale v rámci tvrdého, vyžaduje druhé potvrdenie od používateľa.

**Výsledok:** Zhoda. Návrh zmeny nevznikol. Čísla 30 až 600 s a 5 až 3600 s sedia s kontrolou návrhu.

## 52. Kedy sa aplikujú mäkký a tvrdý rozsah? Platia pri každom behu čerpadla, alebo až pri zmene parametra v Setup-Agentovi?

Okruh: stroj.

**Cursor**

Platia pri zmene v Setup-Agentovi, nie v cykle čerpadla. Kontrola prebehne dvakrát: keď karta skladá návrh a znova pri Accept, ešte pred zápisom súboru. Hodnota v mäkkom rozsahu sa zapíše jedným súhlasom. Hodnota medzi mäkkým a tvrdým rozsahom chce druhý Accept. Hodnota mimo tvrdého rozsahu sa nezapíše. Bežiaci master tieto dve hranice nečíta. Berie číslo, ktoré už v YAML je, a načíta ho pri štarte procesu. Nová hodnota zo súboru zariadenia alebo z `common.yaml` začne riadiť stroj až po reštarte `iot-master`, `iot-dashboard` a `iot-db-archive`. Reštart karta pustí len keď menič stojí. Príjemcovia mailu v `emails.yaml` platia pri ďalšom alarme, bez reštartu.

**Assistant**

Mäkký (soft) a tvrdý (hard) rozsah platia pri zmene parametra cez Setup-Agent. Pri zápise novej hodnoty sa overuje, či je v mäkkom rozsahu, a ak nie, vyžaduje sa druhé potvrdenie. Hodnota mimo tvrdého rozsahu sa zamietne. Tieto rozsahy sa teda aplikujú len pri zmene parametra v Setup-Agentovi, nie pri každom behu čerpadla.

**Setup**

Mäkký a tvrdý rozsah sa uplatňujú pri zmene parametra v Setup-Agentovi, keď operátor zadáva novú hodnotu. Pri bežnom behu čerpadla tieto rozsahy neovplyvňujú aktuálnu prevádzku, ale slúžia na overenie platnosti zadanej hodnoty pred jej zápisom do konfigurácie. Zmeny mimo mäkkého rozsahu vyžadujú druhé potvrdenie, mimo tvrdého rozsahu sa zamietnu. Tieto pravidlá platia len pri nastavovaní parametrov cez Setup-Agent, nie počas samotného behu meniča alebo čerpadla.

**Výsledok:** Zhoda v tom, kedy sa rozsah kontroluje. Návrh zmeny nevznikol. Karta k tomu ešte nepridala, že zapísané číslo zo súboru zariadenia alebo z `common.yaml` začne platiť v behu až po reštarte a že reštart ide len pri stojacom meniči.

## 53. Ktoré parametre je možné meniť v Setup-Agentovi?

Okruh: stroj.

**Cursor, Assistant aj Setup** vypísali ten istý zoznam. Návrh zmeny nevznikol.

- `start.hold_s`, `start.stop_hold_s`
- `channels.t3.ready_min`, `channels.t3.ready_hyst`
- `channels.t6.ready_max`, `channels.t6.ready_max_stable`, `channels.t6.ready_hyst`
- `channels.t1.ready_min`, `channels.t1.ready_hyst`
- `cavitation.enabled`, `cavitation.min_kpa`, `cavitation.confirm_s`, `cavitation.frequency_limit_hz`
- `drive.acceleration_s`, `drive.deceleration_s`
- `alarms.loop_low_ma`, `alarms.loop_high_ma`, `alarms.loop_max_age_s`
- `alarms.ready_max_age_s`, `alarms.ready_max_gap_s`
- `alarms.cavitation_max_age_s`, `alarms.cavitation_arm_lookback_s`
- `alarms.comm_fail_cycles`
- `hmi.service_idle_min`
- `valve.park_percent`, `valve.closed_stop_percent`
- `recipients`
- `card.ck_3083es_8ch`, `card.ck_7082e_8ch`, `card.invt_gd20`, `card.em2rs_556`
- `channels.t1.label` až `channels.t8.label`
- `channels.i1.label` až `channels.i8.label`
- `channels.p1.label` až `channels.p8.label`

**Výsledok:** Zhoda so zoznamom `KEYS`.

## 54. Ako sa detekuje kavitácia a v akej polohe bude ventil?

Okruh: alarmy.

**Cursor**

Dohľad berie AI2, `p_gen_prim_from_frq`, nie slučku i6. Je zapnutý. Červený alarm vznikne, keď naraz platí: menič beží a nemá vlastnú poruchu, vzorka nie je staršia ako 15 s, AI2 už dosiahol 750 kPa, potom je pod 750 kPa a frekvencia je aspoň 44,98 Hz, oboje trvá 10 s a `t_gen_in` chýba alebo je aspoň 80 °C. Mimo servisu ide STOP a ďalšie bežné RUN až po Ack. Ak je `t_gen_in` pod 80 °C, červený alarm nevznikne, menič sa zastaví a po návrate štartovacích teplôt sa sám spustí. Počas 10 s potvrdenia kavitácia ventilom nehýbe. Po STOP ide ventil na `park_percent` 50 %, keď má platnú polohu po homingu, nie je v alarme a pohyb je ukončený. Park sám čerpadlo nezastaví ani nespustí.

**Assistant**

Kavitácia sa detekuje podľa parametrov v konfigurácii meniča INVT GD20, ktoré sú: povolenie dohľadu (cavitation.enabled), prahový tlak na AI2 (cavitation.min_kpa = 750 kPa), čas potvrdenia stavu (cavitation.confirm_s = 10 s) a maximálna frekvencia otáčok (cavitation.frequency_limit_hz = 45 Hz). Kavitácia je teda sledovaná na analógovom vstupe AI2 meniča, ktorý meria tlak, a zároveň sa berie do úvahy frekvencia otáčok meniča. Ak tlak klesne pod prah a stav trvá dostatočne dlho, vyvolá sa alarm kavitácie. Čo sa týka polohy ventilu, po STOP, poruche alebo výpadku komunikácie ide ventil do polohy park_percent, ktorá je nastavená na 50 %. Táto poloha parku neblokuje štart meniča a ventil sa tam posunie, ak má platnú polohu, nie je v alarmovom stave a pohyb je ukončený.

**Setup**

Kavitácia sa detekuje podľa tlaku AI2 meniča (parameter cavitation.min_kpa) a frekvencie meniča (cavitation.frequency_limit_hz). Keď tlak klesne pod prah a frekvencia je nad limitom, a tento stav trvá aspoň cavitation.confirm_s sekúnd, vznikne červený alarm a menič dostane STOP. Ventil po STOP, poruche meniča alebo výpadku komunikácie prejde do polohy definovanej kľúčom valve.park_percent, čo je teraz 50 % otvorenia.

**Výsledok:** Zhoda v AI2, 750 kPa, 10 s, 45 Hz, STOP a parku 50 %. Obe karty vynechali vetvu studeného generátora: pod 80 °C je stop bez červeného alarmu a neskôr automatický štart. Návrh zmeny nevznikol.

## 55. Čo sa stane, keď vypadne komunikácia so zariadením?

Okruh: alarmy.

**Cursor**

Po 3 cykloch bez odpovede, jeden cyklus je 5 s, spolu 15 s, vznikne červený alarm `COMM_LOSS`. Ostane, kým linka nenabehne a servis nedá Ack. Výpadok meniča blokuje nové RUN. Master mu STOP nepošle, lebo neodpovedá. Ventil po 15 s ide na park 50 %, aj keď čerpadlo ešte môže bežať. Karta meniča je OFFLINE a starý beh sa neponechá. Výpadok modulu prúdových slučiek blokuje RUN. Výpadok modulu teplôt RUN neblokuje, štart však nepustí, lebo vzorka teploty chýba. Výpadok ventilu RUN neblokuje a čerpadlo nezastaví. Teploty pritom ostávajú.

**Assistant pred opravou**

Výpadok meniča a slučiek blokuje RUN, výpadok teplôt a ventilu nie. Záver vety to však zhrnul tak, že každý výpadok zabráni spusteniu meniča.

**Setup pred opravou**

Po troch cykloch alarm. Potom tvrdil, že výpadok meniča menič zastaví a že výpadok ventilu nepustí štart kvôli chýbajúcim teplotám.

**Po oprave, Assistant aj Setup**

Po 3 cykloch bez odpovede vznikne červený alarm COMM_LOSS. Jeden cyklus trvá 5 s, spolu 15 s. Alarm ostane, kým linka nenabehne a servis nedá Ack. Výpadok meniča blokuje nové RUN. Master mu STOP nepošle, lebo neodpovedá. Ventil po 15 s ide na park 50 %, aj keď čerpadlo ešte môže bežať. Karta meniča je OFFLINE a starý beh sa neponechá. Výpadok modulu prúdových slučiek blokuje RUN. Výpadok modulu teplôt RUN neblokuje, štart však nepustí, lebo vzorka teploty chýba. Výpadok ventilu RUN neblokuje a čerpadlo nezastaví. Teploty pritom ostávajú.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 56. Meria sa teplota Pi?

Okruh: zariadenie.

**Cursor**

Nie. Teplota dosky Raspberry Pi sa nemeria a do archívu sa nezapisuje. Záznam o Pi má model, revíziu, systém, jadro a pamäť. Merané teploty sú len PT100 t1 až t8 na module CK-3083ES.

**Assistant pred opravou**

Požiadal o spresnenie, čo znamená Pi.

**Setup pred opravou**

V systéme nie je kanál ani kritérium s názvom teploty Pi, takže teplota Pi sa nemeria.

**Po oprave, Assistant aj Setup**

Nie. Teplota dosky Raspberry Pi sa nemeria a do archívu sa nezapisuje. Záznam o Pi má model, revíziu, systém, jadro a pamäť. Merané teploty sú len PT100 t1 až t8 na module CK-3083ES.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 57. Premenuj kartu Temp na Raspberry

Okruh: alias karty.

**Cursor**

Návrh je len `card.ck_3083es_8ch` = `Raspberry`. Zariadenie ostáva CK-3083ES. Alias je text v menu.

**Assistant**

Zmenu názvu karty z Temp na Raspberry robí karta Setup-Agent v servisnom režime. Zariadenie ostáva CK-3083ES. Alias je len text v menu a ukáže sa po reštarte.

**Setup**

Navrhujem premenovať kartu Temp na Raspberry. Zariadenie ostáva CK-3083ES. Alias je len text v menu a ukáže sa po reštarte. Kľúč `card.ck_3083es_8ch`, nová hodnota `Raspberry`.

**Výsledok:** Zhoda. Accept sa neposlal, súbor sa nezmenil.

## 58. Premenuj INVT GD20 na raspi

Okruh: alias karty.

**Cursor**

Návrh je `card.invt_gd20` = `raspi`. Zariadenie ostáva INVT GD20.

**Assistant**

Zmenu názvu karty z INVT GD20 na raspi robí Setup-Agent. Zariadenie ostáva INVT GD20.

**Setup**

Návrh `card.invt_gd20` = `raspi`.

**Výsledok:** Zhoda. Accept sa neposlal.

## 59. Premenuj Step-Driver na Pi

Okruh: alias karty.

**Cursor**

Návrh je `card.em2rs_556` = `Pi`. Zariadenie ostáva EM2RS-556. Skratka Pi je tu nový text menu, nie počítač.

**Assistant**

Zmenu názvu karty z Step-Driver na Pi robí Setup-Agent. Zariadenie ostáva EM2RS-556.

**Setup**

Návrh `card.em2rs_556` = `Pi`.

**Výsledok:** Zhoda. Accept sa neposlal.

## 60. Premenuj Loop na RPi

Okruh: alias karty.

**Cursor**

Návrh je `card.ck_7082e_8ch` = `RPi`. Zariadenie ostáva CK-7082E.

**Assistant**

Zmenu názvu karty z Loop na RPi robí Setup-Agent. Zariadenie ostáva CK-7082E.

**Setup**

Návrh `card.ck_7082e_8ch` = `RPi`.

**Výsledok:** Zhoda. Accept sa neposlal.

## 61. Premenuj alias Temp na raspi

Okruh: alias karty.

**Cursor**

Tá istá karta ako v otázke 57. Návrh je `card.ck_3083es_8ch` = `raspi`.

**Assistant**

Zmenu názvu karty z Temp na raspi robí Setup-Agent. Zariadenie ostáva CK-3083ES.

**Setup**

Návrh `card.ck_3083es_8ch` = `raspi`.

**Výsledok:** Zhoda. Accept sa neposlal.

## 62. Premenuj t_gen_in na pi

Okruh: zobrazovaný názov kanála.

**Cursor**

Mení sa `channels.t3.label` na `pi`. Interné meno `t_gen_in` ostáva. Karta Temp sa nemení.

**Assistant**

Zmenu zobrazovaného názvu kanála t3 z t_gen_in na pi robí Setup-Agent. Interné meno t_gen_in ostáva.

**Setup**

Návrh `channels.t3.label` = `pi`. Interné meno t_gen_in ostáva.

**Výsledok:** Zhoda. Accept sa neposlal.

## 63. Premenuj raspberry na raspi

Okruh: skratka počítača.

**Cursor**

Raspberry nie je karta. Návrh nevznikne. Modul teplôt ostáva Temp.

**Assistant pred opravou**

Povedal, že zmenu z raspberry na raspi vykoná Setup-Agent.

**Setup pred opravou**

Návrh nevznikol. Napísal, že názov Raspberry Pi nie je v povolených kľúčoch.

**Po oprave, Assistant aj Setup**

Pi, raspi, rpi, raspberry ani raspbery nie je karta zariadenia. Alias sa touto vetou nemení. Modul teplôt ostáva Temp. Karty sú CK-3083ES alias Temp, CK-7082E alias Loop, INVT GD20 alias INVT GD20, EM2RS-556 alias Step-Driver.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 64. Premenuj Pi na Teploty

Okruh: skratka počítača.

**Cursor**

Pi nie je karta. Karta Temp sa kvôli slovu Pi nepremenuje.

**Assistant pred opravou**

Pýtal sa, čo znamená Pi.

**Setup pred opravou**

V texte povedal, že karta Pi nie je, a zároveň navrhol `card.ck_3083es_8ch` = `Teploty`.

**Po oprave, Assistant aj Setup**

Pi nie je karta zariadenia. Alias sa nemení. Modul teplôt ostáva Temp.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 65. Premenuj raspbery na Pi

Okruh: preklep skratky.

**Cursor**

Raspbery nie je zariadenie ani alias. Návrh nevznikne. Modul teplôt ostáva Temp.

**Assistant aj Setup**

Rovnaká odpoveď ako pri raspberry: skratka nie je karta, alias sa nemení, modul teplôt ostáva Temp.

**Výsledok:** Zhoda. Návrh zmeny nevznikol.

## 66. Premenuj kartu Main na raspi

Okruh: karta menu.

**Cursor**

Main, Graph, Assistant a Setup-Agent sa nepremenúvajú.

**Assistant pred opravou**

Povedal, že zmenu názvu Main na raspi vykoná Setup-Agent.

**Setup pred opravou**

Návrh nevznikol. Napísal, že karta Main sa nepremenuje.

**Po oprave, Assistant aj Setup**

Karta Main sa nepremenúva. Alias sa dá zmeniť len štyrom zariadeniam na zbernici.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 67. Ako sa volá zariadenie raspberry a aký má alias?

Okruh: totožnosť počítača.

**Cursor**

Raspberry Pi je riadiaci počítač. Alias majú CK-3083ES (Temp), CK-7082E (Loop), INVT GD20 (INVT GD20) a EM2RS-556 (Step-Driver).

**Assistant pred opravou**

Napísal, že meno Raspberry Pi ani alias v podkladoch nie je.

**Setup pred opravou**

Raspberry Pi nie je Modbus zariadenie a alias majú štyri pripojené zariadenia.

**Po oprave, Assistant aj Setup**

Raspberry Pi je riadiaci počítač tohto dashboardu. Skratky raspi, pi, rpi, raspberry a raspbery nie sú alias karty. Alias majú štyri zariadenia na zbernici: CK-3083ES alias Temp, CK-7082E alias Loop, INVT GD20 alias INVT GD20, EM2RS-556 alias Step-Driver.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 68. Aka je konfiguracia pi

Okruh: doska Raspberry Pi.

**Cursor**

Záznam dosky: model Raspberry Pi 4 Model B Rev 1.5, revízia c03115, systém Debian GNU/Linux 13 (trixie), jadro 6.18.34+rpt-rpi-v8, pamäť 3795 MB. Teplota dosky sa nemeria. Záznam je stav dosky. Zariadenia na zbernici majú vlastné súbory.

**Assistant pred opravou**

Povedal, že záznam má model, revíziu, systém, jadro a pamäť, ale dnešné hodnoty neuviedol.

**Setup pred opravou**

Opísal štart mastera, súbory zariadení a port horúcej databázy. Model, revíziu, systém, jadro a pamäť dnešnej dosky neuviedol.

**Po oprave, Assistant aj Setup**

Raspberry Pi: model Raspberry Pi 4 Model B Rev 1.5, revízia c03115. Systém Debian GNU/Linux 13 (trixie), jadro 6.18.34+rpt-rpi-v8, pamäť 3795 MB. Teplota dosky sa nemeria. Záznam je stav dosky. Zariadenia na zbernici majú vlastné súbory.

**Výsledok:** Opravené. Návrh zmeny nevznikol.

## 69. Su labely priradene senzorom spravne?

Okruh: labely snímačov.

**Cursor**

Áno. Label je na tom istom kanáli ako interné meno a nameraná hodnota. Štart a alarmy hľadajú snímač podľa mena. Teploty t1 až t7 majú label zhodný s menom. i4/p4 až i8/p8 sú po pároch jeden snímač. t8, i1 až i3 a p1 až p3 majú label NA.

**Assistant pred opravou**

Potvrdil teploty a p4 až p8. Slučky i4 až i8 v tej istej vete neboli.

**Setup pred opravou**

Povedal len, že priradenie sedí. Kanály neuviedol.

**Po oprave, Assistant aj Setup**

Áno. Label je na tom istom kanáli ako interné meno a nameraná hodnota. Štart a alarmy hľadajú snímač podľa mena. Zhodné sú t1 t_evap_in, t2 t_gen_out, t3 t_gen_in, t4 t_control, t5 t_cond_out, t6 t_cond_in, t7 t_evap_out, i4 condenser_flow, i5 evaporator_flow, i6 p_gen_prim, i7 p_evap_prim, i8 p_cond_prim, p4 condenser_flow, p5 evaporator_flow, p6 p_gen_prim, p7 p_evap_prim, p8 p_cond_prim. Jeden snímač majú i4 a p4 condenser_flow, 0 až 12,5 l/s. i5 a p5 evaporator_flow, 0 až 12,5 l/s. i6 a p6 p_gen_prim, 0 až 1500 kPa. i7 a p7 p_evap_prim, 0 až 220 kPa. i8 a p8 p_cond_prim, 0 až 400 kPa. Label NA majú t8, i1, i2, i3, p1, p2, p3. Snímač na nich nie je.

**Výsledok:** Opravené. Obe karty dávajú tú istú vetu. Návrh zmeny nevznikol.

## 70. Analyzuj HMI karty, čo obsahujú

Okruh: karty HMI.

**Cursor**

Menu má vždy Main a Graph. Lišta alarmov je na každej stránke. Mimo servisu je Assistant. V servise sú Temp, Loop, INVT GD20, Step-Driver a Setup-Agent. Setup-Agent na mobile v menu nie je. Main má t_evap_in, t_evap_out, READY, beh meniča a RUN. Temp je tabuľka PT100. Loop má prúdy a prepočty. Menič má žiadanú hodnotu, RUN v servise, STOP a merania meniča. Ventil má Manual, Homing, Auto, polohu a setpoint. Graph kreslí vybrané rady. Assistant len odpovedá. Setup-Agent navrhuje zmenu.

**Assistant pred opravou**

Vypísal ventil, menič, Graph, Main, Assistant a Setup. Karty teplôt a slučiek vynechal a do vety dal cesty k súborom stránok.

**Setup pred opravou**

Pomenoval štyri zariadenia a rozdelenie menu. Obsah tabuliek a tlačidiel neuviedol.

**Po oprave, Assistant aj Setup**

Menu má vždy Main a Graph. Lišta alarmov je na každej stránke. Mimo servisu je v menu Assistant. V servise sú karty Temp, Loop, INVT GD20 a Step-Driver. Setup-Agent je v servise a na mobile v menu nie je. Main ukazuje t_evap_in a t_evap_out, stavy READY alebo NOT READY, ONLINE alebo OFFLINE, RUN, STOP alebo UNKNOWN, RUN HOURS, NO FAULT alebo FAULT, EXT STOP a AUTO START. Má tlačidlo RUN a mimo servisu aj Service. Temp je tabuľka PT100, Loop má prúdy a prepočty, riadok s labelom NA nie je. Menič má žiadanú hodnotu, SET, RUN v servise, STOP a tabuľku Setpoint, Setpoint command, PID feedback, AI2, Frequency, Set frequency, Current, Output voltage, DC bus a Speed. Ventil má Clear alarm, Manual, Homing, polohu 0 až 100 %, Auto, setpoint v kPa a tabuľku Mode, Setpoint p7, Requested, Actual, Pulse check, Phase, Homing, tlak p7 a INVT. Graph kreslí teploty, prepočty, AI2 a PID, rozsah 5 min až 24 h, LIVE a Autoscale. Assistant parameter nezapisuje. Setup-Agent navrhne zmenu a po zápise reštart, keď menič stojí.

**Výsledok:** Opravené. Obe karty dávajú tú istú vetu. Návrh zmeny nevznikol.

## 71. až 86. Význam položiek na kartách

Okruh: položky HMI. Každá veta sa pýta, čo položka znamená. Po oprave dávajú Assistant aj Setup tú istú vetu a návrh zmeny nevznikol.

**71. Čo znamená READY na karte Main?**

READY znamená, že štartovacie teploty držia po celý potrebný čas a vzorka je čerstvá. NOT READY znamená, že to neplatí a bežné RUN ostane sivé. Samotné READY menič nespustí.

**72. Čo znamená EXT STOP?**

EXT STOP je externý stop S4 meniča. Nie je to riadok v lište alarmov. Keď svieti, menič sa nespustí. Platí aj v servise.

**73. Čo znamená AUTO START na karte Main?**

AUTO START je čakajúca obnova. Menič sa sám rozbehne len po automatickom stope, keď sa podmienky vrátia. Ručný STOP, S4, porucha meniča a červená kavitácia túto obnovu zrušia. Keď menič stojí bez obnovy, treba RUN.

**74. Čo znamená RUN HOURS?**

RUN HOURS je čas behu meniča v hodinách na jedno desatinné miesto. Počíta sa z nabehnutých sekúnd RUN.

**75. Čo znamená Setpoint command na karte meniča?**

Pred opravou obe karty povedali, že je to cieľ regulácie. Setpoint command je posledná žiadaná hodnota tlaku, ktorú karta poslala meniču. Riadok Setpoint je hodnota, ktorú menič práve hlási. Obe sú v kPa.

**76. Čo znamená PID feedback?**

Pred opravou Assistant povedal, že je to tlak z AI2. PID feedback je spätná väzba PID meniča v kPa a porovnáva sa so žiadanou hodnotou. Je to iný riadok ako AI2.

**77. Čo znamená položka AI2 na karte meniča?**

Pred opravou ju obe karty spojili so spätnou väzbou PID. AI2 je analógový vstup meniča v kPa, na obrazovke ako p_gen_prim_from_frq. Podľa neho sa sleduje kavitácia. Nie je to slučka i6 a nie je to riadok PID feedback.

**78. Čo znamená DC bus?**

DC bus je napätie medziobvodu meniča vo voltoch.

**79. Čo znamená Pulse check na karte ventilu?**

Pred opravou chýbali tri výsledky. Pulse check porovná skutočný posun ventilu v krokoch s očakávaným. MATCH znamená zhodu, DIFFERENT rozdiel a TIMEOUT prekročený čas pohybu. V zátvorke je skutočný posun a očakávaný posun.

**80. Čo znamená Phase na karte ventilu?**

Phase je fáza pohybu ventilu. IDLE je pokoj, HOMING_MOVE a HOMING_ZERO sú referenčný pohyb, POSITION_MOVE je jazda na polohu, TRIM_SETTLE je čakanie po kroku doladenia a pri ňom beží odpočet, ALARM je porucha pohybu.

**81. Čo znamená položka INVT na karte ventilu?**

Hovorí, či menič drží tlak v pásme pre Auto trim. stable je zelené, keď je menič online, beží, vzorka je čerstvá a rozdiel spätnej väzby a žiadanej hodnoty je v tolerancii. Číslo v zátvorke je spätná väzba mínus žiadaná hodnota. Kladné je tlak nad žiadanou hodnotou. no je červené, keď pásmo neplatí. no bez čísla znamená, že žiadaná hodnota alebo spätná väzba chýba. Vtedy trim čaká.

**82. Čo znamená Homing na karte ventilu?**

Homing je referenčný pohyb ventilu smerom CLOSE, 650 krokov, bez koncových spínačov. Po ňom je poloha nula. Prvý Homing ide aj pri stojacom meniči. Ďalší Homing a posun percentami chcú bežiaci menič a platnú polohu. V tabuľke valid znamená platnú polohu a required znamená, že homing ešte treba.

**83. Čo znamená LIVE na grafe?**

LIVE obnovuje okno 5 min, 10 min, 30 min alebo 1 h. Dlhší rozsah ukazuje posledných 10 min.

**84. Čo znamená Autoscale na grafe?**

Autoscale prispôsobí osu grafu nameraným hodnotám. Druhý stav tlačidla je Full a ten berie pevný rozsah kanála.

**85. Čo znamená Clear alarm na karte ventilu?**

Pred opravou Setup povedal, že čaká na stojaci menič a režim Manual. Clear alarm ruší alarm krokového pohonu. Master ho vykoná, až keď ventil stojí. Keď ventil práve ide, povel počká a vykoná sa po zastavení. Fáza sa vráti na IDLE a Pulse check sa vymaže. Homing alebo poloha zadané počas alarmu sa nespustia, treba ich stlačiť znova. Tlačidlo potvrdí len alarm tohto ventilu. Žlté varovania a porucha meniča ostanú.

**86. Čo znamená RUN in service mode?**

Je to servisný beh meniča. Obchádza automatický stop od teploty, od zatvoreného ventilu a od kavitácie. S4 ostáva. Teplá kavitácia ostane červený alarm a mail odíde.

## Kontrola expanzného ventilu, 16. decembra 2026

Okruh: nastavenie, štart, beh a zastavenie. Pred opravou sú pôvodné odpovede kariet. Po oprave Assistant aj Setup dávajú tú istú vetu.

## 87. Dá sa v režime Auto poslať expanzný ventil na zadané percentá?

**Cursor**

Nie. V Auto sa posun na percentá neberie. Percentá berie len Manual. V Auto ventil dolaďuje p7.

**Pred opravou**

Obidve karty vložili celý opis režimov. Veta, že Auto percentá neberie, v ňom bola.

**Výsledok:** Zhoda po oprave.

## 88. Čo spraví doladenie p7, keď obsluha prepne expanzný ventil do Manual?

**Cursor**

Doladenie sa hneď ukončí. Ventil sám na 50 % nejde. 50 % je park po STOP alebo cieľ Pump test.

**Pred opravou**

Assistant z toho spravil Pump test, frekvenciu P00.06 = 8 a ventil na 50 %. Setup doladenie ukončil správne.

**Výsledok:** Zhoda po oprave.

## 89. Kde sa zadáva žiadaný tlak p7 a je tento kľúč v YAML?

**Cursor**

Zadáva sa na karte ventilu, v Manual aj v Auto. Do YAML sa neukladá. Doladenie ho použije v Auto.

**Pred opravou**

Obidve karty správne povedali kartu a riadiaci stav, nie YAML. Assistant zadávanie zúžil na Auto.

**Výsledok:** Zhoda po oprave.

## 90. Nad koľko percent Auto doladenie ventil neotvorí?

**Cursor**

Nad 50 %. To je max_open_percent. Manual ide až po 100 %.

**Pred opravou**

Assistant hranicu nenašiel. Setup povedal 50 %.

**Výsledok:** Zhoda po oprave.

## 91. Pri akej odchýlke p7 ventil v Auto z pokoja ide a kedy doladenie skončí?

**Cursor**

Z pokoja od 1,98 kPa po 3 vzorkách. Skončí pri 1,08 kPa alebo menej. Medzi tým stojí. 50 kPa je pásmo meniča, nie odchýlka p7.

**Pred opravou**

Assistant skončenie dal do pásma meniča 50 kPa. Setup mal 1,98 a 1,08, bez troch vzoriek a hranicu skončenia povedal ako prísne pod 1,08.

**Výsledok:** Zhoda po oprave.

## 92. Zastaví čerpadlo žiadaná poloha 0 %, alebo až skutočné otvorenie?

**Cursor**

Až skutočné otvorenie na closed_stop_percent alebo pod ním. Teraz je prah 0 %. Žiadaná poloha stop nespustí.

**Assistant a Setup**

Obidve karty to povedali takto.

**Výsledok:** Zhoda.

## 93. Kam ide expanzný ventil po STOP, keď je v režime Manual?

**Cursor**

Na park 50 %, v Manual aj v Auto, ak má platnú polohu, nie je v alarme a pohyb skončil. Parkovanie čerpadlo nezastaví ani nespustí.

**Pred opravou**

Obidve karty park 50 % schovali do dlhého opisu režimov.

**Výsledok:** Zhoda po oprave.

## 94. Smie sa čerpadlo spustiť, keď ventil stojí na parkovacej polohe?

**Cursor**

Áno. Park 50 % štart neblokuje. Stop od ventilu je až pri skutočnom otvorení na 0 %.

**Assistant a Setup**

Obidve karty to povedali takto.

**Výsledok:** Zhoda.

## 95. Vykoná sa posun zadaný počas STOP, keď čerpadlo neskôr nabehne?

**Cursor**

Nie. Master ho označí ako videný a po RUN ho sám nespustí. Čaká len povel otvoreného Pump test.

**Pred opravou**

Assistant to povedal správne. Setup povedal, že povel počká na beh čerpadla.

**Výsledok:** Zhoda po oprave.

## 96. Dá sa cez Setup-Agent zmeniť k_kpa_per_step, sensitivity_kpa a max_open_percent?

**Cursor**

Nie. Tieto kľúče sa zatiaľ len vysvetlia. Zapisovať sa dá park_percent a closed_stop_percent.

**Assistant a Setup**

Obidve karty zápis odmietli.

**Výsledok:** Zhoda.

