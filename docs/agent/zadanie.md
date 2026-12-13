# Zadanie — karta Setup-Agent s AI agentom

Stav: implementované 15. novembra 2026 (`iot_core/setup/`, `/setup`).

## Účel

Kritériá v YAML sú pre zákazníka nezrozumiteľné. Karta Setup-Agent (`/setup`) mu dovolí povedať po slovensky, čo chce zmeniť („štart generátora až od 85 °C“, „pridaj mail technika“). AI agent vetu preloží na zmenu povoleného kľúča a ukáže ju. Otázku na svorku, napríklad na ktorý pin je `t_gen_in`, odpovie z tabuliek zapojenia v `pravidla.md` a nič nenavrhne. Súbor zapíše až Python po kliknutí na Accept.

Agent sa riadi manuálom `docs/agent/pravidla.md`. Toto zadanie popisuje kartu, backend a zápis okolo neho.

## Kto a kde

- Odkaz **Setup-Agent** v navigácii, za kartou ventilu. Vidno ho len pri otvorenom servise, rovnako ako karty zariadení, a nie na mobile.
- Stránka `/setup` bez servisnej relácie vráti to isté ako ostatné servisné stránky (`_service_page`).
- Všetky API karty (`/api/setup/*`) idú cez `_setup_api`: bez servisnej relácie 401, z telefónu 403.
- Každá akcia v karte predlžuje servisnú reláciu ako ostatné karty (`/api/hmi/activity`).

## Tok jednej požiadavky

1. Zákazník napíše vetu a odošle ju.
2. Backend zloží správy pre model:
   - systémová správa: celý `pravidla.md`
   - druhá systémová správa: aktuálne hodnoty všetkých povolených kľúčov priamo zo súborov na disku (nie z cache procesu) a stav meniča (beží / stojí)
   - úryvky manuálov nainštalovaných zariadení, keď sa otázka s nimi prekrýva
   - kapitoly z `docs/latex/riadiaci-system-ejektorove-chladenie.tex`, keď sa otázka týka správania alebo nastavenia; heslá a vzdialené pripojenie sa neposielajú
   - správa z `iot_core/setup/program.py`: čo master pri štarte zapíše alebo len číta, ktoré YAML Python neberie, a posledná vzorka meniča a budiča z journalu `iot-master`
   - história rozhovoru z tejto relácie
   - veta zákazníka
3. Keď je `setup_agent.code_lookup` zapnuté (predvolene áno) a veta je o správaní (teplota, beh, stop, alarm, ventil, kavitácia, menič) alebo o význame položky na karte, prvé kolo musí zavolať `search_code` alebo `read_file`. Pri položke sa hľadá jej nápis, nie len názov karty. Backend prečíta len `iot_core`, `tests`, `config/devices`, `config/common.yaml`, `docs/agent`, `static/js`, `templates` a opis systému. Zhoda celého slova a riadok karty majú prednosť pred výskytom vnútri dlhšieho mena. `secrets.yaml`, `.env` a cesta mimo stromu sa odmietnu. Z textu pre model sa zmažú adresy registrov, slave ID, baud, parita a riadky s heslom alebo kľúčom. Najviac `code_lookup_steps` kôl (predvolene 3, nanajvýš 5), potom ide konečná odpoveď. Holý návrh zmeny kľúča nástroje nevynucuje. Assistant má tie isté nástroje na čítanie (`manual_info_agent.code_lookup`) a tie isté lokálne odpovede na zoznam kanálov, svorky a minimum a maximum nameranej teploty. Návrh zmien nerobí.
4. Model vráti JSON podľa schémy nižšie.
5. Backend návrh overí. Čo neprejde, z návrhu vypadne a karta povie prečo.
6. Karta ukáže odpoveď agenta a pod ňou kartičku návrhu: kľúč, stará hodnota, nová hodnota, prepočítané hrany, či treba reštart. Tlačidlá **Accept** a **Cancel**.
7. Po Accept backend overí znova a zapíše.
8. Karta ukáže výsledok a pri potrebe reštartu banner „Zmena čaká na reštart“.

Model nezapisuje súbory, nereštartuje službu a na Modbus nič neposiela. Smie len čítať kód cez dva nástroje vyššie. Jeho výstup pre kartu je text a návrh.

