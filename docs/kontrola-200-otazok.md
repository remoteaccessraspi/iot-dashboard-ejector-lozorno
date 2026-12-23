# Kontrola vlastností systému: otázky a overené odpovede

Stav k 2026-12-23. Otázok: 269, odpovedí potvrdených kódom: 269.

Každá odpoveď má spustiteľnú kontrolu v `tests/system_questions/`. Kontrola číta skutočné YAML,
volá skutočné funkcie alebo spustí scenár nad skutočnou konfiguráciou (kniha alarmov v pamäti, HTTP
klient bez databázy, bez mailu a bez Modbus zbernice). Keď sa kód alebo YAML zmení a odpoveď prestane
platiť, test `tests/test_system_questions.py` spadne.

Obnovenie tohto súboru: `.venv/bin/python -m tests.system_questions.render`.

## Prehľad

| Oblasť | Otázok | Potvrdených |
| --- | ---: | ---: |
| Zbernica a zariadenia | 14 | 14 |
| Teploty CK-3083ES | 11 | 11 |
| Prúdové slučky CK-7082E | 13 | 13 |
| Štart a pripravenosť | 35 | 35 |
| Alarmy a mail | 21 | 21 |
| Kavitácia | 11 | 11 |
| Menič INVT GD20 | 40 | 40 |
| Ventil EM2RS-556 | 32 | 32 |
| HMI a servisná relácia | 21 | 21 |
| HTTP rozhranie | 13 | 13 |
| Testovacie plány | 13 | 13 |
| Agenti Setup a Assistant | 26 | 26 |
| Databáza, archív a služby | 14 | 14 |
| Konfigurácia | 5 | 5 |
| **Spolu** | **269** | **269** |

## Zbernica a zariadenia

**1. Aká fyzická zbernica a aké parametre používa master na čítanie zariadení?**

Odpoveď: Jednu RS485 zbernicu Modbus RTU cez USB prevodník FTDI (port /dev/serial/by-id/usb-FTDI_…), 9600 Bd, bez parity, 1 stop bit.

Zdroj: `config/common.yaml, modbus`. Kontrola: potvrdené.

**2. Ako často master prejde všetky zariadenia (perióda poll cyklu)?**

Odpoveď: Raz za 5 sekúnd. Všetky zariadenia v jednom cykle dostanú ten istý časový údaj.

Zdroj: `common.yaml modbus.poll_period_s, modbus_master.py`. Kontrola: potvrdené.

**3. Aký timeout čakania na odpoveď má Modbus klient?**

Odpoveď: 0,55 s. Keď kľúč v YAML chýba, použije sa rovnaká predvolená hodnota 0,55 s.

Zdroj: `common.yaml modbus.timeout_sec, modbus/client.py`. Kontrola: potvrdené.

**4. Aké slave ID majú jednotlivé zariadenia na zbernici?**

Odpoveď: CK-3083ES (teploty) 2, CK-7082E (prúdové slučky) 3, EM2RS-556 (krokový pohon ventilu) 31 a INVT GD20 (menič) 100.

Zdroj: `config/common.yaml, devices/*.yaml`. Kontrola: potvrdené.

**5. V akom poradí master zariadenia v cykle obsluhuje?**

Odpoveď: Najprv teploty CK-3083ES, potom slučky CK-7082E, potom menič INVT GD20 a nakoniec ventil EM2RS-556. Až po všetkých sa spustí vyhodnotenie alarmov.

Zdroj: `modbus_master.py, main() a service_cycle()`. Kontrola: potvrdené.

**6. Aká pauza je medzi rámcami na zbernici?**

Odpoveď: 0,03 s medzi zariadeniami aj pred zápismi do menič a ventilu.

Zdroj: `modbus_master.py FRAME_DELAY, devices/*.py`. Kontrola: potvrdené.

**7. Má kľúč modbus.method v YAML nejaký účinok?**

Odpoveď: Nie. Klient je vždy Modbus RTU, kľúč Python nečíta a v súbore je označený ako neaktívny.

Zdroj: `common.yaml, modbus/client.py`. Kontrola: potvrdené.

**8. Čo urobí master, keď sériový port pri štarte nie je dostupný?**

Odpoveď: Opakuje otvorenie portu každých 5 sekúnd, kým sa USB prevodník neobjaví (štart po bootе alebo po opätovnom zapojení).

Zdroj: `modbus/client.py wait_for_client`. Kontrola: potvrdené.

**9. Čo sa stane, keď niektoré zariadenie pri čítaní vyhodí výnimku?**

Odpoveď: Zapíše sa ako zlyhanie komunikácie tohto zariadenia a klient sa 3-krát pokúsi o opätovné pripojenie portu.

Zdroj: `modbus_master.py reconnect_client, service_cycle`. Kontrola: potvrdené.

**10. Chyba pri zápise do databázy: počíta sa ako výpadok zbernice?**

Odpoveď: Nie. Zariadenie vráti DB_WRITE_FAILED a master pri ňom nenahlási zlyhanie komunikácie, takže COMM_LOSS by nepravdivo hlásil poruchu zbernice.

Zdroj: `modbus_master.py service_cycle, devices/base_device.py`. Kontrola: potvrdené.

**11. Čo sa stane s celým cyklom, keď sa nedá obnoviť spojenie s databázou?**

Odpoveď: Cyklus sa vynechá: zariadenia sa nepýtajú a vyhodnotenie alarmov nebeží. Pri ďalšom cykle sa pripojenie skúša znova.

Zdroj: `modbus_master.py service_cycle/reopen_db`. Kontrola: potvrdené.

**12. Ktoré zariadenie zapisuje tabuľku temperature a ktoré tabuľky current_loop a conversion_table?**

Odpoveď: CK-3083ES zapisuje temperature (ts, t1–t8). CK-7082E zapisuje current_loop (prúdy i1–i8) a conversion_table (prepočet p1–p8 s odkazom current_loop_id).

Zdroj: `devices/ck_3083es_8ch.py, ck_7082e_8ch.py`. Kontrola: potvrdené.

**13. Prečo je converter vypnutý a kto robí prepočet prúdov na tlak a prietok?**

Odpoveď: Prepočet robí priamo master (CK-7082E zariadenie v každom cykle). Samostatný converter je vypnutý (features.converter: false), inak by vznikali duplicitné riadky.

Zdroj: `common.yaml features, ck_7082e_8ch.py`. Kontrola: potvrdené.

**14. Čo robí call_with_fallback a prečo existuje?**

Odpoveď: Volá čítanie registrov s rôznymi názvami parametra adresy zariadenia (device_id, unit, slave, pozične), aby kód fungoval s pymodbus 2.x aj 3.x.

Zdroj: `modbus/compat.py`. Kontrola: potvrdené.

## Teploty CK-3083ES

**15. Koľko teplotných kanálov má modul CK-3083ES a ako sa volajú?**

Odpoveď: Osem PT100 kanálov: t1 t_evap_in, t2 t_gen_out, t3 t_gen_in, t4 t_control, t5 t_cond_out, t6 t_cond_in, t7 t_evap_out a t8 (nepoužitý).

Zdroj: `ck_3083es_8ch.yaml channels`. Kontrola: potvrdené.

**16. Ktorý teplotný kanál nie je pripojený a ako sa na HMI skryje?**

Odpoveď: t8. Má zobrazovaný názov NA a riadok s názvom NA HMI nezobrazí.

Zdroj: `ck_3083es_8ch.yaml t8, app.py _hmi_label/_name_is_na`. Kontrola: potvrdené.

**17. Aké registre a mierku používa čítanie teplôt?**

Odpoveď: Čítanie holding registrov od adresy 2, 8 registrov, so znamienkom, mierka 0,1 °C na jednotku.

Zdroj: `ck_3083es_8ch.yaml modbus.registers`. Kontrola: potvrdené.

**18. Ako sa v databáze zobrazí kanál, ktorý modul hlási hodnotou −999?**

Odpoveď: Ako NULL (nepoužiteľná hodnota). Hodnota −999 sa do štatistík ani do grafu nepočíta.

Zdroj: `ck_3083es_8ch.py, app.py _valid_temperature`. Kontrola: potvrdené.

**19. Prečíta sa správne záporná teplota?**

Odpoveď: Áno. Registre sú so znamienkom (signed), takže raw 65436 znamená −10,0 °C.

Zdroj: `ck_3083es_8ch.py`. Kontrola: potvrdené.

**20. Čo urobí zariadenie, keď modul vráti iný počet registrov, než sa čakalo?**

Odpoveď: Čítanie sa pokladá za zlyhanie: nič sa nezapíše do databázy a zariadenie vráti False (počíta sa do výpadku komunikácie).

Zdroj: `ck_3083es_8ch.py`. Kontrola: potvrdené.

**21. Ako sa volá karta s teplotami a odkiaľ sa berie jej názov?**

Odpoveď: Predvolene Temp. Názov je alias ck_3083es_8ch.alias v YAML a Setup-Agent ho vie premenovať (najviac 24 znakov).

Zdroj: `ck_3083es_8ch.yaml alias, app.py card_alias`. Kontrola: potvrdené.

**22. Na ktoré kanály teplôt sa viažu štartovacie a stop hranice?**

Odpoveď: Na t1 t_evap_in (ready_min 18), t3 t_gen_in (ready_min 80) a t6 t_cond_in (ready_max 28, ready_max_stable 30). Kanály t2, t4, t5 a t7 hranice nemajú.

Zdroj: `ck_3083es_8ch.yaml channels`. Kontrola: potvrdené.

**23. Aké hysterézie majú teplotné kanály?**

Odpoveď: t_evap_in, t_gen_in aj t_cond_in majú ready_hyst 1 °C.

Zdroj: `ck_3083es_8ch.yaml channels`. Kontrola: potvrdené.

**24. Ako sú teploty zoskupené na karte Temp?**

Odpoveď: Evaporator: t_evap_in, t_evap_out, t_control. Generator: t_gen_in, t_gen_out. Condenser: t_cond_in, t_cond_out.

Zdroj: `static/js/main.js TEMP_GROUPS`. Kontrola: potvrdené.

**25. Aká je jednotka teplotných kanálov?**

Odpoveď: Stupne Celzia (°C) pre všetkých osem kanálov okrem nepoužitého t8, ktorý jednotku nemá.

Zdroj: `ck_3083es_8ch.yaml`. Kontrola: potvrdené.

## Prúdové slučky CK-7082E

**26. Aké prúdové vstupy modul CK-7082E sníma a čo znamenajú?**

Odpoveď: i4 condenser_flow, i5 evaporator_flow (prietoky), i6 p_gen_prim, i7 p_evap_prim a i8 p_cond_prim (tlaky). i1 až i3 sú nepoužité.

Zdroj: `ck_7082e_8ch.yaml channels`. Kontrola: potvrdené.

**27. Podľa akého vzorca sa prúd 4–20 mA prepočíta na tlak alebo prietok?**

Odpoveď: p = a + (i − 4) · (b − a) / 16, kde a je hodnota pri 4 mA a b hodnota pri 20 mA. Napríklad 12 mA pri rozsahu 0–1500 kPa je 750 kPa.

Zdroj: `ck_7082e_8ch.yaml conversion, ck_7082e_8ch.py compute_converted`. Kontrola: potvrdené.

