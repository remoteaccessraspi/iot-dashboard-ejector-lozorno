# Oprava grantu v AI Service Center

Aktuálna úloha je v `docs/ai-service-center-archiv-teplot.md`. Tento súbor popisuje staršiu vetvu grantu.

Úloha pre projekt AI Service Center. HMI na Pi sa nemení.

Vydanie grantu už funguje. Otázka v Lozorno diagnostike grant nepoužije, provider vráti `rate_limited` a text je náhrada z prehľadu zbernice.

## Stav grantu

Aplikácia je `http://127.0.0.1:8000/`, mód `lozorno_readonly`. Admin je `remoteaccessraspi`. CSRF je `csrf_token` z `GET /api/health`, hlavička `X-CSRF-Token`. Heslo ani API kľúč do tohto súboru nepatria.

`GET /api/health` večer 12. 12. 2026:

| pole | hodnota |
| --- | --- |
| active | true |
| revoked | false |
| remaining | 3 |
| used | 0 |
| max_reservations | 3 |
| model | gpt-4o |
| absolute_live_calls_ceiling | 253 |
| live_calls | 250 |
| ai_ceiling | 12 |
| ai_call_limits | false |

`ai_call_limits: false` je v UI veta „AI budget: bez stropu“. Ask ide na poskytovateľa bez rezervácie grantu.

## Chyba

`POST /api/lozorno/ask` s otázkou a `use_openai: true` vráti HTTP 200:

- `status`: `unavailable`
- `reason`: `rate_limited`
- `answer_kind`: `model`
- text v UI: „Poskytovateľ odmietol ďalšie volanie. Požiadavka sa neopakovala.“

Po volaní ostane `remaining` 3, `used` 0 a `live_calls` 250. Trvá to asi 6–10 s, čiže provider sa raz kontaktuje a volanie sa neopakuje.

To isté vyšlo pri týchto telách. Žiadne z nich rezerváciu nespustilo:

- `use_openai: true`
- `use_openai: false` a `use_code_analysis: true`
- pridané `model: "gpt-4o"` a `provider: "openai_api"`
- pridané `use_grant: true`
- výber `POST /api/models/selection` na `openai_api` / `gpt-4o` aj na `gpt-4o-mini`

Klient v `static/app.js` (`?v=kiosk9`) posiela len `question`, `use_openai`, `use_code_analysis` a `use_claude`. Políčka `#lozornoUseOpenai` v stránke nie sú, takže tlačidlo Opýtať sa posiela `use_openai: false`. Grantový formulár posiela len `max_reservations` a `ttl_s`.

Náhrada pri `rate_limited` často neodpovie na otázku. Pri téme `electrical_hw` text kopíruje prehľad z `docs/lozorno/knowledge_base.md` (CK-3083ES 33/34, CK-7082E slave 3, GD20, EM2RS 600/650, rozmery CK-3083ES približne 120 × 105 × 35). V `facts.knowledge.hits` sú pritom `knowledge_base.md`, `inventory.md` a `data_dictionary.json`.

## Čo má ask spraviť

Keď je grant aktívny a `remaining` > 0, diagnostická otázka s `use_openai: true` má rezervovať jednu položku grantu a zavolať model z grantu (`gpt-4o`).

Po úspechu:

- `status` je `ok`, `reason` nie je `rate_limited`
- `remaining` klesne o 1
- text odpovedá na otázku

Kontrolná otázka: „Na ktorých svorkách je pripojený p_gen_prim?“

Očakávaný obsah: p_gen_prim je prúdová slučka 4–20 mA ako i6 na CK-7082E. Mínus je svorka 11, plus je svorka 12.

HMI na Pi to tak vracia z `POST /api/manual-info/chat`. ASC dnes vráti prehľad zbernice.

Ďalšie vzorky, ktoré náhrada nevie:

| otázka | čo v texte má byť | čo ASC vráti |
| --- | --- | --- |
| svorky t_gen_in | CK-3083ES, kanál t3, S 7, D 8 a 9 | sedí |
| rozmery modulu prúdovej slučky | CK-7082E, šírka 95 mm, výška 110 mm, hĺbka 30 mm | sedí |
| svorky t_cond_in a t_evap_in | t1 S 1, D 2 a 3; t6 S 20, D 21 a 22 | prehľad zbernice |
| voľné svorky medzi kanálmi 4 a 5 | 13, 14, 15 a 16 | prehľad zbernice |
| rozsah i6 a tlak p6 | 4–20 mA lineárne na 0–1500 kPa | mapa kanálov, bez 1500 kPa |
| rozsahy p7, p8 a prietokov | p7 0–220 kPa, p8 0–400 kPa, prietoky 0–12,5 l/s | mapa kanálov, bez 220 a 400 |
| zdvih, pulzy, homing | 600 krokov, 200 pulzov/otáčku, homing 650 CLOSE | `neviem_rozpoznat_otazku` |
| minimum a maximum t_gen_in za deň | denné minimum a maximum t_gen_in | okno asi 10 minút |
| minimum a maximum t_cond_in za týždeň | t_cond_in za 7 dní | okno asi 10 minút kanála t_gen_in |

