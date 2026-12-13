# Archivované teploty v AI Service Center

Úloha pre projekt AI Service Center. HMI na Pi sa nemení. Grant sa nerieši.

Lozorno diagnostika na otázku o hodine, dni alebo týždni odpovedá z posledných 10 minút. Archív na Pi už správne čísla vracia. Connector ich nevolá.

## Čo je pokazené

`POST /api/lozorno/ask` na otázku o teplote za hodinu, deň alebo týždeň na pozadí zavolá HMI takto:

```http
GET /api/live
```

Bez `minutes`, bez `hours` a bez hlavičky s otázkou. Volanie príde z `100.85.194.57`. Hlavičky sú len `accept`, `accept-encoding`, `connection`, `host` a `user-agent`. HMI preto vráti predvolené živé okno grafu: posledných 10 minút a 120 bodov.

Connector z tých bodov sám zostaví `facts.results[]`:

| pole | čo tam dnes je |
| --- | --- |
| `metric_id` | kanál z otázky, napríklad `t_cond_in` |
| `source_path` | `/api/live` |
| `window_hours` | `null` |
| `sample_count` | `120` |
| `aggregation` | `raw` |
| `interval_hint_s` | `5` |
| `stats` | min, max, avg a count spočítané z tých 120 bodov |

Polia `stats`, `window_minutes` a `window_hours` z tela `/api/live` sa do faktov nekopírujú. Ich doplnenie na HMI odpoveď nezmení. Model potom 10-minútové minimum a maximum vyhlási za týždeň.

Overené 12. 12. 2026 o 18:16 na otázke „Aké je minimum a maximum teploty t_cond_in za posledný týždeň?“:

- body `t_cond_in` od 18:06:04 do 18:15:59
- `stats.min` 17,2, `stats.max` 17,3, `stats.count` 120
- text: minimum 17,2 °C, maximum 17,3 °C, okno asi 10 minút

V tom istom čase archív za 7 dní:

- `t_cond_in` minimum 15,4 °C, maximum 17,5 °C, priemer 16,3 °C, 120925 platných vzoriek

Klient v `static/app.js` (`?v=kiosk10`) na `/api/lozorno/ask` posiela len otázku. Výber URL je v serverovom konektore, nie v prehliadači.

## Čo má connector volať

Základná adresa HMI ostáva tá, ktorú connector už používa. Mení sa cesta a parameter.

```http
GET /api/history?hours=1
GET /api/history?hours=24
GET /api/history?hours=168
```

| otázka obsahuje | `hours` |
| --- | --- |
| hodinu | `1` |
| deň | `24` |
| týždeň | `168` |

`hours=168` trvá približne 10 s. Krátky timeout nesmie spadnúť späť na `/api/live`.

Odpoveď, z ktorej sa skladá veta, je `stats`, nie pole `time` ani `t.t1`…`t.t8`.

Pri `hours` 1 a 24 je `stats` spočítané zo všetkých vzoriek horúcej databázy ešte pred zriedením grafu na 500 bodov. Zriedená séria minimum a maximum zahodí. Pri `hours=168` je `series` rovné `omitted`, `time` je prázdne a `stats` je agregát archívu. Týždeň v horúcej databáze nie je.

`stats.channels[]` má `column`, `name`, `n` a pri nenulovom `n` aj `min`, `max`, `avg` a `n_below_81`. Priemer je zaokrúhlený na 0,1 °C. Vzorka −999 sa nepočíta. `n_below_81` počíta prísne `hodnota < 81`.

Kanály z otázok:

| meno | stĺpec |
| --- | --- |
| `t_evap_in` | `t1` |
| `t_gen_in` | `t3` |
| `t_cond_in` | `t6` |

Do faktov pre tieto otázky patrí kanál z `stats.channels`, kde `name` sedí s otázkou:

- `source_path` je `/api/history?hours=` s použitou hodnotou
- `window_hours` je 1, 24 alebo 168
- `sample_count` je `n`
- `stats.min`, `stats.max`, `stats.avg` a `stats.count` sú `min`, `max`, `avg` a `n` z tohto kanála
- pri otázke na podiel pod 81 °C je podiel `n_below_81 / n`
- `points` ostanú prázdne

Keď v `points` ostanú body z `/api/live`, model z nich znova spočíta 17,2–17,3 a archív ignoruje.

`/api/live` ostáva len pre aktuálne živé okno grafu. Na hodinu, deň a týždeň sa nevolá.

## Päť otázok

Porovnať s `GET /api/history` v tej istej minúte. Čísla sa s časom menia. Porovnáva sa zhoda s čerstvým `stats`, nie so snímkou nižšie.

1. Aké je minimum a maximum teploty t_gen_in za posledný deň?
2. Aké je minimum a maximum teploty t_cond_in za posledný týždeň?
3. Aké je minimum a maximum teploty t_evap_in za poslednú hodinu?
4. Aký je priemer teploty t_gen_in za poslednú hodinu a koľko platných vzoriek doň vošlo?
5. Koľko percent vzoriek t_gen_in za posledný deň je pod štartovacou hranou 81 °C?

Kontrola z archívu 12. 12. 2026 večer, len ako orientácia:

| otázka | archív |
| --- | --- |
| deň `t_gen_in` | 15,7–16,4 °C, všetky vzorky pod 81 °C |
| týždeň `t_cond_in` | 15,4–17,5 °C |
| hodina `t_evap_in` | 16,2–16,2 °C |
| priemer hodiny `t_gen_in` | 15,9 °C |
| podiel dňa pod 81 °C | 100 % |

`stats` nemá časovú značku extrému. Do vety patrí hodnota z `stats`. Čas sa nemá doplniť z 10-minútových bodov.

## Čo do odpovede nepatrí

Súbor `pi_mirror/kontrola-50-otazok.md` je snímka z 7. 12. 2026. Z neho sa nesmú brať počty ani teploty, najmä 682 vzoriek, 15,4 °C, 17242 vzoriek, rozsah 14,5–15,5 °C a priemer 14,74 °C.

Odmietnuť treba aj vetu, ktorá má `source_path` `/api/live`, `window_hours` null, count 120, alebo minimum a maximum 17,2 a 17,3 ako týždeň `t_cond_in`.

## Overenie

1. Nájsť miesto, ktoré pre Lozorno diagnostiku skladá `facts.results` a volá `GET /api/live`.
2. Pri hodine, dni a týždni volať `GET /api/history?hours=` podľa tabuľky a naplniť fakty z `stats.channels`.
3. Znova poslať päť otázok cez `POST /api/lozorno/ask`.
4. V tej istej minúte porovnať text s `stats` z rovnakej adresy HMI.
5. `source_path` je `/api/history`, `window_hours` je 1, 24 alebo 168 a `points` sú prázdne.

## Mimo tejto opravy

Nemeniť Lozorno HMI. Nespúšťať na konektore `shell.exec`, `source.read` ani `source.write`. Nevypisovať heslo ani API kľúč. Grant, `rate_limited` a `over_absolute_ceiling` sú iná, už neaktuálna vetva.