**28. Aké rozsahy majú prepočítané kanály?**

Odpoveď: p4 a p5 (prietoky) 0–12,5 l/s, p6 p_gen_prim 0–1500 kPa, p7 p_evap_prim 0–220 kPa, p8 p_cond_prim 0–400 kPa.

Zdroj: `ck_7082e_8ch.yaml conversion.channels`. Kontrola: potvrdené.

**29. Čo sa vypočíta, keď je prúd pod 3,5 mA?**

Odpoveď: Nič, výsledok je prázdny (NULL). Pod alarms.loop_low_ma sa kanál pokladá za odpojený alebo chybný, nie za fyzikálnu hodnotu.

Zdroj: `ck_7082e_8ch.py compute_converted`. Kontrola: potvrdené.

**30. Čo sa vypočíta pri prúde medzi 3,5 a 4 mA?**

Odpoveď: Prúd sa zarovná na 4 mA, takže výsledok je dolná hodnota rozsahu (a). Pri 3,8 mA na kanáli 0–1500 kPa je to 0 kPa.

Zdroj: `ck_7082e_8ch.py compute_converted`. Kontrola: potvrdené.

**31. Čo sa vypočíta pri prúde nad 20 mA?**

Odpoveď: Prúd sa zarovná na 20 mA a výsledok je horná hodnota rozsahu (b). Pri 20,5 mA na kanáli 0–400 kPa je to 400 kPa.

Zdroj: `ck_7082e_8ch.py compute_converted`. Kontrola: potvrdené.

**32. Ako sa prepočítajú nepoužité kanály p1 až p3?**

Odpoveď: Majú zástupný rozsah a=4, b=20, takže len prepíšu mA na seba samé. Pri zapojení snímača treba nastaviť skutočný rozsah.

Zdroj: `ck_7082e_8ch.yaml conversion.channels p1–p3`. Kontrola: potvrdené.

**33. Aké registre a mierku používa čítanie prúdových slučiek?**

Odpoveď: Holding registre od adresy 96, 8 kusov, so znamienkom, mierka 0,001 (raw 12000 je 12,0 mA).

Zdroj: `ck_7082e_8ch.yaml modbus.registers`. Kontrola: potvrdené.

**34. Čo presne zapíše jedno čítanie slučiek do databázy?**

Odpoveď: Najprv riadok prúdov i1–i8 do current_loop, potom riadok prepočtov p1–p8 do conversion_table s odkazom na id riadka prúdov. Nepripojené alebo príliš nízke kanály majú v p NULL.

Zdroj: `ck_7082e_8ch.py`. Kontrola: potvrdené.

**35. Ktoré prúdové kanály sú pod dohľadom alarmu rozsahu?**

Odpoveď: i6, i7 a i8 (p_gen_prim, p_evap_prim, p_cond_prim), podľa alarms.loop_channels. Prietoky i4 a i5 sa nekontrolujú.

Zdroj: `common.yaml alarms.loop_channels`. Kontrola: potvrdené.

**36. Aké hranice prúdu spúšťajú alarm slučky?**

Odpoveď: Pod 3,5 mA alebo nad 21,0 mA. Presne 3,5 aj presne 21,0 mA ešte sú v poriadku.

Zdroj: `common.yaml alarms, alarms/book.py`. Kontrola: potvrdené.

**37. Ako stará môže byť vzorka slučiek, aby ju alarm ešte vyhodnotil?**

Odpoveď: Najviac 10 sekúnd (alarms.loop_max_age_s). Staršiu vzorku vyhodnotenie ignoruje.

Zdroj: `common.yaml alarms.loop_max_age_s, alarms/book.py`. Kontrola: potvrdené.

**38. Je prepočet slučky pod 3,5 mA závislý od nastavenia alarmu?**

Odpoveď: Áno. Prah 3,5 mA je ten istý kľúč alarms.loop_low_ma. Master ho posiela zariadeniu, takže pod ním nepočíta tlak ani prietok na žiadnom z kanálov p1–p8.

Zdroj: `common.yaml komentár, modbus_master.py`. Kontrola: potvrdené.

## Štart a pripravenosť

**39. Aké dve teploty rozhodujú, či sa smie spustiť čerpadlo?**

Odpoveď: Iba t_gen_in (vstup do generátora) a t_cond_in (vstup do kondenzátora). Ostatné kanály podmienku štartu nemenia.

Zdroj: `ready.py READY_CHANNELS`. Kontrola: potvrdené.

**40. Od akej teploty generátora je štart povolený?**

Odpoveď: Od 81 °C (ready_min 80 plus hysteréza 1). Pri 80,9 °C ešte nie.

Zdroj: `ck_3083es_8ch.yaml t3, ready.py channel_in_limit`. Kontrola: potvrdené.

**41. Do akej teploty vstupu do kondenzátora je štart povolený?**

Odpoveď: Pod 27 °C (ready_max 28 mínus hysteréza 1). Pri presne 27,0 °C štart ešte nie je povolený.

Zdroj: `ck_3083es_8ch.yaml t6, ready.py channel_in_limit`. Kontrola: potvrdené.

**42. Čo urobí štartová podmienka, keď niektorá z dvoch teplôt chýba (NULL)?**

Odpoveď: Neumožní štart. Chýbajúca hodnota sa berie ako nesplnená podmienka.

Zdroj: `ready.py channel_in_limit`. Kontrola: potvrdené.

**43. Ako dlho musia byť podmienky štartu nepretržite splnené?**

Odpoveď: 120 sekúnd (ck_3083es_8ch.start.hold_s). 120 s stačí, 115 s nie.

Zdroj: `ck_3083es_8ch.yaml start.hold_s, ready.py operation_ready`. Kontrola: potvrdené.

**44. Ako starý môže byť najnovší teplotný vzorok pre štart?**

Odpoveď: Najviac 10 sekúnd (alarms.ready_max_age_s). Vzorka stará 10 s ešte platí, 11 s už nie.

Zdroj: `common.yaml alarms.ready_max_age_s`. Kontrola: potvrdené.

**45. Čo sa stane, keď sa v teplotných vzorkách objaví medzera?**

Odpoveď: Medzera väčšia ako 15 s (ready_max_gap_s) vynuluje odpočet 120 s. Jedno vynechané meranie (medzera presne 15 s) štart nezruší.

Zdroj: `common.yaml alarms.ready_max_gap_s, ready.py`. Kontrola: potvrdené.

**46. Čo sa stane s odpočtom, keď jedna vzorka podmienky nesplní?**

Odpoveď: Odpočet sa vynuluje a musí sa spustiť odznova. Platí len súvislý úsek splnených vzoriek až po dnešok.

Zdroj: `ready.py operation_ready`. Kontrola: potvrdené.

**47. Ak je hold_s rovné 0, kedy je štart povolený?**

Odpoveď: Hneď, ak je najnovšia vzorka čerstvá a teploty sú v poriadku. Odpočet sa nepoužije.

Zdroj: `ready.py operation_ready`. Kontrola: potvrdené.

**48. Čo vráti vyhodnotenie, keď nie je žiadna teplotná vzorka?**

Odpoveď: False (štart nie je povolený).

Zdroj: `ready.py operation_ready`. Kontrola: potvrdené.

**49. Aký chod môže zdržať automatický štart okrem 120 s?**

Odpoveď: Vstup do výparníka t_evap_in: kým je pod dolnou hranicou (stav low) alebo ešte nedržal 120 s nad ňou, automatický štart čaká.

Zdroj: `alarms/book.py _evaporator_blocks_auto_start`. Kontrola: potvrdené.

**50. Od akej teploty generátora sa chod zastaví?**

Odpoveď: Pod 79 °C (ready_min 80 mínus hysteréza 1), po 15 s trvania. Pri 79,0 °C ešte nie.

Zdroj: `ready.py generator_below_stop`. Kontrola: potvrdené.

**51. Ako sa líši „studený generátor“ od zastavenia pre nízku teplotu?**

Odpoveď: Studený generátor je pod 80 °C (bez hysterézy). Používa sa pri kavitácii: studený generátor nie je porucha čerpadla, takže nevznikne alarm.

Zdroj: `ready.py generator_cold, alarms/book.py _observe_cavitation`. Kontrola: potvrdené.

**52. Od akej teploty vstupu do kondenzátora sa chod zastaví?**

Odpoveď: Nad 29 °C (ready_max 28 plus hysteréza 1), po 15 s trvania. Pri 29,0 °C ešte nie.

Zdroj: `ready.py condenser_high`. Kontrola: potvrdené.

**53. Aká je horná hranica kondenzátora, keď je menič stabilný?**

Odpoveď: Nad 31 °C (ready_max_stable 30 plus hysteréza 1). Do 31,0 °C stabilný menič ide ďalej.

Zdroj: `ck_3083es_8ch.yaml t6.ready_max_stable, ready.py`. Kontrola: potvrdené.

**54. Od akej teploty sa kondenzátor považuje za dosť nízky na štart?**

Odpoveď: Pod 27 °C (ready_max mínus hysteréza).

Zdroj: `ready.py condenser_below_start`. Kontrola: potvrdené.

**55. Aké pásmo má vstup do výparníka t_evap_in?**

Odpoveď: Pod 17 °C je stav low (stop), nad 19 °C ok (obnova), medzi 17 a 19 °C vrátane drží predchádzajúci stav (hold).

Zdroj: `ready.py evaporator_band`. Kontrola: potvrdené.

**56. Čo vráti pásmo výparníka, keď chýba teplota?**

Odpoveď: Kanál bez hodnoty, teda nie je ani low, ani ok. Chýbajúca teplota samotná zastavenie nespôsobí.

Zdroj: `ready.py evaporator_band`. Kontrola: potvrdené.

**57. Aká hysteréza sa použije, keď je ready_hyst záporný alebo chýba?**

Odpoveď: Nula. Záporná, prázdna alebo nečíselná hysteréza sa berie ako 0.

Zdroj: `ready.py channel_hyst`. Kontrola: potvrdené.

**58. Môže kanál bez ready_min a ready_max zabezpečiť podmienku štartu?**

Odpoveď: Nie. channel_in_limit vráti pre kanál bez hraníc False.

Zdroj: `ready.py channel_in_limit`. Kontrola: potvrdené.

**59. Čo sa stane s nesprávnymi hodnotami čakacích časov v YAML?**

Odpoveď: Neplatná alebo nekladná hodnota ready_max_age_s a ready_max_gap_s sa nahradí predvolenou (10 s a 15 s). hold_s s neplatným textom sa berie ako 120.

Zdroj: `ready.py _positive_seconds, start_hold_s`. Kontrola: potvrdené.

**60. Aká podmienka sa nevyžaduje, keď servisný režim spúšťa čerpadlo?**

Odpoveď: Servisný chod (alebo otvorený testovací plán) obchádza teplotnú podmienku štartu aj automatické zastavenia; ručný STOP ostáva.

Zdroj: `app.py gd20 run, alarms/book.py _service_run_holds`. Kontrola: potvrdené.

**61. Čo spôsobí automatický stop pre teplotu a čo sa stane potom?**

Odpoveď: Master pošle STOP s zdrojom alarm a zaznamená obnovu (temp_recover). Keď sa teploty vrátia a trvajú, menič sa po odpočte znova sám spustí.