## Výstup modelu

Structured Outputs (JSON schema, `strict`), aby sa návrh dal strojovo overiť:

```json
{
  "reply": "text pre zákazníka po slovensky",
  "understood": "veta zákazníka vlastnými slovami",
  "question": true,
  "changes": [
    {"key": "channels.t3.ready_min", "new": "85"}
  ]
}
```

- `understood` je text. Keď niet čo zhrnúť, je prázdny reťazec. `new` je text, nie číslo. Starú hodnotu Python z modelu neberie.
- `question: true` znamená, že agent sa pýta a `changes` je prázdne.
- `key` je identifikátor zo zoznamu povolených kľúčov, nie cesta k súboru. Súbor k nemu priradí Python.
- Hrany a potrebu reštartu si Python počíta sám. Číslu od modelu v týchto veciach neverí.
- Jeden návrh môže meniť viac kľúčov naraz (stred aj hysteréza). Accept zapíše všetky alebo žiadny.

## Zoznam povolených kľúčov

Jediný zdroj pravdy je Python modul `iot_core/setup/keys.py`. Pre každý kľúč:

| Pole | Význam |
|------|--------|
| `key` | identifikátor, napr. `channels.t3.ready_min` |
| `file` | pevný súbor, napr. `config/devices/ck_3083es_8ch.yaml` |
| `path` | cesta v YAML toho súboru |
| `type` | int, float, bool, zoznam mailov, alebo číslo / `na` |
| `soft` | rozumný rozsah z `pravidla.md`; mimo neho chce druhé potvrdenie |
| `hard` | absolútna hranica; mimo nej sa návrh zamietne |
| `restart` | áno pre súbory zariadení a `common.yaml`, nie pre `emails.yaml` |

Prvá verzia obsahuje presne kľúče, ktoré `pravidla.md` označuje ako zapisovateľné:

- teploty: `start.hold_s`, `start.stop_hold_s`, `channels.t3/t6/t1.ready_min/ready_max/ready_hyst`, `channels.t6.ready_max_stable`
- kavitácia: `cavitation.enabled`, `min_kpa`, `confirm_s`, `frequency_limit_hz`
- `common.yaml`: `alarms.loop_low_ma`, `loop_high_ma`, `loop_max_age_s`, `ready_max_age_s`, `ready_max_gap_s`, `cavitation_max_age_s`, `cavitation_arm_lookback_s`, `comm_fail_cycles`, `hmi.service_idle_min`
- ventil: `valve.park_percent`, `valve.closed_stop_percent`
- menič: `drive.acceleration_s`, `drive.deceleration_s` (P00.11 a P00.12, rampy v sekundách)
- `emails.yaml`: `recipients`
- názvy kariet: `card.ck_3083es_8ch`, `card.ck_7082e_8ch`, `card.invt_gd20`, `card.em2rs_556` (kľúč `alias` v súbore zariadenia, 1 až 24 znakov, nie `NA`, bez `#`, navzájom rôzne). Mená kanálov (`name`) ostávajú zakázané, podľa nich hľadá kanál štart a alarmy.
- zobrazované názvy kanálov: `channels.t1.label` až `channels.t8.label`, `channels.i1.label` až `channels.i8.label` a `channels.p1.label` až `channels.p8.label`. HMI ukazuje `label` a riadok skryje, keď je `NA`. Logika ďalej hľadá `name`. `name` Setup-Agent nezapisuje. Text má 1 až 24 znakov, nie je prázdny a nemá `#`. `NA` sa smie opakovať. V skupine t, v skupine i a v skupine p sú ostatné nápisy navzájom rôzne.

Väzby medzi kľúčmi, ktoré Python kontroluje po zložení návrhu so súčasným stavom:

- `stop_hold_s < hold_s`
- `ready_max_stable > ready_max`
- `loop_low_ma < loop_high_ma`
- hysteréza nie je záporná
- `closed_stop_percent` je číslo 0 až 100 alebo `na` bez ohľadu na veľkosť písmen
- `recipients` sú platné adresy a zoznam nie je prázdny

Test overí, že každý kľúč zo zoznamu v YAML existuje, nie je označený NEAKTÍVNE a `pravidla.md` ho spomína. Keď sa manuál a zoznam rozídu, test padne.