`rate_limited` sa smie vrátiť až keď rezervácia prebehla a poskytovateľ volanie odmietol. Dovtedy sa nesmie vrátiť prehľad z `knowledge_base.md`. Odmietnuté volanie, ktoré nič nerezervovalo, nesmie zvyšovať `live_calls`.

Strop etapy ostáva 12. Vydanie naďalej berie len `max_reservations` 1–12 a `ttl_s` 60–86400. Klient nesmie strop obísť vlastným `absolute_live_calls_ceiling`.

## Vydanie, ktoré už prešlo

Pred opravou stropu bol grant odvolaný, `remaining` 0, `live_calls` 250 a `absolute_live_calls_ceiling` 121. `POST /api/admin/ai-grant` vracal `422` `over_absolute_ceiling`. Telo bez `max_reservations` vracalo `invalid_max`. `PUT` a `DELETE` sú 405. Reset endpointy nie sú.

Teraz je strop 253 a grant s `max_reservations` 3 je aktívny. Túto vydávaciu vetvu nevracať. Nová chyba je v ceste `POST /api/lozorno/ask`.

## Overenie

1. Nájsť handler `POST /api/lozorno/ask` a miesto, kde vznikne `rate_limited` skôr, než sa odpočíta `remaining`.
2. Pri aktívnom grante poslať otázku na svorky `p_gen_prim` s `use_openai: true`.
3. `remaining` klesne z 3 na 2. Text obsahuje svorky 11 a 12 a modul CK-7082E.
4. Rovnako preveriť rozsah i6 na 0–1500 kPa a denné minimum a maximum `t_gen_in`. Denné okno nie je interval asi 10 minút a týždeň `t_cond_in` nie je kanál `t_gen_in`.
5. `GET /api/admin/ai-grant` ostane `active: true` a `revoked: false`.

## Archivované teploty

Toto je zásadná chyba odpovede. HMI na otázky o hodine, dni a týždni číta archív. AI Service Center na tie isté otázky volá `GET /api/live` bez parametra a bez hlavičky s otázkou. Volanie ide z `100.85.194.57`, hlavičky sú len `accept`, `accept-encoding`, `connection`, `host`, `user-agent`. HMI teda nevie, či ide o hodinu, deň alebo týždeň, a vráti predvolené živé okno: posledných 10 minút, 120 bodov.

Connector z tých bodov sám spočíta `facts.results[].stats` a nechá `window_hours` null. `source_path` je `/api/live`. Polia `stats`, `window_minutes` a `window_hours` z tela `/api/live` do faktov neprejdú. Overené 12. 12. 2026 o 18:16: otázka na týždeň `t_cond_in` dostala body 18:06–18:16, min 17,2, max 17,3, count 120, a text to vydal za týždeň. Archív za 7 dní má pre `t_cond_in` minimum 15,4 °C a maximum 17,5 °C.

Doplnenie polí na `/api/live` túto vetu neopraví. Opraviť sa musí výber URL v konektore.

Presné štatistiky sú v `GET /api/history?hours=`:

| obdobie | požiadavka | pole |
| --- | --- | --- |
| hodina | `hours=1` | `stats` |
| deň | `hours=24` | `stats` |
| týždeň | `hours=168` | `stats` |

`stats.channels[]` má `name`, `min`, `max`, `avg`, `n` a `n_below_81`. Vzorka −999 je vynechaná. Hodnoty sú zo všetkých vzoriek, nie zo zriedeného grafu. Pri `hours=168` grafová séria v odpovedi nie je.

Kontrolné čísla z archívu 12. 12. 2026 večer: hodina `t_gen_in` priemer 15,9 °C; deň `t_gen_in` 15,7–16,4 °C a 100 % pod 81 °C; hodina `t_evap_in` 16,2–16,2 °C; týždeň `t_cond_in` 15,4–17,5 °C. Počty vzoriek sa s časom menia, HMI ich ráta z archívu v okamihu otázky.

Connector má pri otázke na hodinu, deň alebo týždeň volať príslušné `hours` a do odpovede dať `stats` toho kanála. `/api/live` je len živé okno grafu.

## Mimo tejto opravy

Nemeniť Lozorno HMI, `docs/agent/pravidla.md` ani kritériá diagnostiky. Nespúšťať na konektore `shell.exec`, `source.read` ani `source.write`. Nevypisovať heslo ani API kľúč.