Zdroj: `alarms/book.py _stop_for_*, _recover_temperature`. Kontrola: potvrdené.

**62. Čo sa stane, keď je generátor 15 s pod 79 °C počas chodu?**

Odpoveď: Vznikne varovanie T_GEN_LOW (trieda WARNING, nezamyká a neblokuje chod), master pošle STOP a zapamätá si obnovu po opätovnom ohreve.

Zdroj: `alarms/book.py _observe_generator`. Kontrola: potvrdené.

**63. Zastaví sa chod pri generátore 79,5 °C?**

Odpoveď: Nie. Stop hranica je 79 °C (80 mínus hysteréza 1), takže pásmo 79 až 81 °C chod nezastaví.

Zdroj: `alarms/book.py _observe_generator`. Kontrola: potvrdené.

**64. Zastaví sa chod už po 14 s pod hranicou generátora?**

Odpoveď: Nie, stop_hold_s je 15 s. Po 14 s ešte nič, po 15 s stop.

Zdroj: `ck_3083es_8ch.yaml start.stop_hold_s`. Kontrola: potvrdené.

**65. Čo urobí studený generátor, keď menič nebeží?**

Odpoveď: Varovanie T_GEN_LOW sa zobrazí, ale STOP ani obnova sa nenastavia (nie je čo zastaviť).

Zdroj: `alarms/book.py _observe_generator`. Kontrola: potvrdené.

**66. Čo sa stane pri vstupe do kondenzátora nad 29 °C po 15 s?**

Odpoveď: Varovanie T_COND_HIGH, STOP a obnova po poklese teploty. Chod blokuje len dočasne, nie ako zamknutý alarm.

Zdroj: `alarms/book.py _stop_for_condenser`. Kontrola: potvrdené.

**67. Zastaví sa chod pri kondenzátore presne 29,0 °C?**

Odpoveď: Nie. Hranica je prísne vyššia než 29,0 °C.

Zdroj: `ready.py condenser_high`. Kontrola: potvrdené.

**68. Tolerujú sa vyššie teploty kondenzátora, keď je tlak v pumpe stabilný?**

Odpoveď: Áno. Pri stabilnom meniči (odchýlka PID do 50 kPa) sa stop posúva na 31 °C. Pri 30,5 °C chod pokračuje, pri 31,5 °C sa zastaví.

Zdroj: `alarms/book.py _stop_for_condenser`. Kontrola: potvrdené.

**69. Čo sa stane s nestabilným tlakom (odchýlka nad 50 kPa) pri 30,5 °C kondenzátora?**

Odpoveď: Menič sa pokladá za nestabilný, takže platí bežný limit 29 °C a po 15 s sa chod zastaví.

Zdroj: `alarms/book.py _gd20_pressure_stable`. Kontrola: potvrdené.

**70. Čo sa stane, keď je vstup do výparníka 15 s pod 17 °C?**

Odpoveď: Varovanie T_EVAP_LOW, STOP a obnova po poklese pod dolnú hranicu a opätovnom prekročení 19 °C.

Zdroj: `alarms/book.py _observe_evaporator`. Kontrola: potvrdené.

**71. Zastaví sa chod pri vstupe do výparníka 17,5 °C?**

Odpoveď: Nie, 17 až 19 °C je pásmo bez zásahu.

Zdroj: `alarms/book.py _observe_evaporator`. Kontrola: potvrdené.

**72. Môže prepnúť teplota z varovania na zamknutý alarm?**

Odpoveď: Nie. Teplotné alarmy T_GEN_LOW, T_COND_HIGH a T_EVAP_LOW sú len WARNING, nezamykajú sa a po návrate podmienky zmiznú bez potvrdenia.

Zdroj: `alarms/book.py`. Kontrola: potvrdené.

**73. Zruší sa varovanie o studenom generátore automaticky?**

Odpoveď: Áno, ale až keď teploty znova umožnia štart (pripravenosť po 120 s). Dovtedy varovanie ostáva zobrazené aj pri už vyššej teplote.

Zdroj: `alarms/book.py _observe_generator, tests/test_alarm_book.py`. Kontrola: potvrdené.

## Alarmy a mail

**74. Aké kódy alarmov systém pozná?**

Odpoveď: COMM_LOSS, GD20_FAULT, EM2RS_FAULT, CAVITATION, T_GEN_LOW, T_COND_HIGH, T_EVAP_LOW a LOOP_RANGE.

Zdroj: `alarms/book.py`. Kontrola: potvrdené.

**75. Po koľkých po sebe nasledujúcich neúspešných cykloch vznikne COMM_LOSS?**

Odpoveď: Po 3 (alarms.comm_fail_cycles), čo pri 5 s perióde je približne 15 s. Po 2 cykloch alarm ešte nie je.

Zdroj: `common.yaml alarms.comm_fail_cycles`. Kontrola: potvrdené.

**76. Ktoré výpadky komunikácie blokujú chod?**

Odpoveď: Slučky CK-7082E a menič INVT GD20. Výpadok teplomeru CK-3083ES alebo ventilu EM2RS chod neblokuje.

Zdroj: `modbus_master.py _LINK`. Kontrola: potvrdené.

**77. Je COMM_LOSS pre CK-7082E zamknutý a čo ho uvoľní?**

Odpoveď: Je to ALARM so zámkom (latched), blokuje chod a uvoľní ho len potvrdenie (ACK) po návrate spojenia.

Zdroj: `alarms/book.py note_link`. Kontrola: potvrdené.

**78. Blokuje COMM_LOSS teplomeru chod čerpadla?**

Odpoveď: Nie. Je zamknutý ALARM, ale s príznakom inhibit_run 0.

Zdroj: `alarms/book.py note_link`. Kontrola: potvrdené.

**79. Čo sa stane s COMM_LOSS po obnove spojenia?**

Odpoveď: Podmienka sa vypne, ale záznam ostáva v zozname, kým ho operátor nepotvrdí. Chod ostáva blokovaný do ACK.

Zdroj: `alarms/book.py note_link`. Kontrola: potvrdené.

**80. Čo urobí potvrdenie (ACK) COMM_LOSS po návrate spojenia?**

Odpoveď: Odstráni stav alarmu a odblokuje chod. Pri stále trvajúcej poruche len označí ACK a stav ostane.

Zdroj: `alarms/book.py acknowledge`. Kontrola: potvrdené.

**81. Aký je rozdiel medzi triedami ALARM a WARNING?**

Odpoveď: ALARM je zamknutý (latched) a uvoľní ho ACK, môže blokovať chod a ako jediný posiela mail. WARNING sa sám zruší, nemá ACK a mail nesposiela.

Zdroj: `alarms/book.py _raise, _notify_alarm`. Kontrola: potvrdené.

**82. Kedy vznikne GD20_FAULT?**

Odpoveď: Keď stav meniča je 4 (FAULT) alebo kód poruchy je nenulový. Vzniká ako ALARM s blokovaním chodu.

Zdroj: `alarms/book.py drive_fault`. Kontrola: potvrdené.

**83. Čo sa stane s GD20_FAULT, keď menič prestane odpovedať?**

Odpoveď: Nezruší sa. Offline stav alarm neuvoľní. Uvoľní ho ACK po zmiznutí poruchy.

Zdroj: `tests/test_alarm_book.py, alarms/book.py`. Kontrola: potvrdené.

**84. Blokuje porucha ventilu EM2RS chod čerpadla?**

Odpoveď: Nie. EM2RS_FAULT je ALARM bez inhibit_run, takže čerpadlo môže bežať.

Zdroj: `alarms/book.py`. Kontrola: potvrdené.

**85. Aké hranice prúdu rozhodujú o LOOP_RANGE a ktoré kanály sa pozerajú?**

Odpoveď: Kanály i6, i7 a i8; alarm pri prúde pod 3,5 mA alebo nad 21,0 mA.

Zdroj: `common.yaml alarms`. Kontrola: potvrdené.

**86. Je LOOP_RANGE vždy ALARM?**

Odpoveď: Nie. Počas chodu meniča je zamknutý ALARM s blokovaním chodu, pri zastavenom meniči len WARNING bez zámku.

Zdroj: `alarms/book.py`. Kontrola: potvrdené.

**87. Považuje sa prúd presne 3,5 mA alebo 21,0 mA za poruchu?**

Odpoveď: Nie. Porucha je až pod 3,5 a nad 21,0 mA.

Zdroj: `alarms/book.py`. Kontrola: potvrdené.

**88. Kedy sa pošle mail o alarme?**

Odpoveď: Raz pri vzniku alarmu triedy ALARM. Varovania (WARNING) mail nespúšťajú a opakované cykly ten istý alarm znova neposielajú.

Zdroj: `alarms/book.py _notify_alarm`. Kontrola: potvrdené.

**89. Čo obsahuje predmet a hlavička alarmového mailu?**

Odpoveď: Predmet „ALARM <meno hostiteľa> <kód>“ a hlavičku Auto-Submitted: auto-generated, aby odpovedače neodpovedali.

Zdroj: `mail/alarm_mail.py build_alarm_message`. Kontrola: potvrdené.

**90. Čo mail hovorí o blokovaní chodu?**

Odpoveď: Riadok „Blokuje chod: áno“ pri inhibit_run = 1, inak „nie“.

Zdroj: `mail/alarm_mail.py`. Kontrola: potvrdené.

**91. Ako sa posiela mail a kedy to skončí chybou?**

Odpoveď: SMTP s STARTTLS, 20 s timeout, 2 pokusy s 3 s pauzou. Mail beží vo vlákne na pozadí, chyba odoslania nezastaví master.

Zdroj: `mail/alarm_mail.py`. Kontrola: potvrdené.

**92. Kde je zoznam príjemcov mailu a kde heslo odosielateľa?**

Odpoveď: Príjemcovia sú v config/emails.yaml, SMTP prístupové údaje v config/secrets.yaml (nikdy v gite a čítanie je zakázané agentom).

Zdroj: `mail/alarm_mail.py, .gitignore`. Kontrola: potvrdené.

**93. Ako sa vyhodnotia alarmy počas otvoreného testovacieho plánu?**

Odpoveď: Nové alarmy ani maily nevznikajú (_raise sa vráti hneď), kým je plán otvorený a servisná relácia čerstvá.

Zdroj: `alarms/book.py _test_plan_active, _raise`. Kontrola: potvrdené.

**94. Kto môže na HMI potvrdiť alarm tlačidlom Ack?**

Odpoveď: Tlačidlo Ack sa zobrazí len pre nepotvrdený ALARM a len v servisnom režime. Návštevník bez servisu ho nevidí.

Zdroj: `static/js/alarms.js, app.py`. Kontrola: potvrdené.

## Kavitácia

**95. Pri akom tlaku a frekvencii vznikne kavitačný alarm?**

Odpoveď: Keď beží menič na limite 45 Hz a tlak AI2 je pod 750 kPa nepretržite 10 s. Až potom vznikne alarm.

Zdroj: `invt_gd20.yaml cavitation`. Kontrola: potvrdené.

**96. Vznikne alarm už po 9 sekundách pod 750 kPa?**

Odpoveď: Nie. Treba 10 s (confirm_s).

Zdroj: `invt_gd20.yaml cavitation.confirm_s`. Kontrola: potvrdené.

**97. Započíta sa frekvencia 44,98 Hz ako limit?**

