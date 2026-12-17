# Karta Test-Plans

Karta je len v servise. V menu sa volá Test-Plans a na mobile v menu ostáva. Mimo servisu ju obsluha nevidí. Zoznam plánov je v `config/test_plans.yaml`. Sú tam Pump test a Valve test. Naraz je otvorený len jeden.

Confirm otvorí vybraný plán. Výber ostáva povolený a zmena výberu hneď potvrdí druhý plán. Prepnutie nezapíše polohu ventilu. Už zadanú frekvenciu tiež neprepíše. Pump test sa otvorí v ručnej frekvencii. Keď frekvencia ešte nie je zadaná, začne na 0 Hz a menič potom ide na P00.06 = 8. Valve test prepne ventil do Manual.

Tlačidlá Pump test: − a + krok 0,5 Hz v rozsahu 0–50 Hz a SET odošle frekvenciu. Mimo rozsahu sa nepošle. RUN stlač až vtedy, keď Set frequency ukáže zadané Hz. RUN spustí menič v servisnom behu na tejto frekvencii, STOP ho zastaví. Ďalší SET za behu Hz zmení a nový RUN netreba. Valve test má −, + a SET. SET polohu uloží, RUN posun spustí a STOP ho zastaví.

Manual zadáva frekvenciu v limite plánu. Pri Pump test je to 0–50 Hz s krokom 0,5 Hz, tlačidlami − a + a tlačidlom SET. Hodnota mimo limitu sa do meniča nepošle. Pump test po Confirm prepne P00.06 na 8. RUN zdroj neprepína. Za behu ide najprv frekvencia. Stojaci menič, ktorý ju odmietne, dostane zdroj skôr a frekvenciu hneď znova. Najprv SET, potom RUN. RUN stlač až vtedy, keď Set frequency ukáže zadané Hz. Ďalší SET za behu Hz zmení a nový RUN netreba. RUN je sivý, kým v tomto otvorení neprejde SET alebo −/+.

End test a odchod z karty vrátia uložený zdroj. Keď bol pred kartou interný PID, P00.06 ide späť na 7. Prepnutie plánu túto frekvenciu nevypne. Pri štarte mastera a zo Setup-Agent sa P00.06 nezapisuje.

Prvý Confirm zapamätá režim a polohu ventilu, beh čerpadla, zdroj frekvencie, frekvenciu a žiadaný tlak. Ďalší Confirm iného plánu tento záznam neprepíše. Pump test ventilu polohu nezadá. Valve test berie 0 až 100 % aj v STOP. Alarm ventilu tento posun nezastaví. Bez platného Homingu sa posun nezačne. Kým Valve test polohu drží, stojace čerpadlo ventil na park nepošle. STOP na karte pohyb zastaví a alarm z nedotiahnutej polohy neurobí. Frekvencia zadaná v Pump test ostane aj po návrate do Valve test.

End test, odchod z karty aj odhlásenie zo servisu zapíšu zapamätaný stav späť a plán zatvoria. To isté spraví vypršanie servisnej relácie. Odchod sa pozná podľa toho, že karta prestane posielať dotaz, asi po 15 sekundách. End test spraví ten istý návrat hneď. Čerpadlo sa zastaví len vtedy, keď pred kartou stálo. Obnovenie stránky návrat nespustí.

Kým je plán otvorený a servisná relácia je čerstvá, nové alarmy sa nezakladajú, mail neodíde a automatický stop od teploty, zatvoreného ventilu a kavitácie sa neurobí. Rozopnuté S4 menič zastaví aj počas plánu. Už zapnuté alarmy ostanú a samy sa nepotvrdia.

Pump test aj Valve test ukazujú p_gen_prim_from_frq, v kPa. Keď je plán otvorený, je v tabuľke. Bez otvoreného plánu sa neukazuje. Je to AI2 meniča. Slučka p_gen_prim je iný snímač.

Hodnoty v spoločnej tabuľke oboch plánov: FRQ Drive je RUN alebo STOP meniča. External stop ON je rozopnuté S4. Frequency je skutočná frekvencia v Hz, Set frequency je žiadaná frekvencia z meniča. Frequency source je aktuálne nastavenie v meniči, nie posledný príkaz. Pressure control (internal PID regulator) znamená, že tlak riadi interný PID regulátor meniča. Manual frequency je ručná frekvencia. Keď menič prejde na ručnú frekvenciu, popis je Manual frequency. Po návrate na interný PID je Pressure control (internal PID regulator). Poznámka Alarms off znamená, že počas plánu sa nové alarmy nezakladajú. Switching plans does not move the valve znamená, že prepnutie plánu ventilom nepohne.

Valve test má hore nastavenie 0 až 100 % tlačidlami −, +, SET, RUN a STOP. SET posun nespustí. RUN je sivý, kým SET alebo −/+ v tomto otvorení polohu neuloží. Oba plány majú v paneli System vpravo tú istú tabuľku: FRQ Drive, External stop, Frequency, Set frequency, Frequency source, tlak, a pod ňou kruh s Valve Actual Position, Set position a State. State je Idle, keď ventil stojí, Active, keď ide, a Alarm pri poruche pohybu. Prepínanie plánov kvôli aktuálnemu nastaveniu netreba. Keď poloha nie je platná, karta napíše Homing required before a position move.

End test or leaving this card restores the state from when the card was opened znamená návrat do stavu spred prvého Confirm. Táto veta je pri oboch plánoch.

Červené alarmy sú hore pod stavovým riadkom. Žlté warningy sú dole na karte. Ack majú len alarmy a len v servise.
