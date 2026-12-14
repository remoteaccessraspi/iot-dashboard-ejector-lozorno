# Karta Test-Plans

Karta je len v servise. V menu sa volá Test-Plans a na mobile v menu ostáva. Mimo servisu ju obsluha nevidí. Zoznam plánov je v `config/test_plans.yaml`. Teraz je tam jeden plán, Pump test. Naraz je otvorený len jeden.

Confirm plán otvorí. Potom sú tlačidlá Manual, Automatic, RUN a STOP.

Tlačidlá: Confirm otvorí vybraný plán, naraz jeden. End test čerpadlo zastaví, ventil vráti do AUTO a PID sa vráti, keď menič stojí. Manual zapne ručnú frekvenciu, najprv 0 Hz a potom P00.06 = 8. Automatic vráti riadenie tlakom, P00.06 = 7. RUN spustí menič v servisnom behu, STOP ho zastaví. Pri Manual sú − a + krok 0,5 Hz v rozsahu 0–50 Hz a SET odošle zadanú frekvenciu; mimo rozsahu sa nepošle. Pri Automatic SET odošle žiadaný tlak v kPa.

Manual zadáva frekvenciu v limite plánu. Pri Pump test je to 0–50 Hz s krokom 0,5 Hz, tlačidlami − a + a tlačidlom SET. Hodnota mimo limitu sa do meniča nepošle. Zapnutie Manual dá menič najprv na 0 Hz a až potom prepne zdroj frekvencie A na ručné zadávanie, parameter P00.06 = 8. Poradie je také preto, aby menič neprevzal starú frekvenciu.

Automatic vracia riadenie tlakom v kPa a zdroj frekvencie A na procesný PID, P00.06 = 7. Odchod z karty na inú stránku urobí to isté a plán ostane otvorený.

End test alebo odhlásenie zo servisu čerpadlo zastaví, expanzný ventil vráti do AUTO a zdroj frekvencie vráti na PID. Návrat na PID po skončení plánu prebehne, keď menič stojí. Pri štarte mastera a zo Setup-Agent sa P00.06 nezapisuje.

Kým je plán otvorený a servisná relácia je čerstvá, nové alarmy sa nezakladajú, mail neodíde a automatický stop od teploty, zatvoreného ventilu a kavitácie sa neurobí. Rozopnuté S4 menič zastaví aj počas plánu. Už zapnuté alarmy ostanú a samy sa nepotvrdia.

Pump test dá expanzný ventil do Manual a na 50 %. Pri stojacom meniči a platnej polohe povel čaká a ventil sa pohne, až keď čerpadlo beží.

Na karte je p_gen_prim_from_frq raz, pod výberom plánu, v kPa. Je to AI2 meniča. Slučka p_gen_prim je iný snímač.

Zobrazené hodnoty po potvrdení plánu: Drive je RUN alebo STOP meniča. External stop ON je rozopnuté S4. Frequency je skutočná frekvencia v Hz, Set frequency je žiadaná frekvencia z meniča. Frequency source je aktuálne nastavenie v meniči, nie posledný príkaz. Na karte je text Pressure control (internal PID regulator). Znamená to, že tlak riadi interný PID regulátor meniča. Manual frequency je ručná frekvencia. Po stlačení Manual sa popis zmení na Manual frequency, po Automatic späť na Pressure control (internal PID regulator). Valve je režim a skutočná poloha v percentách. Valve phase je fáza pohybu ventilu: IDLE pokoj, HOMING referencia, POSITION_MOVE jazda na polohu, TRIM_SETTLE čakanie po doladení, ALARM porucha pohybu. Poznámka Alarms off znamená vypnuté nové alarmy. Leaving this card switches back to Automatic je návrat na PID pri odchode z karty. Valve moves to the target when the pump is running znamená, že posun na cieľ čaká na beh čerpadla.

Červené alarmy sú hore pod menu. Žlté warningy sú dole na karte. Ack majú len alarmy a len v servise.