Odpoveď: Áno, tolerancia 0,02 Hz (krok 0x3000 je 0,01 Hz), takže 44,98 Hz už platí. 44,97 Hz nie.

Zdroj: `alarms/book.py _LIMIT_TOLERANCE_HZ`. Kontrola: potvrdené.

**98. Vznikne alarm, ak čerpadlo beží pomaly (napr. 40 Hz) s nízkym tlakom?**

Odpoveď: Nie. Alarm je viazaný na dosiahnutý limit frekvencie; nízky tlak pri nižších otáčkach je normálny rozbeh alebo regulácia.

Zdroj: `alarms/book.py _observe_cavitation`. Kontrola: potvrdené.

**99. Čo je „odistenie“ (armed) kavitačného dohľadu?**

Odpoveď: Dohľad sa odistí, až keď tlak raz dosiahol 750 kPa v tomto behu alebo v histórii za posledné 3 h. Pri rozbehu pod prahom preto nevznikne falošný alarm.

Zdroj: `alarms/book.py, common.yaml cavitation_arm_lookback_s`. Kontrola: potvrdené.

**100. Čo sa stane, keď sa pred reštartom tlak dosiahol v histórii?**

Odpoveď: Dohľad sa odistí z histórie (gd20_reached_kpa), takže po reštarte masteru ide kavitácia hneď strážiť.

Zdroj: `alarms/book.py, SqlRepo.gd20_reached_kpa`. Kontrola: potvrdené.

**101. Čo urobí systém pri kavitácii?**

Odpoveď: Vytvorí zamknutý ALARM CAVITATION s blokovaním chodu, pošle STOP meniču a odošle mail. ACK ho uvoľní.

Zdroj: `alarms/book.py _observe_cavitation`. Kontrola: potvrdené.

**102. Vznikne kavitačný alarm, keď je generátor studený (pod 80 °C)?**

Odpoveď: Nie. Studený generátor nie je porucha čerpadla: príde STOP a teplotná obnova, bez zamknutého alarmu a bez mailu.

Zdroj: `alarms/book.py _observe_cavitation`. Kontrola: potvrdené.

**103. Čo sa stane, keď je dohľad kavitácie vypnutý (enabled: false)?**

Odpoveď: Žiadny alarm nevznikne, nech je tlak aký chce.

Zdroj: `invt_gd20.yaml cavitation.enabled`. Kontrola: potvrdené.

**104. Čo urobí zastavený menič s kavitačným alarmom?**

Odpoveď: Podmienka sa vypne (condition_on 0), ale zamknutý alarm ostáva do ACK a chod zostáva blokovaný.

Zdroj: `alarms/book.py _observe_cavitation`. Kontrola: potvrdené.

**105. Kedy sa kavitačný odpočet prerušuje?**

Odpoveď: Keď tlak vystúpi nad 750 kPa alebo frekvencia klesne pod limit. Potom sa odpočet 10 s začína odznova.

Zdroj: `alarms/book.py _observe_cavitation`. Kontrola: potvrdené.

## Menič INVT GD20

**106. Aké je slave ID a alias meniča?**

Odpoveď: Slave 100, na HMI sa zobrazuje ako „INVT GD20“.

Zdroj: `invt_gd20.yaml`. Kontrola: potvrdené.

**107. Ako často sa ukladá história meniča do databázy?**

Odpoveď: Raz za 30 sekúnd (polling.history_interval_s). Čítanie ide v bežnom 5 s cykle, ale do histórie sa zapíše len každý 30. s.

Zdroj: `invt_gd20.yaml polling.history_interval_s`. Kontrola: potvrdené.

**108. Aký rozsah tlaku má snímač spätnej väzby meniča?**

Odpoveď: 0 až 1500 kPa pri prúde 4 až 20 mA.

Zdroj: `invt_gd20.yaml pressure`. Kontrola: potvrdené.

**109. Ako menič hlási analógový vstup AI2 cez Modbus?**

Odpoveď: Ako napätie 0 až 10 V, ktoré zodpovedá 0 až 20 mA; v registri 0x300D s mierkou 0,01 V.

Zdroj: `invt_gd20.yaml pressure.ai_report_*, monitoring.ai2`. Kontrola: potvrdené.

**110. Koľko kPa je pri 5 V na AI2?**

Odpoveď: 562,5 kPa (5 V je 10 mA, to je 37,5 % rozsahu 4–20 mA).

Zdroj: `invt_gd20.py ai_volts_to_kpa`. Kontrola: potvrdené.

**111. Pri akom napätí AI2 je tlak 0 kPa a pri akom 1500 kPa?**

Odpoveď: 0 kPa pri 2 V (4 mA), 1500 kPa pri 10 V (20 mA).

Zdroj: `invt_gd20.py ai_volts_to_kpa`. Kontrola: potvrdené.

**112. Čo vráti prepočet AI2, keď je napätie pod 2 V alebo nad 10 V?**

Odpoveď: Nič (NULL): hodnota mimo rozsahu snímača sa nepočíta ako tlak.

Zdroj: `invt_gd20.py ai_volts_to_kpa`. Kontrola: potvrdené.

**113. Koľko kPa je 50 % z rozsahu PID?**

Odpoveď: 750 kPa. Percentá sa lineárne mapujú na 0–1500 kPa a mimo 0–100 % sa vráti NULL.

Zdroj: `invt_gd20.py percent_to_kpa`. Kontrola: potvrdené.

**114. Do ktorého registra sa zapisuje žiadaná hodnota tlaku (PID reference) a v akých jednotkách?**

Odpoveď: Do 0x2002, ako surová hodnota 0 až 1000 (0,1 %), kde 1000 zodpovedá 1500 kPa.

Zdroj: `invt_gd20.yaml commands.pid_reference`. Kontrola: potvrdené.

**115. Ktorá surová hodnota zodpovedá 750 kPa?**

Odpoveď: 500 (50 % z 1000). 1500 kPa je 1000 a 0 kPa je 0.

Zdroj: `invt_gd20.py kpa_to_pid_raw`. Kontrola: potvrdené.

**116. Čo sa stane pri žiadanej hodnote nad 1500 kPa alebo zápornej?**

Odpoveď: Prepočet vráti NULL, takže sa nič nezapíše. HMI a API také hodnoty vopred odmietnu.

Zdroj: `invt_gd20.py kpa_to_pid_raw, app.py`. Kontrola: potvrdené.

**117. Aké povelové hodnoty pozná register 0x2000?**

Odpoveď: Run forward 1, run reverse 2, stop 5, coast stop 6 a fault reset 7.

Zdroj: `invt_gd20.yaml commands.control`. Kontrola: potvrdené.

**118. Z ktorého registra sa číta stav meniča a ktoré hodnoty znamenajú chod?**

Odpoveď: Zo stavového slova 0x2100. Chod znamenajú 1 (RUN FWD) a 2 (RUN REV). 3 STOP, 4 FAULT, 5 POFF a 6 PRE-EXCITING chod nie sú.

Zdroj: `invt_gd20.yaml monitoring.status_word`. Kontrola: potvrdené.

**119. Je nulová výstupná frekvencia dôkaz, že menič stojí?**

Odpoveď: Nie. Chod určuje len stavové slovo (RUN), nulová frekvencia pri RUN nie je STOP.

Zdroj: `invt_gd20.yaml komentár status_word`. Kontrola: potvrdené.

**120. Čo sa uloží, keď menič neodpovie na čítanie stavového slova?**

Odpoveď: Zapíše sa OFFLINE. Starý stav running ani status_code sa neponechajú.

Zdroj: `invt_gd20.yaml komentár, invt_gd20.py`. Kontrola: potvrdené.

**121. Ktoré merané veličiny menič číta z bloku 0x3000 až 0x3009?**

Odpoveď: Frekvenciu, nastavenú frekvenciu, napätie DC zbernice, výstupné napätie, prúd, otáčky, výkon, moment, PID nastavenie a PID spätnú väzbu.

Zdroj: `invt_gd20.yaml monitoring, invt_gd20.py _BLOCK_KEYS`. Kontrola: potvrdené.

**122. Aké mierky majú frekvencia, napätie DC zbernice a prúd?**

Odpoveď: Frekvencia 0,01 Hz, DC zbernica 0,1 V, prúd 0,1 A, výstupné napätie 1 V.

Zdroj: `invt_gd20.yaml monitoring`. Kontrola: potvrdené.

**123. Ktorý register nesie kód poruchy meniča?**

Odpoveď: 0x5000 (fault_code).

Zdroj: `invt_gd20.yaml monitoring.fault_code`. Kontrola: potvrdené.

**124. Ako je zapojený externý stop?**

Odpoveď: Spínač medzi S4 a COM, bit 3 registra stavu DI 0x300A. V kľude je zopnutý; rozopnutie (aj prerušený vodič) spustí voľný dobeh.

Zdroj: `invt_gd20.yaml external_stop`. Kontrola: potvrdené.

**125. Ako sa z registra DI vyhodnotí aktívny externý stop?**

Odpoveď: Bit 3 s hodnotou 1 znamená aktívny stop. Hodnota 8 je aktívny, 0 neaktívny, chýbajúca hodnota nevie.

Zdroj: `invt_gd20.py external_stop_active`. Kontrola: potvrdené.

**126. Čo sa stane po zopnutí externého stopu späť?**

Odpoveď: Menič nehlási chybu a motor sám nenaštartuje; treba nový RUN.

Zdroj: `invt_gd20.yaml komentár`. Kontrola: potvrdené.

**127. Ktoré parametre meniča master zapíše pri štarte?**

Odpoveď: Šesť: P01.21=0, P05.10=8, P00.11=5,0 s, P00.12=5,0 s, P00.01=2 a P05.04=6. Zapíše sa len to, čo sa od meniča líši.

Zdroj: `invt_gd20.yaml setup`. Kontrola: potvrdené.

**128. Ktoré dva parametre sa zapisujú len pri zastavenom meniči?**

Odpoveď: P00.01 (zdroj povelu) a P05.04 (funkcia S4). Pri chode sa odložia (DEFER) a doplnia pri prvom STOP.

Zdroj: `invt_gd20.yaml setup.stop_only, invt_gd20.py`. Kontrola: potvrdené.

**129. Prečo sa v setupe zapíše čas rozbehu ako slovo 50, nie 5?**

Odpoveď: Parameter P00.11 má mierku 0,1 s, takže 5,0 s je slovo 50.

Zdroj: `invt_gd20.py gd20_setup_word`. Kontrola: potvrdené.

**130. Čo urobí setup s hodnotou, ktorá nie je celým krokom registra?**

Odpoveď: Odmietne ju s dôvodom (napr. „not a register step“), zápis sa neuskutoční.

Zdroj: `invt_gd20.py gd20_setup_word`. Kontrola: potvrdené.

**131. Zapisuje master PID konštanty P09.04 až P09.06?**

Odpoveď: Nie. Konštanty PID sú v meniči a master ich pri štarte neprepíše; hodnoty v YAML sú len poznámka z manuálu (kp 1,00, Ti 0,10 s, Td 0,00 s).

Zdroj: `invt_gd20.yaml pid_defaults, setup.parameters`. Kontrola: potvrdené.

**132. Ktoré ďalšie parametre meniča sa len porovnávajú v pomocnom skripte?**