## Zápis

- Zámok súboru (`fcntl`), aby dva klienti nezapisovali naraz.
- Pred zápisom znova prečítať súbor. Keď stará hodnota nesedí s tým, čo videl zákazník, zápis sa zruší s hláškou „The file changed in the meantime. Repeat the proposal.“.
- Zmena sa robí v texte, len hodnota na riadku daného kľúča. Komentáre, poradie a odsadenie ostanú. PyYAML `dump` sa nepoužije, lebo by zmazal komentáre NEAKTÍVNE.
- Po úprave sa starý aj nový text súboru načíta cez YAML. Musí sa zmeniť presne navrhnutý kľúč a nič iné. Inak sa nezapíše.
- Zápis cez dočasný súbor a `os.replace`, aby výpadok napájania nenechal polovičný YAML.
- Kópia pôvodného súboru do `var/setup-backup/` s časom v mene. Drží sa posledných 50.
- Záznam o zmene do `var/setup-changes.jsonl`: čas, veta zákazníka, kľúč, stará a nová hodnota, či bolo druhé potvrdenie.

Karta má zoznam posledných zmien s tlačidlom **Revert**. Vrátenie ide tou istou cestou ako nový návrh, vrátane overenia a súhlasu.

## Reštart

Python vie z kľúča, či zmena potrebuje reštart `iot-master`, `iot-dashboard` a `iot-db-archive`. Karta drží banner, kým beží proces starší ako posledný zápis do súborov konfigurácie.

Tlačidlo **Restart** v banneri je povolené len keď menič stojí. Backend stav overí znova tesne pred reštartom. Sudoers `systemd/sudoers-iot-ejector` už dovoľuje tieto reštarty bez hesla. Dashboard reštartuje sám seba posledný cez daemon vlákno po krátkom oneskorení, aby HTTP odpoveď stihla odísť, a stránka sa po návrate služby obnoví.

## Model a náklady

- Nový blok `setup_agent` v `config/common.yaml`: `enabled`, `model`, `timeout_s`, `max_output_tokens`, `daily_limit`, `code_lookup`, `code_lookup_steps`.
- Predvolené: `gpt-4.1-mini`, 30 s, 800 tokenov, 100 požiadaviek denne, čítanie kódu zapnuté, 3 kolá.
- Pod rozhovorom je počet otázok dnes voči `daily_limit`. Tokeny ani doláre sa nepočítajú, mesačný rozpočet z cien za token agenta nezastaví.
- Skutočný zostatok kreditu OpenAI projektový kľúč prečítať nevie (403, chýba `api.usage.read`; zostatok vracia len prehliadač). Je aj spoločný s inými projektmi.
- História rozhovoru sa drží len v otvorenej stránke a zmaže sa pri jej opustení. Posiela sa posledných 10 výmen. Podvrhnutá história nič nezapíše, návrh aj tak prejde kontrolou v Pythone.
- Balík `openai` pribudne do `requirements.txt` s pevnou verziou.

## Chyby

Každá chyba končí anglickou hláškou z `iot_core/setup/agent.py` v karte a žiadnym zápisom.

| Situácia | Hláška |
|----------|--------|
| chýba `openai.api_key` | The agent is not configured. The key is missing. |
| bez internetu, timeout | The agent is unavailable. Try later. |
| 401 | The OpenAI key is not valid. |
| 429, `credit_balance_exhausted` / quota | The OpenAI credit is used up. |
| denný limit | Today's request limit is used up. |
| neplatný JSON od modelu | The agent replied unclearly. Try another sentence. |
| kľúč mimo zoznamu | ten kľúč z návrhu vypadne a karta to povie |

Karta bez agenta ostáva použiteľná: zoznam zmien a Revert fungujú aj offline.

## Bezpečnosť