Odpoveď: Zdroj frekvencie P00.06=7, zdroj PID referencie P09.00=6, zdroj spätnej väzby P09.02=1, Modbus rýchlosť P14.01=3 a formát P14.02=0.

Zdroj: `invt_gd20.yaml parameters required_value, scripts/test_gd20_pid.py`. Kontrola: potvrdené.

**133. Ako sa počíta stabilita tlaku meniča?**

Odpoveď: Rozdiel PID spätnej väzby od nastavenej hodnoty musí byť do 50 kPa, menič online, beží a vzorka je mladšia ako 10 s. Napr. 805 pri 800 je stabilné, 851 nie.

Zdroj: `invt_gd20.py gd20_stability, em2rs_556.yaml p7_trim.invt_tolerance_kpa`. Kontrola: potvrdené.

**134. Kedy menič nie je stabilný napriek malému rozdielu tlaku?**

Odpoveď: Keď je vzorka stará (nad 10 s), menič nebeží alebo nie je online, alebo chýba nastavená či spätná hodnota.

Zdroj: `invt_gd20.py gd20_stability`. Kontrola: potvrdené.

**135. Ako sa počíta vek vzorky meniča a čo pri vzorke z budúcnosti?**

Odpoveď: Je to rozdiel teraz a času vzorky; záporný vek (hodiny poskočili) sa berie ako 0 s. Chýbajúci čas dáva nič.

Zdroj: `invt_gd20.py gd20_sample_age_s`. Kontrola: potvrdené.

**136. Ako sa počítajú prevádzkové hodiny meniča?**

Odpoveď: Sčítavajú sa sekundy medzi dvoma po sebe nasledujúcimi vzorkami v chode; jeden krok je najviac 10 s, aby výpadok nezvýšil hodiny.

Zdroj: `invt_gd20.py gd20_run_account, GD20_RUN_GAP_MAX_S`. Kontrola: potvrdené.

**137. Pripočíta sa čas, keď menič predtým stál alebo bol offline?**

Odpoveď: Nie. Počíta sa iba keď bola predošlá aj súčasná vzorka v chode; inak 0 s. Neznámy stav dáva 0 a False.

Zdroj: `invt_gd20.py gd20_run_account`. Kontrola: potvrdené.

**138. Ako sa sekundy chodu prevedú na hodiny v HMI?**

Odpoveď: Podeľou 3600 a zaokrúhlia na 0,1 h: 5400 s je 1,5 h, 3600 s je 1,0 h. Záporné alebo chýbajúce nie je.

Zdroj: `invt_gd20.py gd20_run_hours`. Kontrola: potvrdené.

**139. Opakuje master po štarte starý povel RUN z databázy?**

Odpoveď: Nie. Starý RUN sa po štarte masteru neprehrá, čerpadlo sa samo nerozbehne. Prehrá sa len STOP, ktorý mohol prísť pred prvým cyklom.

Zdroj: `invt_gd20.py _apply_pending_command`. Kontrola: potvrdené.

**140. Zapíše master žiadaný tlak, ktorý menič už má?**

Odpoveď: Nie. Ak sa surová hodnota v meniči zhoduje, nič sa nepíše a zápis nastane len pri odchýlke („setpoint mismatch“).

Zdroj: `invt_gd20.py _write_setpoint`. Kontrola: potvrdené.

**141. Kedy master ignoruje zadanú hodnotu tlaku?**

Odpoveď: Keď nie je číslo alebo je mimo 0–1500 kPa (nedá sa previesť na surovú hodnotu). Zaznamená „GD20 setpoint ignored“.

Zdroj: `invt_gd20.py`. Kontrola: potvrdené.

**142. Kedy master RUN neprevedie do meniča?**

Odpoveď: Pri aktívnom externom stope, pri blokujúcom alarme a keď teploty nepovoľujú štart. Servisný RUN so živou servisnou reláciou obchádza alarm aj teploty, externý stop nie.

Zdroj: `invt_gd20.py _apply_pending_command`. Kontrola: potvrdené.

**143. Aká hodnota povelu RUN a STOP sa ukladá do control_state gd20_run?**

Odpoveď: Text „1“ znamená RUN, „0“ STOP, iná hodnota sa ignoruje. Master z nich zapíše 0x0001 alebo 0x0005 do 0x2000.

Zdroj: `invt_gd20.py`. Kontrola: potvrdené.

**144. Rozlišujú sa dva povely v tej istej sekunde?**

Odpoveď: Áno. Časová značka má len sekundy, preto je kľúčom povelu aj hodnota a zdroj; RUN a STOP v jednej sekunde sa nezlúčia.

Zdroj: `invt_gd20.py _command_key`. Kontrola: potvrdené.

**145. Čo sa uloží do stavu meniča, keď čítanie zlyhá?**

Odpoveď: Riadok stavu dostane online 0 a running 0, updated_ts sa nepohne (drží poslednú dobrú vzorku), aby HMI neukazovalo starý chod.

Zdroj: `invt_gd20.py _set_offline`. Kontrola: potvrdené.

## Ventil EM2RS-556

**146. Aké slave ID a alias má krokový ovládač ventilu?**

Odpoveď: Slave 31, na HMI „Step-Driver“.

Zdroj: `em2rs_556.yaml`. Kontrola: potvrdené.

**147. Koľko impulzov na otáčku a koľko krokov má celý zdvih ventilu?**

Odpoveď: 200 impulzov na otáčku a 600 krokov celého zdvihu, teda 3 otáčky.

Zdroj: `em2rs_556.yaml valve`. Kontrola: potvrdené.

**148. Ako sa ventil referencuje (homing)?**

Odpoveď: Nemá koncové spínače. Ide sa 650 krokov v smere CLOSE na doraz a motor tam stratí kroky; pozícia 0 sa potom nastaví ako nula.

Zdroj: `em2rs_556.yaml valve.homing_*`. Kontrola: potvrdené.

**149. Ako sa záporný posun −650 zapíše do dvoch registrov?**

Odpoveď: Ako 32-bitové číslo v dvojkovom doplnku: horné slovo 65535 a dolné 64886; opačný prevod dá −650.

Zdroj: `em2rs_556.py split_int32, words_to_int32`. Kontrola: potvrdené.

**150. Aký najdlhší pohyb pri homingu je ešte povolený?**

Odpoveď: 3,9 s (650 krokov / 200 na otáčku / 50 ot/min × 60). Dlhší pohyb spustí alarm a rýchle zastavenie.

Zdroj: `em2rs_556.py motion_limit_s`. Kontrola: potvrdené.

**151. Aké rozsahy polohy ventilu sú povolené?**

Odpoveď: 0 až 600 krokov, teda 0 až 100 %.

Zdroj: `em2rs_556.yaml valve`. Kontrola: potvrdené.

**152. Koľko krokov je 50 % a čo pri nad 100 %?**

Odpoveď: 50 % je 300 krokov, 100 % je 600. Hodnota nad 100 % sa orezáva na 600, záporná na 0.

Zdroj: `em2rs_556.py percent_to_steps`. Kontrola: potvrdené.

**153. Kam sa ventil odparkuje a kedy?**

Odpoveď: Na 50 % (300 krokov), keď sa menič zastaví alebo neodpovedá, a po reštarte Raspberry po referencovaní.

Zdroj: `em2rs_556.yaml valve.park_percent, em2rs_556.py`. Kontrola: potvrdené.

**154. Ako dlho musí menič neodpovedať, aby sa ventil odparkoval ako po STOP?**

Odpoveď: Comm_fail_cycles × perióda, teda 3 × 5 s = 15 s.

Zdroj: `modbus_master.py, em2rs_556.py note_gd20`. Kontrola: potvrdené.

**155. Aké štartovacie kontroly (startup_check) ovládača sa robia a čo sa pri nezhode stane?**

Odpoveď: Len porovnanie (check_only): Pr0.00=200, Pr5.00=8 (0,8 A), Path0 režim 1, rýchlosť 50, zrýchlenie a spomalenie 100, pauza 0. Nezhoda sa len hlási, nič sa neprepisuje.

Zdroj: `em2rs_556.yaml startup_check`. Kontrola: potvrdené.

**156. Ako sa vyhodnotí jedno slovo štartovacej kontroly?**

Odpoveď: MATCH pri zhode, DIFFERENT pri rozdiele, READ_ERROR pri chybe čítania a MANUAL_APPROVAL_REQUIRED, keď očakávaná hodnota nie je určená (úspešné čítanie nie je zhoda).

Zdroj: `em2rs_556.py judge_word`. Kontrola: potvrdené.

**157. Aký je celkový výsledok štartovacej kontroly?**

Odpoveď: CONFIG_MATCH iba keď sa zhodujú všetky slová; chyba čítania dá CONFIG_READ_ERROR, rozdiel CONFIG_MISMATCH, inak CONFIG_NOT_CHECKED.

Zdroj: `em2rs_556.py overall_status`. Kontrola: potvrdené.

**158. Ktoré registre ovládača sa pri nastavení nikdy nezapisujú?**

Odpoveď: 0x6002 (príkazový register) a 0x1801; zakázané sú v setupe natvrdo.

Zdroj: `em2rs_556.py _SETUP_FORBIDDEN`. Kontrola: potvrdené.

**159. Ako sa zistí, že sa Raspberry reštartovalo a treba ventil znova referencovať?**

Odpoveď: Porovná sa boot-id jadra s uloženým v var/em2rs_boot_id: iné id znamená nový boot. Chýbajúce id reštart nehlási.

Zdroj: `em2rs_556.py needs_boot_setup`. Kontrola: potvrdené.

**160. Čo urobí prvé čítanie požiadaviek z HMI po štarte masteru?**

Odpoveď: Len si zapamätá staré kliknutia (homing, polohu, režim, reset alarmu), nevykoná ich.

Zdroj: `em2rs_556.py _read_requests`. Kontrola: potvrdené.

**161. Aké fázy pohybu ventil rozlišuje?**

Odpoveď: IDLE, HOMING_MOVE, HOMING_ZERO, POSITION_MOVE, TRIM_SETTLE, TRIM_HOLD a ALARM.

Zdroj: `em2rs_556.py motion_phase`. Kontrola: potvrdené.

**162. Čo robí p7_trim a kedy je aktívny?**

Odpoveď: Jemne dolaďuje polohu ventilu, aby sa tlak p7 (výparník) priblížil k zadanej hodnote. Beží len v režime AUTO, s platnou polohou, bez alarmu a pri stabilnom meniči.

Zdroj: `em2rs_556.yaml p7_trim, em2rs_556.py _poll_trim`. Kontrola: potvrdené.

**163. Aká je citlivosť trimu a kedy sa ventil nehýbe?**

Odpoveď: Citlivosť 1,98 kPa (11 krokov), pásmo pokoja 1,08 kPa (6 krokov). Chyba pod pásmom pokoja ventil nehýbe.

Zdroj: `em2rs_556.yaml p7_trim`. Kontrola: potvrdené.

**164. Koľko impulzov je 9 kPa chyby?**

Odpoveď: 50 impulzov (9 / 0,18), pri zápornej chybe −50. Pri nulovom koeficiente 0.

Zdroj: `em2rs_556.py trim_step_pulses`. Kontrola: potvrdené.

**165. Aká je najväčšia otvorená poloha pre trim?**

Odpoveď: 50 % zdvihu (300 krokov): max_open_percent 50.

Zdroj: `em2rs_556.yaml, em2rs_556.py trim_open_limit`. Kontrola: potvrdené.

**166. Ako sa orezáva cieľová poloha trimu?**

Odpoveď: Na hranice 0 až horný limit: 250 + 100 pri strope 300 je 300, 10 − 50 pri dolnej hranici 0 je 0.

Zdroj: `em2rs_556.py clamp_position`. Kontrola: potvrdené.

**167. Ako dlho ventil čaká na ustálenie tlaku po kroku?**

Odpoveď: Do 15 krokov 30 s, do 35 krokov 70 s, do 70 krokov 90 s, do 130 krokov 130 s. Nad 130 krokov pribudne 5 s na každých 10 krokov (150 krokov je 140 s).

Zdroj: `em2rs_556.yaml settle_wait, em2rs_556.py settle_wait_s`. Kontrola: potvrdené.

**168. Čo sa stane, keď tlak po kroku nereaguje o aspoň 1 kPa?**

Odpoveď: Ďalší krok sa skúsi s polovičnou veľkosťou (no_response_kpa 1): 11 sa zmení na 6, −11 na −6, 1 na 0, −3 na −2.

Zdroj: `em2rs_556.yaml no_response_kpa, em2rs_556.py half_trim_step`. Kontrola: potvrdené.

**169. Koľko vzoriek potvrdí chybu pred krokom a kedy sa čakanie predĺži?**

Odpoveď: Tri po sebe (confirm_samples 3). Keď tlak ešte kolíše o viac ako 1 kPa na 3 vzorkách, čas sa raz predĺži o 60 s.

Zdroj: `em2rs_556.yaml p7_trim`. Kontrola: potvrdené.

**170. Odkiaľ trim berie cieľový tlak p7?**

Odpoveď: Z karty na HMI (control_state em2rs_p7_setpoint_kpa), nie z YAML; rozsah 0 až 220 kPa.

Zdroj: `em2rs_556.py, app.py`. Kontrola: potvrdené.

**171. Aká je hranica zatvoreného ventilu, pri ktorej sa zastaví chod?**

Odpoveď: closed_stop_percent 0, teda poloha 0 krokov (úplne zatvorené). 10 % je 60 krokov, 150 % sa orezáva na 600, „na“ funkciu vypína.

Zdroj: `em2rs_556.yaml, alarms/book.py closed_stop_limit_steps`. Kontrola: potvrdené.

**172. Zastaví sa chod, keď je ventil dlhšie na 0 krokoch?**

Odpoveď: Áno. Pri zatvorenom ventile (poloha 0, platná poloha, nie je homing) master pošle STOP a naplánuje obnovu ventilu.

Zdroj: `alarms/book.py _observe_valve_closed`. Kontrola: potvrdené.

**173. Zastaví sa chod pri ventile na 300 krokoch?**

Odpoveď: Nie, 300 krokov je nad hranicou zatvorenia.

Zdroj: `alarms/book.py _observe_valve_closed`. Kontrola: potvrdené.

**174. Zastaví sa chod, keď ventil robí homing?**

Odpoveď: Nie. Počas fázy HOMING sa zatvorená poloha ignoruje, lebo poloha nie je spoľahlivá.

Zdroj: `alarms/book.py _valve_closed`. Kontrola: potvrdené.

**175. Zastaví sa chod pri neplatnej polohe ventilu?**

Odpoveď: Nie. Bez platnej polohy (position_valid 0) sa zatvorenie nehodnotí.

Zdroj: `alarms/book.py _valve_closed`. Kontrola: potvrdené.

**176. Čo urobí nastavenie closed_stop_percent „na“?**

Odpoveď: Vypne zastavenie pri zatvorenom ventile; chod ostane aj pri polohe 0.

Zdroj: `alarms/book.py closed_stop_limit_steps`. Kontrola: potvrdené.

**177. Ktorý HTTP zásah je zakázaný, keď beží menič alebo je ventil v AUTO?**

Odpoveď: Ručný homing a presun na polohu sa odmietnu (409), keď je ovládač offline, v alarme, v režime AUTO alebo keď je poloha platná a menič nebeží.

Zdroj: `app.py /api/em2rs/homing, /position`. Kontrola: potvrdené.

## HMI a servisná relácia

**178. Ako často sa obnovujú údaje na HMI?**

Odpoveď: Každé 2 sekundy (hmi.refresh_ms 2000).

Zdroj: `common.yaml hmi.refresh_ms`. Kontrola: potvrdené.

**179. Po akej nečinnosti sa servisná relácia sama ukončí?**

Odpoveď: Po 30 minútach (hmi.service_idle_min). Neplatná alebo nulová hodnota sa berie ako 30 min, 5 minút je 300 s.

Zdroj: `common.yaml hmi.service_idle_min, hmi/session.py idle_seconds`. Kontrola: potvrdené.

**180. Ako je podpísaná servisná cookie?**

Odpoveď: Je to „expirácia.podpis“ s HMAC-SHA256 z tajomstva v secrets.yaml. Má názov hmi_service, je httponly a SameSite lax.

Zdroj: `hmi/session.py, app.py`. Kontrola: potvrdené.

**181. Prijme systém cookie s podvrhnutým podpisom alebo po expirácii?**

Odpoveď: Nie. Prečíta sa len platný podpis a expirácia v budúcnosti. Zmenená platnosť, iné tajomstvo alebo uplynutý čas dajú neplatnú reláciu.

Zdroj: `hmi/session.py read_session`. Kontrola: potvrdené.

**182. Ako sa overuje heslo do servisného režimu?**

Odpoveď: Konštantnočasovým porovnaním (hmac.compare_digest). Prázdne heslo v konfigurácii znamená prázdne heslo; chýbajúci kľúč alebo iný typ heslo nepustí.

Zdroj: `hmi/session.py password_matches`. Kontrola: potvrdené.

**183. Čo sa stane bez session_secret?**

Odpoveď: Relácia sa nedá podpísať ani prečítať; prázdne alebo chýbajúce tajomstvo sa berie ako chýbajúce.

Zdroj: `hmi/session.py`. Kontrola: potvrdené.

**184. Ako dlho platí servisný príznak v databáze?**

Odpoveď: Hodnota musí byť „1“ a vzorka nesmie byť staršia ako nečinnosť (30 min). Povolená je aj odchýlka hodín do 5 s do budúcnosti.

Zdroj: `service_mode.py service_is_fresh`. Kontrola: potvrdené.

**185. Ktoré znaky v User-Agent označia mobilný prehliadač?**

Odpoveď: mobile, iphone, ipod, windows phone a opera mini (bez ohľadu na veľkosť písmen). Prázdny alebo nie reťazcový agent mobil nie je.

Zdroj: `hmi/session.py _MOBILE_UA`. Kontrola: potvrdené.

**186. Ako sa zobrazí stránka Setup na mobile?**