- Kľúč OpenAI sa číta len v backende a nikdy nejde do prehliadača ani do logu.
- Do modelu idú `pravidla.md`, hodnoty povolených kľúčov, stav meniča, úryvky manuálov, kapitoly z LaTeX-u, správa z `program.py`, história rozhovoru a text zákazníka (krok 2). Pri otázke o správaní aj výrez kódu z kroku 3, už bez adries registrov a bez hesiel. Žiadne heslá, `secrets.yaml`, databáza ani registre.
- Minimum a maximum nameranej teploty, aj test pripojenia k archívu, spočíta Python pred modelom. Do modelu sa riadky ani prihlasovacie údaje nedostanú.
- Model nevolí súbor. Cesta sa berie len zo zoznamu kľúčov.
- Veta zákazníka má najviac 1000 znakov.
- Odpoveď modelu sa v prehliadači vkladá ako text, nie HTML.

## Súbory na implementáciu

| Súbor | Čo |
|-------|-----|
| `iot_core/setup/keys.py` | zoznam kľúčov, rozsahy, väzby, výpočet hrán |
| `iot_core/setup/yaml_edit.py` | textová úprava hodnoty, overenie, atomický zápis, záloha |
| `iot_core/setup/agent.py` | zloženie správ, volanie OpenAI, slučka čítania kódu, kontrola schémy |
| `iot_core/setup/code_lookup.py` | `search_code` a `read_file`, povolené cesty, vymazanie adries a hesiel |
| `tests/test_code_lookup.py` | testy čítania bez siete |
| `app.py` | `/setup`, `/api/setup/status` (aj história zmien), `/api/setup/chat`, `/api/setup/apply`, `/api/setup/revert`, `/api/setup/restart` |
| `templates/setup.html`, `static/js/setup.js` | karta s dialógom a kartičkami návrhov |
| `templates/header.html` | odkaz Setup-Agent |
| `config/common.yaml` | blok `setup_agent` |
| `update.sh` | zastaví sa pred `git pull`, keď sú v `config/` lokálne zmeny |
| `git_commit.sh`, `git_update.sh` | pred `git add` rovnaká ochrana `config/` |
| `tests/test_setup_*.py` | testy bez siete, OpenAI sa mockuje |

Po implementácii sa v `pravidla.md` zmaže veta „Kým ten krok v karte nie je…“ a README dostane sekciu Setup-Agent.

## Akceptačné scenáre

1. „Štart generátora od 85 °C“ dostane otázku, či stred alebo hranu. Žiadny návrh.
2. „Hysteréza generátora 2 stupne“ dá návrh so stredom, hysterézou a oboma hranami: štart `ready_min + ready_hyst`, stop `ready_min - ready_hyst`.
3. „Spomaľ PID“ odmietne s vysvetlením, že PID beží v meniči.
4. „Zavri ventil“ odmietne, je to povel obsluhy, nie kritérium.
5. `hold_s` 900 s ukáže návrh s červeným druhým potvrdením.
6. `stop_hold_s` väčší ako `hold_s` Python zamietne aj keby ho model navrhol.
7. Ručná úprava súboru medzi návrhom a Accept zruší zápis.
8. Po zápise ostanú v súbore všetky komentáre a `git diff` ukáže jeden zmenený riadok.
9. Bez internetu karta povie „The agent is unavailable. Try later.“ a zoznam zmien funguje.
10. Revert obnoví pôvodnú hodnotu a zapíše záznam.

## Rozhodnuté

1. **Reštart.** Tlačidlo **Restart** v karte. Je povolené len keď menič stojí podľa čerstvej vzorky. Pri behu alebo bez vzorky je sivé s vysvetlením.
2. **Záznam zmien.** Súbor `var/setup-changes.jsonl` na SD, jeden riadok JSON na zmenu. Funguje aj bez databázy.
3. **Git.** Zmeny z karty sa necommitujú. `update.sh` pred `git pull` skontroluje `git status config/`, zmenené súbory vypíše a skončí bez pullu. `git_commit.sh` a `git_update.sh` urobia tú istú kontrolu pred `git add`. Obsluha zmeny prenesie do repozitára alebo ich odloží.
4. **Model.** `gpt-4.1-mini`.
5. **Písanie.** Karta sa používa na kiosku s externou klávesnicou aj z počítača v sieti. Na telefóne odkaz nie je a stránka aj API vráti obsluhu preč. Klávesnica na obrazovke netreba. Enter odošle vetu, Shift+Enter nový riadok. Po načítaní karty a po odpovedi agenta je kurzor v poli na písanie.