Odpoveď: Presmeruje sa na hlavnú stránku („/“); rozhranie /api/setup/* vráti 403.

Zdroj: `app.py setup_page`. Kontrola: potvrdené.

**187. Ktoré stránky sú dostupné len po prihlásení do servisu?**

Odpoveď: CK-3083ES, CK-7082E, GD20, EM2RS, Test-Plans a Setup. Bez servisu ich server presmeruje (302) na hlavnú stránku.

Zdroj: `app.py`. Kontrola: potvrdené.

**188. Ktoré akcie vyžadujú servisnú reláciu a ako odpovie server bez nej?**

Odpoveď: Zápisy do ventilu a testovacích plánov, ACK alarmu, Setup a aktivita relácie. Bez servisu vrátia 401 „service session required“.

Zdroj: `app.py _service_api`. Kontrola: potvrdené.

**189. Kto môže spustiť čerpadlo a zastaviť ho tlačidlami na hlavnej stránke?**

Odpoveď: Ktokoľvek: RUN a STOP z hlavnej stránky nevyžadujú servis. Servisný RUN (obchádza alarm aj teploty) vyžaduje servisnú reláciu, inak 401.

Zdroj: `app.py gd20_command`. Kontrola: potvrdené.

**190. Ako sa prihlási a odhlási servis cez API?**

Odpoveď: POST /api/hmi/service s heslom (zlé heslo 401 „wrong password“), potom GET /api/hmi/session ukazuje service true. Odhlásenie je POST /api/hmi/logout.

Zdroj: `app.py`. Kontrola: potvrdené.

**191. Ako často posiela HMI signál aktivity servisnej relácie?**

Odpoveď: Najviac raz za 60 s pri pohybe alebo dotyku; stav relácie sa kontroluje každých 15 s a pri vypršaní sa odhlási cez /api/hmi/logout.

Zdroj: `static/js/hmi.js`. Kontrola: potvrdené.

**192. Ako často sa obnovuje zoznam alarmov na HMI?**

Odpoveď: Každé 2 sekundy.

Zdroj: `static/js/alarms.js`. Kontrola: potvrdené.

**193. Aké texty a tlačidlá má hlavná stránka pri chode čerpadla?**

Odpoveď: Stav READY/NOT READY, RUN/STOP/UNKNOWN, EXT STOP, AUTO START a RUN HOURS; tlačidlá RUN, STOP a „RUN in service mode“.

Zdroj: `static/js/home.js`. Kontrola: potvrdené.

**194. Aké vysvetlenia ukazuje hlavná stránka, keď RUN nejde?**

Odpoveď: „Temperatures do not allow start yet.“, „External switch is open. Close it, then press RUN.“, „RUN is blocked by an alarm.“, „Automatic start is waiting. Press STOP to cancel.“ a „Drive state is unknown. Press STOP if the pump should not run.“

Zdroj: `static/js/home.js`. Kontrola: potvrdené.

**195. Ako sa otvára a zatvára postranná ponuka?**

Odpoveď: Otvorí sa pohybom myši do 6 px od ľavého okraja alebo kliknutím (dotykom) na úchyt. Zatvorí sa opustením ponuky myšou, kliknutím mimo ponuky a klávesom Escape; Escape vráti fokus na úchyt.

Zdroj: `static/js/nav.js`. Kontrola: potvrdené.

**196. Ako kiosk dosiahne, že po úprave JS/CSS nezostane stará verzia?**

Odpoveď: Odkazy majú ?v= s časom zmeny súboru (st_mtime_ns); ak súbor chýba, verzia je 0.

Zdroj: `app.py static_version`. Kontrola: potvrdené.

**197. Aké názvy kariet sa zobrazia, keď alias chýba?**

Odpoveď: Záložné názvy CK-3083ES_8CH, CK-7082E_8CH, INVT GD20 a EM2RS-556.

Zdroj: `app.py card_alias, templates`. Kontrola: potvrdené.

**198. Ako sa na HMI skryje kanál s názvom NA?**

Odpoveď: Označenie NA (bez ohľadu na veľkosť písmen) sa pokladá za nepoužitý kanál a v zozname sa nezobrazí.

Zdroj: `app.py _name_is_na`. Kontrola: potvrdené.

## HTTP rozhranie

**199. Aký rozsah žiadaného tlaku prijme /api/gd20/setpoint?**

Odpoveď: 0 až 1500 kPa; nad rozsahom, záporná, text, logická hodnota a NaN sa odmietnu s kódom 400.

Zdroj: `app.py gd20_setpoint`. Kontrola: potvrdené.

**200. Aký rozsah prijme zadaný tlak p7 pre ventil?**

Odpoveď: 0 až 220 kPa (hranice sú z prepočtu kanála p7).

Zdroj: `app.py em2rs_setpoint`. Kontrola: potvrdené.

**201. Aké režimy ventilu prijme /api/em2rs/mode?**

Odpoveď: Len MANUAL alebo AUTO, iné hodnoty 400.

Zdroj: `app.py em2rs_mode`. Kontrola: potvrdené.

**202. Aká poloha ventilu sa dá zadať?**

Odpoveď: 0 až 100 % (position_pct). Mimo rozsahu alebo nečíslo je 400.

Zdroj: `app.py em2rs_position`. Kontrola: potvrdené.

**203. Čo vráti /api/gd20/command pri neplatnom tele?**

Odpoveď: 400 „run must be boolean“, keď run nie je true/false.

Zdroj: `app.py gd20_command`. Kontrola: potvrdené.

**204. Čo je limit histórie v /api/history?**

Odpoveď: 1 až max(24, archive_retention_days × 24) hodín, pri 90 dňoch teda 2160 h. Mimo toho 400.

Zdroj: `app.py _history_limit_hours, api_history`. Kontrola: potvrdené.

**205. Čo vráti história nad 24 hodín?**

Odpoveď: Iba štatistiky z archívu (stats, stats_1h, stats_24h, stats_7d) a series „omitted“; grafický rad sa nepošle.

Zdroj: `app.py api_history`. Kontrola: potvrdené.

**206. Aké okno prijme /api/live?**

Odpoveď: Minúty sa orežú na 1 až 180; predvolene 10.

Zdroj: `app.py api_live`. Kontrola: potvrdené.

**207. Ako sa zredí graf s tisíckami bodov?**

Odpoveď: Najviac 500 bodov; vždy sa zachová prvý a posledný riadok, aby graf nekončil skôr.

Zdroj: `app.py _downsample_rows`. Kontrola: potvrdené.

**208. Kedy odmietne server ručný homing alebo presun ventilu (409)?**

Odpoveď: Keď je ovládač offline, beží, má alarm, je v režime AUTO, alebo je poloha platná a menič nebeží či neodpovedá.

Zdroj: `app.py _em2rs_blocks_motion`. Kontrola: potvrdené.

**209. Kam sa uloží servisný chod meniča v databáze?**

Odpoveď: Do control_state gd20_run so zdrojom „service“; zdroj sa porovná s RUN_SOURCE a master ho vyžaduje spolu s čerstvou servisnou reláciou.

Zdroj: `service_mode.py, invt_gd20.py`. Kontrola: potvrdené.

**210. Čo robí POST /api/alarms/ack?**

Odpoveď: Potvrdí alarm (kód, zdroj, zariadenie) cez AlarmBook.acknowledge; vyžaduje servisnú reláciu.

Zdroj: `app.py alarms_ack`. Kontrola: potvrdené.

**211. Na akom porte a adrese beží dashboard?**

Odpoveď: Na 0.0.0.0:8000 pod uvicornom (jednotka iot-dashboard).

Zdroj: `systemd/iot-dashboard.service`. Kontrola: potvrdené.

## Testovacie plány

**212. Aké testovacie plány sú nastavené?**

Odpoveď: Dva: pump_test (Pump test) a valve_test (Valve test, druh valve).

Zdroj: `config/test_plans.yaml`. Kontrola: potvrdené.

**213. Aký rozsah frekvencie a krok má plán čerpadla?**

Odpoveď: 0 až 50 Hz s krokom 0,5 Hz a ventil na 50 %.

Zdroj: `config/test_plans.yaml`. Kontrola: potvrdené.

**214. Sú počas testovacieho plánu aktívne alarmy?**

Odpoveď: Nie, oba plány majú alarms: false. Počas otvoreného plánu (so živou servisnou reláciou) alarmy nevznikajú a automatické stopy nezasahujú.

Zdroj: `config/test_plans.yaml, alarms/book.py`. Kontrola: potvrdené.

**215. Koľko Hz je limit pri nastavení frekvencie?**

Odpoveď: Rozsah plánu 0–50 Hz: 50 Hz prejde, 50,5 Hz nie.

Zdroj: `test_plans.py clamp_frequency`. Kontrola: potvrdené.

**216. Ako sa frekvencia v Hz prepočíta na slovo pre menič?**

Odpoveď: Slovo = Hz × 100 (jednotka 0,01 Hz): 30 Hz je 3000. Nad 655,35 Hz sa nezmestí do 16 bitov.

Zdroj: `test_plans.py frequency_word`. Kontrola: potvrdené.

**217. Do ktorého registra sa zapisuje testovacia frekvencia a ktorý zdroj frekvencie sa nastaví?**

Odpoveď: Frekvencia do 0x2001. Zdroj frekvencie P00.06 (0x0006) sa prepne na 8 (ručne) alebo 7 (PID).

Zdroj: `test_plans.py`. Kontrola: potvrdené.

**218. Ako sa uloží pôvodný stav pred testom?**

Odpoveď: Ako krátky text „v1|MODE|valve_pct|hold|run|zdroj|frekvencia|setpoint“; stĺpec control.value má len 64 znakov.

Zdroj: `test_plans.py snapshot_text`. Kontrola: potvrdené.

**219. Čo urobí parse_snapshot s poškodeným záznamom?**

Odpoveď: Vráti nič; starý JSON záznam ešte prečíta, nový formát v1 vyžaduje všetkých 8 polí.

Zdroj: `test_plans.py parse_snapshot`. Kontrola: potvrdené.

**220. Kedy sa test považuje za opustený (neaktuálny)?**

Odpoveď: Keď značka aktivity „seen“ je staršia ako 15 s alebo nečitateľná; master potom vráti pôvodný stav.

Zdroj: `test_plans.py seen_is_stale`. Kontrola: potvrdené.

**221. Aké režimy má plán čerpadla a odkiaľ začína manuálny režim?**

Odpoveď: manual a automatic. Manuálny režim vždy začína na 0 Hz; automatický frekvenčný príkaz zahodí. Iná hodnota je 400.

Zdroj: `app.py test_plans_mode`. Kontrola: potvrdené.

**222. Čo spraví test ventilu pri zadaní polohy?**

Odpoveď: Prepne ventil do režimu MANUAL, uloží cieľ a zapne držanie (valve hold). Poloha musí byť 0 až 100 %.

Zdroj: `app.py test_plans_valve`. Kontrola: potvrdené.

**223. Čo sa stane s testovacím plánom pri odhlásení z servisu?**

Odpoveď: Plán sa ukončí a obnoví sa pôvodný stav (volá sa _end_test_plan).

Zdroj: `app.py hmi_logout`. Kontrola: potvrdené.

**224. Ktoré koncové body riadia testovací plán?**

Odpoveď: GET /api/test-plans a POST confirm, mode, frequency, valve, valve/run, valve/stop, leave a end; všetky vyžadujú servisnú reláciu.

Zdroj: `app.py`. Kontrola: potvrdené.

## Agenti Setup a Assistant

**225. Aký model a limity majú agenti Setup a Assistant?**

Odpoveď: Model gpt-4.1-mini, timeout 30 s, najviac 800 výstupných tokenov, 100 otázok za deň a čítanie kódu v troch krokoch.

Zdroj: `config/common.yaml setup_agent, manual_info_agent`. Kontrola: potvrdené.

**226. Ako sa počítajú denné otázky a kde sa ukladajú?**

Odpoveď: Samostatne pre Setup (var/setup-usage.json) a Assistant (var/manual-info-usage.json). Po vyčerpaní limitu agent odmietne ďalšie otázky.

Zdroj: `setup/agent.py, manual_info/agent.py _reserve`. Kontrola: potvrdené.

**227. Aké najväčšie dĺžky vstupu a histórie agenti prijmú?**

Odpoveď: Otázka najviac 1000 znakov a história najviac 20 správ; platí pre oboch agentov.

Zdroj: `setup/agent.py, manual_info/agent.py`. Kontrola: potvrdené.

**228. Koľko krokov čítania kódu smie agent urobiť naraz?**

Odpoveď: Podľa code_lookup_steps, najviac 5 (min(steps, 5)); pri vypnutom čítaní nula, pri zápornom nula, pri neplatnom texte 3.

Zdroj: `setup/agent.py _lookup_steps`. Kontrola: potvrdené.

**229. Aké nástroje na čítanie kódu má agent?**

Odpoveď: Dva: search_code (hľadá doslovný text) a read_file (výrez súboru okolo riadku).

Zdroj: `setup/code_lookup.py TOOLS`. Kontrola: potvrdené.

**230. Môže agent prečítať secrets.yaml?**

Odpoveď: Nie. Súbory secrets.yaml a .env sú zakázané; nástroj odpovie „Tento súbor sa čítať nesmie.“

Zdroj: `setup/code_lookup.py _DENY`. Kontrola: potvrdené.

**231. Ktoré adresáre a prípony agent smie čítať?**

Odpoveď: iot_core, tests, config/devices, docs/agent, static/js a templates, plus config/common.yaml a LaTeX opis. Prípony .py .yaml .yml .md .tex .js .html.

Zdroj: `setup/code_lookup.py`. Kontrola: potvrdené.

**232. Aké limity má jedno čítanie kódu?**

Odpoveď: Najviac 12 zhôd, riadok do 180 znakov, výrez 80 riadkov (40 pred zadaným) a odpoveď najviac 6000 znakov.

Zdroj: `setup/code_lookup.py`. Kontrola: potvrdené.

**233. Čo uvidí agent z adries registrov a komunikačných parametrov?**

Odpoveď: Hexadecimálne adresy, slave ID, baud, paritu a stop bity sa v odpovediach nahrádzajú, aby sa neukázali v texte.

Zdroj: `setup/code_lookup.py _HEX, _MODBUS`. Kontrola: potvrdené.

**234. Čo je Setup-Agent a čo smie meniť?**

Odpoveď: Agent, ktorý navrhne zmenu vybraných kľúčov; zápis sa vykoná až po potvrdení a vie ho vrátiť (Revert). Môže meniť len kľúče zo zoznamu KEYS.

Zdroj: `setup/keys.py KEYS, setup/yaml_edit.py`. Kontrola: potvrdené.

**235. Koľko nastaviteľných kľúčov Setup pozná?**

Odpoveď: 56: 32 základných (časy, teploty, kavitácia, alarmy, ventil, príjemcovia, názvy kariet, ručný prietok generátora) a 24 popisov kanálov t1–t8, i1–i8, p1–p8.

Zdroj: `setup/keys.py`. Kontrola: potvrdené.

**236. Ktoré kľúče po zmene nevyžadujú reštart služieb?**

Odpoveď: Príjemcovia mailov (emails.yaml) a ručný prietok generátora thermal.generator_flow_ls (informatívny odhad výkonu; súbor sa číta znova). Všetky ostatné kľúče po zápise vyžadujú reštart.

Zdroj: `setup/keys.py Key.restart, Key.live`. Kontrola: potvrdené.

**237. V akom poradí sa služby reštartujú po zmene?**

Odpoveď: Najprv iot-master, potom iot-db-archive a nakoniec iot-dashboard, ktorý sa reštartuje vo vlákne po 1 s, aby stihol odpovedať.

Zdroj: `setup/services.py`. Kontrola: potvrdené.

**238. Ako ďaleko smie Setup zmeniť dobu štartu (start.hold_s)?**

Odpoveď: Rozumný rozsah 30 až 600 s (mimo neho treba potvrdenie), tvrdý rozsah 5 až 3600 s (mimo neho zamietnutie).

Zdroj: `setup/keys.py`. Kontrola: potvrdené.

**239. Prečo Setup odmietne zadať stop_hold_s dlhší ako hold_s?**

Odpoveď: Relácia: stop_hold_s musí byť kratší ako hold_s, inak by sa stroj zastavoval pomalšie, než sa spúšťa.

Zdroj: `setup/keys.py _relations`. Kontrola: potvrdené.

**240. Čo hovorí relácia pre ready_max_stable?**

Odpoveď: Musí byť vyššia ako ready_max kondenzátora (teraz 28 °C), inak by stabilný režim nič nepovolil.

Zdroj: `setup/keys.py _relations`. Kontrola: potvrdené.

**241. Aký vzťah musia mať hranice prúdu slučky?**

Odpoveď: loop_low_ma musí byť pod loop_high_ma; navyše loop_low v rozsahu 0–4 mA a loop_high v rozsahu 15–25 mA.

Zdroj: `setup/keys.py`. Kontrola: potvrdené.

**242. Čo sa stane, keď agent navrhne hodnotu, ktorú systém už má?**

Odpoveď: Zamietne sa s hláškou, že hodnota už platí; nič sa nezapíše.

Zdroj: `setup/keys.py check`. Kontrola: potvrdené.

**243. Aké pravidlá platia pre názvy kariet?**

Odpoveď: Najviac 24 znakov, nesmie byť prázdny ani NA, nesmie obsahovať #, ani riadiaci znak; dve karty nemôžu mať rovnaké meno.

Zdroj: `setup/keys.py normalize, _relations`. Kontrola: potvrdené.

**244. Čo sa stane s popiskom kanála zadaným ako „na“?**

Odpoveď: Uloží sa ako NA a kanál sa skryje. Pri kanáloch na jednej karte sa NA do kontroly duplicít nepočíta.

Zdroj: `setup/keys.py normalize`. Kontrola: potvrdené.

**245. Koľko príjemcov mailu je povolených a čo sa s nimi stane?**

Odpoveď: Najviac 20 platných adries, duplicity sa zlúčia, prázdny zoznam sa odmietne.

Zdroj: `setup/keys.py normalize`. Kontrola: potvrdené.

**246. Čo vypíše Setup po zmene teplotných hrán?**

Odpoveď: Prepočítané hrany: generátor štart od 81 °C a stop pod 79 °C; kondenzátor štart pod 27, stop nad 29, so stabilným INVT nad 31; výparník stop pod 17, obnova nad 19.

Zdroj: `setup/keys.py edges`. Kontrola: potvrdené.

**247. Koľko záloh konfigurácie sa drží a kam sa píše zmena?**

Odpoveď: 50 záloh (BACKUP_KEEP) v var/setup-backup/ a každá zmena do var/setup-changes.jsonl.

Zdroj: `setup/yaml_edit.py`. Kontrola: potvrdené.

**248. Zmení úprava YAML okolité komentáre a formát súboru?**

Odpoveď: Nie. Editor mení len hodnotu na riadku a zachová komentáre, odsadenie a štýl (napr. inline zoznamy).

Zdroj: `setup/yaml_edit.py set_value`. Kontrola: potvrdené.

**249. Čo odpovie Assistant a v čom sa líši od Setup-Agenta?**

Odpoveď: Je to poradňa pre obsluhu: vysvetľuje systém, no nenavrhuje a nezapisuje zmeny parametrov. Má vlastný limit a vlastný súbor využitia.

Zdroj: `config/common.yaml, manual_info/agent.py`. Kontrola: potvrdené.

**250. Dá sa cez Setup vynulovať RUN HOURS, napríklad po výmene čerpadla?**

Odpoveď: Áno, vetou „Vynuluj run hours“. Nie je to kľúč v YAML, ale akcia: počítadlo run_seconds v invt_gd20_state sa nastaví na 0 v RAM databáze aj na karte SD. Ide len pri stojacom meniči a chce dvakrát Accept. Stará hodnota ostane v zozname zmien a Revert ju pripočíta späť (len raz). Reštart netreba.

Zdroj: `setup/actions.py, app.py setup_action`. Kontrola: potvrdené.

## Databáza, archív a služby

**251. Na akých portoch bežia databázy?**

Odpoveď: RAM databáza (rýchla, horúca) na 3307 a archív na SD karte na 3306, obe na 127.0.0.1, schéma ejector.

Zdroj: `config/common.yaml database*`. Kontrola: potvrdené.

**252. Ako často sa synchronizuje RAM s archívom a koľko sa drží?**

Odpoveď: Každých 200 s po dávkach do 5000 riadkov. V RAM 24 h, v archíve 90 dní; staršie riadky archívu sa mažú.

Zdroj: `common.yaml archive_sync`. Kontrola: potvrdené.

**253. Ktoré tabuľky sa kopírujú ako história a ktoré ako stav?**

Odpoveď: História: temperature, current_loop, conversion_table, invt_gd20, em2rs_556, control, alarm_event. Stav: control_state, invt_gd20_state, em2rs_556_state, alarm_state, device_link.

Zdroj: `runners/archive_sync.py`. Kontrola: potvrdené.

**254. Prečo sa alarm_state na karte nahrádza celý?**

Odpoveď: Zatvorený alarm z RAM zmizne; keby sa len pridával, po obnove RAM zo SD by sa vrátil a znova zablokoval RUN. Preto je to snapshotová tabuľka.

Zdroj: `runners/archive_sync.py SNAPSHOT_TABLES`. Kontrola: potvrdené.

**255. Aké systémové služby tvoria produkt a kto ich reštartuje?**

Odpoveď: iot-master, iot-dashboard, iot-db-archive, iot-db-warm, iot-kiosk-watchdog a mariadb-hot; iot-converter je vypnutý. Dashboard a master majú Restart=always s 5 s odstupom.

Zdroj: `systemd/*.service`. Kontrola: potvrdené.

**256. Od čoho závisí štart dashboardu a mastera?**

Odpoveď: Od RAM databázy mariadb-hot a od jej obnovy iot-db-warm; bez nich sa nespustia.

Zdroj: `systemd/iot-dashboard.service, iot-master.service`. Kontrola: potvrdené.

**257. Čo robí iot-kiosk-watchdog?**

Odpoveď: Každých 30 s kontroluje dashboard (HTTP), Modbus master a kiosk Chromium; najprv reštartuje len to, čo nebeží (3 zlyhania HTTP, 2 zlyhania kiosku). Reštart celého počítača je posledný krok: najviac 2 reštarty s 15 min odstupom. Po štarte má 120 s odklad.

Zdroj: `kiosk_watchdog.sh, systemd/iot-kiosk-watchdog.service`. Kontrola: potvrdené.

**258. Kde sa berú prihlasovacie údaje databázy?**

Odpoveď: Z prostredia (EJECTOR_DB_*), potom z config/secrets.yaml, až naposledy zo settings; nie sú vo verzovanom YAML.

Zdroj: `core/config.py`. Kontrola: potvrdené.

**259. Ako sa zloží konfigurácia z viacerých súborov?**

Odpoveď: settings.yaml obsahuje len zoznam include (common.yaml a štyri súbory zariadení); súbory sa zlúčia a rovnaký kľúč s odlišnou hodnotou vyvolá chybu „Konflikt nastavenia“. Výsledok sa načíta raz za proces.

Zdroj: `core/config.py load_settings, config/settings.yaml`. Kontrola: potvrdené.

**260. Ako sa počítajú náklady OpenAI?**

Odpoveď: Modul billing číta organizačné náklady po 31-dňových oknách, do 20 strán, 4 pokusy; mena USD, sledovanie od 2026-11-01, kontrola každých 600 s.

Zdroj: `billing/costs.py, common.yaml openai_billing`. Kontrola: potvrdené.

**261. Odkiaľ berie billing kľúč a smie sa uložiť do common.yaml?**

Odpoveď: Admin kľúč patrí do OPENAI_ADMIN_KEY alebo secrets.yaml (openai.admin_key); do common.yaml nepatrí.

Zdroj: `core/config.py, common.yaml`. Kontrola: potvrdené.

**262. Ako často sa obnovujú informácie o hostiteľovi (Raspberry, Tailscale)?**

Odpoveď: Každých 15 minút; po štarte sa 120 s po boote skúša znova každých 20 s. Súbor var/info.yaml a súbor secrets.yaml sa v ňom nevypisuje.

Zdroj: `hostinfo.py`. Kontrola: potvrdené.

**263. Čo je secrets.yaml.example?**

Odpoveď: Vzor tajného súboru bez hesiel: hmi (service_password, session_secret), database, smtp a openai. Skutočný secrets.yaml nie je v gite.

Zdroj: `config/secrets.yaml.example, .gitignore`. Kontrola: potvrdené.

**264. Aké tabuľky vytvára schéma databázy?**

Odpoveď: control, control_state, conversion_table, current_loop, fault_log, system, system_info, temperature, device_link, alarm_state, alarm_event, em2rs_556 (+_state) a invt_gd20 (+_state).

Zdroj: `sql/ schéma a migrácie`. Kontrola: potvrdené.

## Konfigurácia

**265. Ktoré funkcie systému sa dajú zapnúť alebo vypnúť v YAML?**

Odpoveď: Converter (vypnutý), AI agenti Setup a Assistant (enabled), kavitačný dohľad (cavitation.enabled), setup meniča (setup.enabled), p7 trim (p7_trim.enabled), billing a externý stop meniča.

Zdroj: `common.yaml, devices/*.yaml`. Kontrola: potvrdené.

**266. Ktoré kľúče sú v YAML označené ako neaktívne?**

Odpoveď: modbus.method, pressure.feedback_input, pid_defaults, commands.pid_feedback_command, monitoring.ai1 a celý blok valve.pressure_interlock (plán poistky). Python ich nečíta, zmena nemá účinok.

Zdroj: `komentáre NEAKTÍVNE v config`. Kontrola: potvrdené.

**267. Čo sa nedá meniť cez Setup-Agenta?**

Odpoveď: Modbus parametre, PID konštanty P09.xx, slave ID, periódu poll cyklu, tajomstvá a ľubovoľný kľúč mimo zoznamu KEYS.

Zdroj: `setup/keys.py KEYS`. Kontrola: potvrdené.

**268. Aké prístupové práva má Assistant k súborom?**

Odpoveď: Rovnaké čítanie kódu ako Setup-Agent, ale bez zápisu a bez návrhu zmien.

Zdroj: `common.yaml manual_info_agent`. Kontrola: potvrdené.

**269. Čo sa stane po zmene YAML bez reštartu služieb?**

Odpoveď: Nič: konfigurácia sa číta raz pri štarte procesu. Zmena sa prejaví až po reštarte iot-master a iot-dashboard.

Zdroj: `core/config.py load_settings cache`. Kontrola: potvrdené.
