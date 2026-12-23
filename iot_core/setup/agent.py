import json
import re
import time
from pathlib import Path

import yaml

from iot_core.core.config import load_openai_secrets
from iot_core.setup import actions, code_lookup
from iot_core.setup.keys import CHANNEL_LABELS, CK, CK7082, EM2RS, GD20, KEYS, ROOT, check, edges, history_warnings
from iot_core.setup.manuals import excerpts as manual_excerpts, wiring_section
from iot_core.setup.manual_pdf import excerpts as pdf_excerpts
from iot_core.setup.program import program_sheet
from iot_core.setup.system_doc import excerpts as system_excerpts

MANUAL_PATH = ROOT / "docs/agent/pravidla.md"
MAX_TEXT = 1000
MAX_HISTORY = 20

DEFAULTS = {
    "enabled": True,
    "model": "gpt-4.1-mini",
    "timeout_s": 30,
    "max_output_tokens": 800,
    "daily_limit": 100,
    "code_lookup": True,
    "code_lookup_steps": 3,
}

LOOKUP_NOTE = """
## Čítanie kódu

Máš nástroje search_code a read_file. Opis systému môže byť stará snímka. Keď sa zákazník pýta, ako sa program zachová, alebo čo znamená položka na karte, prvé kolo musí byť search_code alebo read_file a až ďalšia správa je odpoveď. Pri položke hľadaj jej nápis v static/js a templates a prečítaj riadok, ktorý ju skladá. Názov karty nestačí. Jednotka v úvodzovkách pri riadku je jednotka veličiny: V je volt, nie palec. Pri holom návrhu zmeny kľúča nástroje netreba, keď stačia aktuálne hodnoty. Veta s premenuj, oprav … na … alebo skry je návrh zobrazovaného názvu. Nový text v kóde nehľadaj. Keď tam nie je, nie je to dôvod odmietnuť. Kľúč je channels a label, name sa nemení. Čítanie nič nezmení a nič nezapíše. Do reply nepíš adresu registra, slave ID, baud, heslo ani obsah secrets.yaml. Keď súbor nie je povolený, nástroj to povie. Nevymýšľaj namiesto toho. Vysvetlenie z kódu nie je návrh: changes nechaj prázdne, pokiaľ zákazník výslovne nežiadal zmenu kľúča. Posun ventilu z karty ventilu v STOP master označí ako videný a po RUN ho sám nespustí. Pre tento povel nepíš, že počká alebo že sa neuskutoční okamžite. Pump test ventilu polohu nezadá. Valve test na karte Test-Plans pohne ventilom hneď, aj v STOP. Prepnutie plánu túto polohu ani frekvenciu neprepíše. Odchod z karty vráti stav spred prvého Confirm. Manual v static/js/test_plans.js je frekvencia meniča.
"""

FORMAT = """
## Formát odpovede

Odpovedáš len JSON objektom podľa schémy:

- `reply`: text pre zákazníka po slovensky.
- `understood`: veta zákazníka vlastnými slovami, alebo prázdny reťazec pri otázke a odmietnutí.
- `question`: true, keď sa pýtaš a nič nenavrhuješ.
- `changes`: zoznam zmien. `key` je identifikátor zo zoznamu aktuálnych hodnôt, `new` nová hodnota ako text.
  Pri `recipients` je `new` celý nový zoznam adries oddelený čiarkou. Pri `closed_stop_percent` môže byť `na`.

Starú hodnotu, hrany ani potrebu reštartu do `changes` nepíš. Karta ich vypočíta a ukáže sama.
Keď nič nemeníš, `changes` je prázdny zoznam. Pri odmietnutí je `changes` prázdne.
Súčasná hodnota je len riadok v správe Aktuálne hodnoty. Číslo v tabuľke snímky ani v manuáli zariadenia ňou nie je.
Nenavrhuj kľúč, ktorého nová hodnota sa rovná tejto súčasnej hodnote.
Keď zákazník žiada iné číslo, `changes` musí obsahovať ten kľúč a novú hodnotu. Veta „navrhujem“ v `reply` s prázdnym `changes` je chyba.
V `reply` nikdy netvrď, že je zmena urobená. Zapíše ju až zákazník tlačidlom Accept.
"""


class AgentError(Exception):
    pass


def settings(cfg):

    out = dict(DEFAULTS)
    out.update((cfg or {}).get("setup_agent") or {})
    return out


def _schema():

    return {
        "type": "json_schema",
        "json_schema": {
            "name": "setup_proposal",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "required": ["reply", "understood", "question", "changes"],
                "properties": {
                    "reply": {"type": "string"},
                    "understood": {"type": "string"},
                    "question": {"type": "boolean"},
                    "changes": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["key", "new"],
                            "properties": {
                                "key": {"type": "string", "enum": sorted(KEYS)},
                                "new": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
    }


def _state_message(values, drive):

    lines = ["Aktuálne hodnoty povolených kľúčov, čítané práve teraz zo súborov:"]

    for key, item in KEYS.items():
        span = ""
        if item.soft:
            span += f"; mäkký rozsah {item.soft[0]} až {item.soft[1]}"
        if item.hard:
            span += f"; tvrdý rozsah {item.hard[0]} až {item.hard[1]}"
        lines.append(
            f"- {key} = {json.dumps(values[key], ensure_ascii=False)} ({item.label}; {item.file}{span})"
        )

    lines.append("")
    lines.append({True: "Menič práve beží.", False: "Menič práve stojí."}.get(drive, "Stav meniča nie je známy."))
    return "\n".join(lines)


def build_messages(text, history, values, drive):

    messages = [
        {"role": "system", "content": MANUAL_PATH.read_text(encoding="utf-8") + FORMAT},
        {"role": "system", "content": _state_message(values, drive)},
    ]
    manuals = manual_excerpts(text)

    if manuals:
        messages.append({"role": "system", "content": manuals})

    pdf = pdf_excerpts(text)

    if pdf:
        messages.append({"role": "system", "content": pdf})

    system = system_excerpts(text)

    if system:
        messages.append({"role": "system", "content": system})

    messages.append({"role": "system", "content": program_sheet()})

    for entry in (history or [])[-MAX_HISTORY:]:
        role = entry.get("role")
        content = entry.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            messages.append({"role": role, "content": content[:4000]})

    messages.append({"role": "user", "content": text})
    return messages


def _new_value(key, raw):

    if KEYS[key].type == "emails" and isinstance(raw, str):
        return [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]

    return raw


def proposal(changes, values):

    """Overený návrh pre kartu. Hodnoty od modelu prejdú cez check()."""

    accepted, errors, confirm = check(
        [{"key": c.get("key"), "new": _new_value(c["key"], c.get("new", "")) if c.get("key") in KEYS else c.get("new")}
         for c in changes],
        values,
    )
    merged = {**values, **accepted}

    return {
        "changes": [
            {"key": k, "label": KEYS[k].label, "old": values[k], "new": v, "confirm": k in confirm}
            for k, v in accepted.items()
        ],
        "errors": errors,
        "edges": edges(merged, accepted),
        "warnings": history_warnings(accepted),
        "actions": [],
        "restart": any(KEYS[k].restart for k in accepted),
    }


def _read_run_seconds(cfg):

    device = int(((cfg or {}).get("invt_gd20") or {}).get("slave_id", 100))
    conn = _connect("database")

    try:
        return actions.read_seconds(conn, device)
    finally:
        conn.close()


def run_hours_answer(text, drive, cfg, read=None):

    """Vynulovanie RUN HOURS. Povel dá návrh akcie, otázka len postup. None, keď veta nie je o tom."""

    kind = actions.intent(text)

    if kind is None:
        return None

    if kind == "how":
        return {
            "reply": actions.how_answer(text),
            "understood": "",
            "question": True,
            "proposal": None,
        }

    if kind == "set":
        return {
            "reply": actions.SET_ANSWER,
            "understood": "",
            "question": True,
            "proposal": None,
        }

    if drive is not False:
        state = "beží" if drive is True else "má neznámy stav"
        return {
            "reply": f"Menič {state}. RUN HOURS sa dajú vynulovať len pri stojacom meniči. Zastavte ho a skúste to znova.",
            "understood": "vynulovať RUN HOURS",
            "question": False,
            "proposal": None,
        }

    try:
        seconds = (read or _read_run_seconds)(cfg)
    except Exception as error:
        print("setup run hours read:", error)
        seconds = None

    if seconds is None:
        return {
            "reply": "Aktuálnu hodnotu RUN HOURS sa nepodarilo prečítať z databázy, preto nič nenavrhujem.",
            "understood": "vynulovať RUN HOURS",
            "question": False,
            "proposal": None,
        }

    if int(seconds) <= 0:
        return {
            "reply": "RUN HOURS sú už 0 h, takže nie je čo vynulovať.",
            "understood": "vynulovať RUN HOURS",
            "question": False,
            "proposal": None,
        }

    return {
        "reply": (
            f"Navrhujem vynulovať RUN HOURS z {_number_sk(actions.hours(seconds))} h na 0 h. "
            "Počítadlo behu meniča sa začne od nuly, napríklad po výmene čerpadla. "
            "Zápis treba potvrdiť dvakrát tlačidlom Accept. Reštart netreba."
        ),
        "understood": "vynulovať RUN HOURS",
        "question": False,
        "proposal": actions.reset_proposal(seconds),
    }


def _usage_path(var_dir):

    return Path(var_dir or ROOT / "var") / "setup-usage.json"


def _load_usage(var_dir):

    try:
        usage = json.loads(_usage_path(var_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        usage = {}

    today = time.strftime("%Y-%m-%d")
    count = usage.get("count", 0) if usage.get("date") == today else 0

    if isinstance(count, bool) or not isinstance(count, int):
        count = 0

    return {"date": today, "count": count}


def _save_usage(var_dir, usage):

    path = _usage_path(var_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(usage), encoding="utf-8")


def _reserve(var_dir, opts):

    usage = _load_usage(var_dir)

    if usage["count"] >= int(opts["daily_limit"]):
        raise AgentError("Today's request limit is used up.")

    usage["count"] += 1
    _save_usage(var_dir, usage)


def usage_summary(cfg, var_dir=None):

    opts = settings(cfg)
    usage = _load_usage(var_dir)

    return {
        "questions_today": usage["count"],
        "daily_limit": int(opts["daily_limit"]),
    }


def _client(api_key, timeout):

    from openai import OpenAI

    return OpenAI(api_key=api_key, timeout=timeout, max_retries=1)


def _lookup_steps(opts):

    if not opts.get("code_lookup"):
        return 0

    try:
        steps = int(opts.get("code_lookup_steps", 3))
    except (TypeError, ValueError):
        return 3

    if steps < 0:
        return 0

    return min(steps, 5)


def _with_lookup_note(messages):

    messages = list(messages)
    note = {"role": "system", "content": LOOKUP_NOTE.strip()}

    if messages and messages[-1].get("role") == "user":
        messages.insert(-1, note)
    else:
        messages.append(note)

    return messages


def _needs_code(messages):

    from iot_core.setup.manuals import fold

    text = ""

    for item in messages:
        if item.get("role") == "user":
            text = item.get("content") or ""

    folded = fold(text)

    if _LABEL_VERB.search(folded) and (
        re.search(r"(?<![a-z0-9])na(?![a-z0-9])", folded) or re.search(r"(?<![a-z0-9])skry", folded)
    ):
        return False

    return any(word in folded for word in (
        "zachov", "sprav", "teplot", "t_cond", "t_gen", "t_evap",
        "kavit", "alarm", "menic", "ventil", "bezi", "stoji",
        "znamena", "polozka", "invt", "step-driver", "em2rs",
    ))


def _create(client, opts, messages, tools, tool_choice=None):

    import openai

    kwargs = {
        "model": opts["model"],
        "messages": messages,
        "max_completion_tokens": int(opts["max_output_tokens"]),
        "temperature": 0.2,
    }

    if tools:
        kwargs["tools"] = tools
        if tool_choice:
            kwargs["tool_choice"] = tool_choice
    else:
        kwargs["response_format"] = _schema()

    try:
        return client.chat.completions.create(**kwargs)
    except openai.AuthenticationError:
        raise AgentError("The OpenAI key is not valid.") from None
    except openai.RateLimitError as e:
        if "quota" in str(e) or "credit" in str(e):
            raise AgentError("The OpenAI credit is used up.") from None
        raise AgentError("OpenAI is busy. Try again in a moment.") from None
    except (openai.APITimeoutError, openai.APIConnectionError):
        raise AgentError("The agent is unavailable. Try later.") from None
    except openai.APIError as e:
        print("setup agent:", type(e).__name__, getattr(e, "status_code", ""))
        raise AgentError("The agent is unavailable. Try later.") from None


def _tool_calls(message):

    calls = []

    for call in getattr(message, "tool_calls", None) or []:
        if isinstance(call, dict):
            function = call.get("function") or {}
            calls.append((call.get("id") or "", function.get("name") or "", function.get("arguments") or ""))
        else:
            function = getattr(call, "function", None)
            calls.append((
                getattr(call, "id", "") or "",
                getattr(function, "name", "") or "",
                getattr(function, "arguments", "") or "",
            ))

    return calls


def _assistant_message(message, calls):

    data = {"role": "assistant", "content": getattr(message, "content", None) or ""}

    if calls:
        data["tool_calls"] = [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments if isinstance(arguments, str) else json.dumps(arguments)},
            }
            for call_id, name, arguments in calls
        ]

    return data


def _parse_answer(content):

    if not isinstance(content, str) or not content.strip():
        return None

    try:
        data = json.loads(content)
    except ValueError:
        start = content.find("{")
        end = content.rfind("}")

        if start < 0 or end <= start:
            return None

        try:
            data = json.loads(content[start:end + 1])
        except ValueError:
            return None

    if isinstance(data, dict) and isinstance(data.get("reply"), str):
        return data

    return None


def _call(messages, opts, client_factory):

    api_key = load_openai_secrets().get("api_key")

    if not api_key:
        raise AgentError("The agent is not configured. The key is missing.")

    client = client_factory(api_key, float(opts["timeout_s"]))
    steps = _lookup_steps(opts)
    pending = _with_lookup_note(messages) if steps else list(messages)

    for step in range(steps + 1):
        tools = code_lookup.TOOLS if step < steps else None
        choice = "required" if tools and step == 0 and _needs_code(pending) else None
        response = _create(client, opts, pending, tools, choice)
        message = response.choices[0].message
        calls = _tool_calls(message)

        if calls and tools:
            pending.append(_assistant_message(message, calls))

            for call_id, name, arguments in calls:
                print(f"setup agent lookup {name} {str(arguments)[:80]}")
                pending.append({
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": code_lookup.run(name, arguments),
                })

            continue

        answer = _parse_answer(getattr(message, "content", None))

        if answer is not None:
            return answer

        if tools:
            pending.append(_assistant_message(message, []))
            pending.append({
                "role": "user",
                "content": "Odpovedaj teraz JSON objektom reply, understood, question a changes.",
            })

    raise AgentError("The agent replied unclearly. Try another sentence.")


_CHANGE = re.compile(r"(?<![a-z0-9])(premenuj|zmen|nastav|pridaj|zmaz|zapis)(?![a-z0-9])")
_LABEL_VERB = re.compile(r"(?<![a-z0-9])(?:premenuj\w*|premenov\w*|oprav\w*|skry\w*)(?![a-z0-9])")
_WORD_NA = re.compile(r"(?<![a-z0-9])na(?![a-z0-9])", re.I)
_HOST_WORD = re.compile(r"(?<![a-z0-9])(?:raspberry|raspbery|rasberry|raspi|rpi|pi)(?![a-z0-9])")
_CARD_WORD = re.compile(r"(?<![a-z0-9])(?:kart\w*|alias\w*)(?![a-z0-9])")
_CARD_IDENTITY = (
    ("card.ck_3083es_8ch", "CK-3083ES", ("ck-3083es", "ck3083es", "3083es")),
    ("card.ck_7082e_8ch", "CK-7082E", ("ck-7082e", "ck7082e", "7082e")),
    ("card.invt_gd20", "INVT GD20", ("invt gd20", "invt", "gd20")),
    ("card.em2rs_556", "EM2RS-556", ("em2rs-556", "em2rs 556", "em2rs", "step-driver", "step driver")),
)
_FIXED_CARDS = (
    ("Main", r"(?<![a-z0-9])main(?![a-z0-9])"),
    ("Graph", r"(?<![a-z0-9])graph(?![a-z0-9])"),
    ("Assistant", r"(?<![a-z0-9])assistant(?![a-z0-9])"),
    ("Setup-Agent", r"(?<![a-z0-9])setup(?:\s*|-)agent(?![a-z0-9])"),
)
_ONE_CHANNEL = re.compile(r"(?<![a-z0-9])([tip][1-8]|t_evap_in|t_gen_out|t_gen_in|t_control|t_cond_out|t_cond_in|t_evap_out|condenser_flow|evaporator_flow|p_gen_prim|p_evap_prim|p_cond_prim)(?![a-z0-9])")


def is_channel_catalog(text):

    """Zoznam číslo kanála, zariadenie, alias karty. Nie návrh a nie jedna svorka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _ONE_CHANNEL.search(folded):
        return False

    listed = any(word in folded for word in ("odraz", "vypis", "napis", "zoznam", "vymenuj"))
    return listed and "kanal" in folded and ("alias" in folded or "device" in folded or "zariaden" in folded)


def channel_catalog(root=ROOT):

    """Zariadenie a alias karty, pod tým kanál a jeho interné meno."""

    files = {}

    def tree(path):

        if path not in files:
            files[path] = yaml.safe_load((Path(root) / path).read_text(encoding="utf-8")) or {}

        return files[path]

    lines = []
    groups = (
        ("CK-3083ES", CK, "ck_3083es_8ch", [f"t{number}" for number in range(1, 9)]),
        ("CK-7082E", CK7082, "ck_7082e_8ch",
         [f"i{number}" for number in range(1, 9)] + [f"p{number}" for number in range(1, 9)]),
    )

    for device, path, key, channels in groups:
        body = tree(path)
        names = body.get("channels") or {}
        lines.append(f"{device}, alias {body[key]['alias']}")
        lines.append("")

        for channel in channels:
            item = names.get(channel) or {}
            lines.append(f"{channel} — {item.get('name') or item.get('label') or 'NA'}")

        lines.append("")

    for device, path, key in (("INVT GD20", GD20, "invt_gd20"), ("EM2RS-556", EM2RS, "em2rs_556")):
        lines.append(f"{device}, alias {tree(path)[key]['alias']}")
        lines.append("")

    return "\n".join(lines).rstrip()


def _wiring_rows():

    """Riadky tabuliek zo sekcie Zapojenie. Čísla svoriek sa neprepočítavajú."""

    rows = []
    kind = None

    for line in wiring_section().splitlines():
        if not line.startswith("|"):
            kind = None
            continue

        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]

        if not cells or cells[0].startswith("-"):
            continue

        if cells[0] == "Kanál":
            kind = "temp" if len(cells) > 2 and cells[2] == "S" else "loop"
            continue

        if kind == "temp" and len(cells) >= 5:
            rows.append({
                "kind": "temp",
                "channels": [part.strip() for part in cells[0].split(",") if part.strip()],
                "name": cells[1],
                "terminals": cells[2:5],
            })
        elif kind == "loop" and len(cells) >= 4:
            rows.append({
                "kind": "loop",
                "channels": [part.strip() for part in cells[0].split(",") if part.strip()],
                "name": cells[1],
                "terminals": cells[2:4],
            })

    return rows


def _wiring_index(values):

    from iot_core.setup.manuals import fold

    index = {}

    def add(label, row):

        key = fold(str(label or "")).strip()

        if not key or key == "na" or key.isdigit():
            return

        item = index.setdefault(key, {"label": str(label), "rows": []})

        if row not in item["rows"]:
            item["rows"].append(row)

    for row in _wiring_rows():
        for channel in row["channels"]:
            add(channel, row)
            add((values or {}).get(f"channels.{channel}.label"), row)

        add(row["name"], row)

    add("p_gen_prim_from_frq", {"kind": "ai2"})
    return index


def _wiring_text(row, token):

    if row["kind"] == "temp":
        channel = row["channels"][0]
        name = row["name"]
        single, pair_a, pair_b = row["terminals"]

        if name != "NA" and token == name:
            subject = f"{name} (kanál {channel})"
        elif name != "NA":
            subject = f"{channel} ({name})"
        else:
            subject = channel

        return (
            f"{subject} je trojvodičové PT100 na CK-3083ES. "
            f"Samostatný vodič je svorka {single}, "
            f"dvojica rovnakých vodičov sú svorky {pair_a} a {pair_b}."
        )

    minus, plus = row["terminals"]
    channels = " a ".join(row["channels"])

    if token in row["channels"] and len(row["channels"]) > 1:
        other = " a ".join(channel for channel in row["channels"] if channel != token)
        subject = f"{token} je prúdová slučka 4–20 mA na CK-7082E, tá istá slučka ako {other}."
    else:
        subject = f"{token} je prúdová slučka 4–20 mA na CK-7082E, kanály {channels}."

    return f"{subject} Mínus je svorka {minus}, plus je svorka {plus}."


# Podstatné meno „pripojenie“ samo nestačí: „test pripojenia k db“ nie je otázka na svorku.
# Zapojenie je pin, svorka, zapojenie, prídavné meno pripojený alebo „kde … pripojený“.
_WIRING_WORD = re.compile(
    r"(?<![a-z0-9])(?:"
    r"pin|svork\w*|zapojen\w*|"
    r"pripojen(?:y|a|e|i)|"
    r"kde\b.{0,30}?\bpripojen\w*"
    r")(?![a-z0-9])"
)


def wiring_answer(text, values):

    """Svorky z tabuľky Zapojenie. None, keď veta nie je táto otázka alebo kanál v nej nie je."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if not _WIRING_WORD.search(folded) or _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    found = []

    for key, item in sorted(_wiring_index(values).items(), key=lambda pair: -len(pair[0])):
        pattern = rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9_])"

        if not re.search(pattern, folded):
            continue

        folded = re.sub(pattern, " ", folded, count=1)
        found.append(item)

    if not found:
        return None

    for item in found:
        if len(item["rows"]) > 1:
            channels = []

            for row in item["rows"]:
                channels.extend(row.get("channels") or [])

            listed = ", ".join(channels)
            return {
                "reply": f"Tento názov majú kanály {listed}. Napíš číslo kanála.",
                "understood": "zapojenie, názov majú dva kanály",
                "question": True,
                "proposal": None,
            }

    seen = []
    parts = []

    for item in found:
        row = item["rows"][0]

        if row in seen:
            continue

        seen.append(row)

        if row.get("kind") == "ai2":
            parts.append(
                "p_gen_prim_from_frq nie je slučka i6. "
                "Je to analógový vstup AI2 meniča a svorku v tabuľke zapojenia nemá."
            )
        else:
            parts.append(_wiring_text(row, item["label"]))

    return {
        "reply": " ".join(parts),
        "understood": "zapojenie kanála",
        "question": False,
        "proposal": None,
    }


_EXTREME_MIN = re.compile(r"(?<![a-z0-9])(?:minimaln\w*|minimum|minima|min)(?![a-z0-9])")
_EXTREME_MAX = re.compile(r"(?<![a-z0-9])(?:maximaln\w*|maximum|maxima|max)(?![a-z0-9])")
_DB_WORD = re.compile(r"(?<![a-z0-9])(?:databaz\w*|db)(?![a-z0-9])")
_PING_WORD = re.compile(r"(?<![a-z0-9])(?:test\w*|pripojen\w*)(?![a-z0-9])")
_HISTORY_UNIT = (
    ("hodin", 1),
    ("tyzd", 24 * 7),
    ("mesiac", 24 * 30),
    ("den", 24),
    ("dna", 24),
    ("dni", 24),
)


def _history_hours(folded):

    best = None

    for stem, unit in _HISTORY_UNIT:
        pattern = rf"(?:(\d+)\s*)?(?<![a-z0-9]){stem}\w*(?![a-z0-9])"

        for match in re.finditer(pattern, folded):
            count = int(match.group(1) or 1)
            hours = 24 * 7 if stem == "dni" and match.group(1) is None else count * unit
            if best is None or hours > best:
                best = hours

    return best


def _window_phrase(hours):

    if hours == 1:
        return "za poslednú hodinu"

    if hours == 24:
        return "za posledný deň"

    if hours % 24 == 0:
        return f"za posledných {hours // 24} dní"

    return f"za posledných {hours} hodín"


def _temp_rows(text, values):

    from iot_core.setup.manuals import fold

    folded = fold(text or "")
    found = []

    for key, item in sorted(_wiring_index(values).items(), key=lambda pair: -len(pair[0])):
        rows = [row for row in item["rows"] if row.get("kind") == "temp"]
        pattern = rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9_])"

        if not rows or not re.search(pattern, folded):
            continue

        folded = re.sub(pattern, " ", folded, count=1)
        found.append(rows)

    return found


def _history_spec(text, values):

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    want_min = bool(_EXTREME_MIN.search(folded))
    want_max = bool(_EXTREME_MAX.search(folded))
    hours = _history_hours(folded)

    if not (want_min or want_max) or hours is None:
        return None

    if "teplot" not in folded and not _temp_rows(text, values):
        return None

    rows = _temp_rows(text, values)

    for group in rows:
        if len(group) != 1:
            listed = []

            for row in group:
                listed.extend(row.get("channels") or [])

            return {
                "ask": f"Tento názov majú kanály {', '.join(listed)}. Napíš číslo kanála.",
                "understood": "minimum a maximum teploty, názov majú dva kanály",
            }

    if not rows:
        return {
            "ask": "Napíš teplotný kanál, napríklad t_evap_in.",
            "understood": "minimum a maximum teploty bez kanála",
        }

    seen = []

    for group in rows:
        row = group[0]

        if row not in seen:
            seen.append(row)

    return {
        "kind": "extremes",
        "rows": seen,
        "hours": hours,
        "want_min": want_min,
        "want_max": want_max,
        "connection": bool(_DB_WORD.search(folded) and _PING_WORD.search(folded)),
    }


def _ping_spec(text):

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    if not (_DB_WORD.search(folded) and _PING_WORD.search(folded)):
        return None

    return {"kind": "ping"}


def _archive_connect():

    import pymysql
    from pymysql.cursors import DictCursor

    from iot_core.core.config import load_config

    cfg = load_config()["database_archive"]

    return pymysql.connect(
        host=cfg["host"],
        port=int(cfg["port"]),
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["name"],
        autocommit=True,
        charset="utf8mb4",
        connect_timeout=5,
        read_timeout=60,
        cursorclass=DictCursor,
    )


def _archive_limit_hours():

    from iot_core.core.config import load_config

    try:
        days = int(load_config()["archive_sync"]["archive_retention_days"])
    except (TypeError, ValueError, KeyError):
        days = 90

    return max(1, days) * 24


def _read_measurement(spec):

    if spec["kind"] == "ping":
        conn = _archive_connect()

        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                cur.fetchone()
        finally:
            conn.close()

        return {"ok": True}

    if spec.get("kind") in ("average", "share"):
        hours = min(int(spec["hours"]), _archive_limit_hours())
        conn = _archive_connect()
        stats = {}

        try:
            with conn.cursor() as cur:
                for row in spec["rows"]:
                    column = row["channels"][0]

                    if not re.fullmatch(r"t[1-8]", column):
                        raise ValueError(f"teplotný stĺpec mimo t1 až t8: {column}")

                    if spec["kind"] == "average":
                        cur.execute(
                            f"""
                            SELECT AVG(`{column}`) AS av, COUNT(*) AS n
                            FROM temperature
                            WHERE ts >= NOW() - INTERVAL %s HOUR
                              AND `{column}` IS NOT NULL
                              AND ABS(`{column}` - (-999)) > 0.01
                            """,
                            (hours,),
                        )
                    else:
                        limit = float(spec["threshold"])
                        cur.execute(
                            f"""
                            SELECT COUNT(*) AS n,
                                   SUM(`{column}` < %s) AS below,
                                   SUM(`{column}` > %s) AS above
                            FROM temperature
                            WHERE ts >= NOW() - INTERVAL %s HOUR
                              AND `{column}` IS NOT NULL
                              AND ABS(`{column}` - (-999)) > 0.01
                            """,
                            (limit, limit, hours),
                        )
                    stats[column] = cur.fetchone()
        finally:
            conn.close()

        return {"hours": hours, "stats": stats}

    hours = min(int(spec["hours"]), _archive_limit_hours())
    conn = _archive_connect()
    edges = {}

    try:
        with conn.cursor() as cur:
            for row in spec["rows"]:
                column = row["channels"][0]

                if not re.fullmatch(r"t[1-8]", column):
                    raise ValueError(f"teplotný stĺpec mimo t1 až t8: {column}")

                edges[column] = {}

                for edge, order in (("min", "ASC"), ("max", "DESC")):
                    cur.execute(
                        f"""
                        SELECT `{column}` AS value, MIN(ts) AS ts
                        FROM temperature
                        WHERE ts >= NOW() - INTERVAL %s HOUR
                          AND `{column}` IS NOT NULL
                          AND ABS(`{column}` - (-999)) > 0.01
                        GROUP BY `{column}`
                        ORDER BY `{column}` {order}
                        LIMIT 1
                        """,
                        (hours,),
                    )
                    edges[column][edge] = cur.fetchone()
    finally:
        conn.close()

    return {"hours": hours, "edges": edges}


def _celsius(value):

    return f"{round(float(value), 1):.1f}".replace(".", ",") + " °C"


def _stamp(ts):

    return f"{ts.day}. {ts.month}. {ts.year} {ts.hour:02d}:{ts.minute:02d}"


def _extreme_sentence(name, phrase, want_min, want_max, edge):

    parts = []

    if want_min and edge.get("min") and edge["min"].get("value") is not None:
        parts.append(f"minimum {_celsius(edge['min']['value'])} ({_stamp(edge['min']['ts'])})")

    if want_max and edge.get("max") and edge["max"].get("value") is not None:
        parts.append(f"maximum {_celsius(edge['max']['value'])} ({_stamp(edge['max']['ts'])})")

    if not parts:
        return f"Za toto obdobie archív nemá platnú vzorku {name}."

    return f"{name} {phrase}: " + ", ".join(parts) + "."


def _number_sk(value):

    number = float(value)

    if number.is_integer():
        return str(int(number))

    return f"{number:.1f}".replace(".", ",")


def _stat_sentence(name, phrase, spec, stat):

    count = int((stat or {}).get("n") or 0)

    if count == 0 or (spec["kind"] == "average" and (stat or {}).get("av") is None):
        return f"Za toto obdobie archív nemá platnú vzorku {name}."

    if spec["kind"] == "average":
        return f"{name} {phrase}: priemer {_celsius(stat['av'])} z {count} platných vzoriek."

    hit = int(stat.get("below") or 0) if spec["direction"] == "below" else int(stat.get("above") or 0)
    shown = f"{100.0 * hit / count:.1f}".replace(".", ",")

    if shown.endswith(",0"):
        shown = shown[:-2]

    side = "pod" if spec["direction"] == "below" else "nad"
    return (
        f"{name} {phrase}: {side} {_number_sk(spec['threshold'])} °C je {shown} % "
        f"({hit} z {count} platných vzoriek)."
    )


def _stats_spec(text, values):

    """Priemer alebo podiel vzoriek. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    if _EXTREME_MIN.search(folded) or _EXTREME_MAX.search(folded):
        return None

    hours = _history_hours(folded)
    want_avg = "priemer" in folded
    want_share = "percent" in folded

    if hours is None or not (want_avg or want_share):
        return None

    rows = _temp_rows(text, values)

    for group in rows:
        if len(group) != 1:
            listed = []

            for row in group:
                listed.extend(row.get("channels") or [])

            return {
                "ask": f"Tento názov majú kanály {', '.join(listed)}. Napíš číslo kanála.",
                "understood": "štatistika teploty, názov majú dva kanály",
            }

    if not rows:
        return {
            "ask": "Napíš teplotný kanál, napríklad t_gen_in.",
            "understood": "štatistika teploty bez kanála",
        }

    seen = []

    for group in rows:
        row = group[0]

        if row not in seen:
            seen.append(row)

    spec = {
        "rows": seen,
        "hours": hours,
        "connection": bool(_DB_WORD.search(folded) and _PING_WORD.search(folded)),
    }

    if want_share:
        match = re.search(r"(?:pod|nad)\D{0,40}?(\d+(?:[.,]\d+)?)", folded)

        if not match:
            return None

        spec["kind"] = "share"
        spec["direction"] = "below" if "pod" in folded else "above"
        spec["threshold"] = float(match.group(1).replace(",", "."))
        return spec

    spec["kind"] = "average"
    return spec


def _alarm_spec(text):

    """Otvorené alarmy alebo počet udalostí. None, keď veta je o správaní alarmu."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "alarm" not in folded or _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    if (
        "test-plans" in folded
        or "test plans" in folded
        or "testovac" in folded
        or "pump test" in folded
        or "valve test" in folded
    ):
        return None

    if re.search(r"otvoren|na liste", folded):
        return {"kind": "open", "understood": "otvorené alarmy na lište"}

    if re.search(r"kolko|pocet|vznik", folded):
        hours = _history_hours(folded)

        if hours is None:
            return None

        return {"kind": "events", "hours": hours, "understood": "počet nových alarmov za obdobie"}

    return None


def _connect(section):

    import pymysql
    from pymysql.cursors import DictCursor

    from iot_core.core.config import load_config

    cfg = load_config()[section]

    return pymysql.connect(
        host=cfg["host"],
        port=int(cfg["port"]),
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["name"],
        autocommit=True,
        charset="utf8mb4",
        connect_timeout=5,
        read_timeout=60,
        cursorclass=DictCursor,
    )


def _read_alarms(spec):

    section = "database" if spec["kind"] == "open" else "database_archive"
    conn = _connect(section)

    try:
        with conn.cursor() as cur:
            if spec["kind"] == "open":
                cur.execute(
                    """
                    SELECT class, code, condition_on, ack_ts
                    FROM alarm_state
                    ORDER BY code
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT class, code, COUNT(*) AS n
                    FROM alarm_event
                    WHERE ts >= NOW() - INTERVAL %s HOUR
                    GROUP BY class, code
                    ORDER BY n DESC, code
                    """,
                    (int(spec["hours"]),),
                )
            rows = list(cur.fetchall())
    finally:
        conn.close()

    return {"kind": spec["kind"], "hours": spec.get("hours"), "rows": rows}


def _alarm_reply(data):

    if data["kind"] == "open":
        if not data["rows"]:
            return "Na lište teraz nie je žiadny alarm ani warning."

        parts = []

        for row in data["rows"]:
            kind = "alarm" if row.get("class") == "ALARM" else "warning"
            active = int(row.get("condition_on") or 0) == 1
            condition = "podmienka platí" if active else "podmienka už neplatí"

            if kind == "warning":
                ack = "Ack nemá"
            elif row.get("ack_ts") is None:
                ack = "čaká na Ack"
            else:
                ack = "Ack už je"

            parts.append(f"{row.get('code')} je {kind}, {condition}, {ack}")

        return "Na lište sú teraz: " + ". ".join(parts) + "."

    phrase = _window_phrase(int(data["hours"]))
    title = phrase[:1].upper() + phrase[1:]

    if not data["rows"]:
        return f"{title} nevznikla žiadna alarmová udalosť."

    total = sum(int(row.get("n") or 0) for row in data["rows"])
    bits = []

    for row in data["rows"]:
        kind = "alarm" if row.get("class") == "ALARM" else "warning"
        bits.append(f"{row.get('code')} {int(row.get('n') or 0)}× {kind}")

    return f"{title} vzniklo {total} alarmových udalostí: " + ", ".join(bits) + "."


def alarm_answer(text, read=None):

    """Alarmy z databázy. None, keď veta nie je počet ani otvorená lišta."""

    spec = _alarm_spec(text)

    if spec is None:
        return None

    try:
        data = (read or _read_alarms)(spec)
    except Exception as exc:
        print("setup agent alarms:", type(exc).__name__)
        return {
            "reply": "K záznamom alarmov sa nepripojím. Počet ani lištu teraz neviem.",
            "understood": spec["understood"],
            "question": False,
            "proposal": None,
        }

    return {
        "reply": _alarm_reply(data),
        "understood": spec["understood"],
        "question": False,
        "proposal": None,
    }


def measurement_answer(text, values, read=None):

    """Minimum a maximum teploty z archívu. None, keď veta nie je táto otázka."""

    spec = _history_spec(text, values)

    if spec is None:
        spec = _stats_spec(text, values)

    if spec is None:
        spec = _ping_spec(text)

    if spec is None:
        return None

    if spec.get("ask"):
        return {
            "reply": spec["ask"],
            "understood": spec["understood"],
            "question": True,
            "proposal": None,
        }

    try:
        data = (read or _read_measurement)(spec)
    except Exception as exc:
        print("setup agent archive:", type(exc).__name__)
        subject = {
            "extremes": "minimum a maximum teploty",
            "average": "priemer teploty",
            "share": "podiel vzoriek teploty",
        }.get(spec.get("kind"), "test pripojenia")
        return {
            "reply": "K archívu meraní sa nepripojím. Číslo teraz neviem.",
            "understood": subject,
            "question": False,
            "proposal": None,
        }

    if spec["kind"] == "ping":
        return {
            "reply": "Pripojenie k archívu meraní je v poriadku.",
            "understood": "test pripojenia k archívu meraní",
            "question": False,
            "proposal": None,
        }

    phrase = _window_phrase(data["hours"])
    sentences = []

    if spec["connection"]:
        sentences.append("Pripojenie k archívu meraní je v poriadku.")

    if data["hours"] < int(spec["hours"]):
        sentences.append(f"Archív drží {data['hours'] // 24} dní, staršie merania v ňom nie sú.")

    if spec["kind"] in ("average", "share"):
        for row in spec["rows"]:
            column = row["channels"][0]
            name = row["name"] if row.get("name") not in (None, "NA") else column
            sentences.append(_stat_sentence(name, phrase, spec, (data.get("stats") or {}).get(column)))

        word = "priemer" if spec["kind"] == "average" else "podiel"
        names = ", ".join(
            row["name"] if row.get("name") not in (None, "NA") else row["channels"][0]
            for row in spec["rows"]
        )
        return {
            "reply": " ".join(sentences),
            "understood": f"{word} {names} {phrase}",
            "question": False,
            "proposal": None,
        }

    for row in spec["rows"]:
        column = row["channels"][0]
        name = row["name"] if row.get("name") not in (None, "NA") else column
        sentences.append(_extreme_sentence(
            name, phrase, spec["want_min"], spec["want_max"], data["edges"].get(column) or {}
        ))

    names = ", ".join(
        row["name"] if row.get("name") not in (None, "NA") else row["channels"][0]
        for row in spec["rows"]
    )

    return {
        "reply": " ".join(sentences),
        "understood": f"minimum a maximum {names} {phrase}",
        "question": False,
        "proposal": None,
    }


def _label_tokens(values):

    from iot_core.setup.manuals import fold

    tokens = {}

    def add(token, key):

        token = fold(str(token or "")).strip()
        if not token or token == "na":
            return
        tokens.setdefault(token, set()).add(key)

    for channel, (_file, internal) in CHANNEL_LABELS.items():
        key = f"channels.{channel}.label"
        add(channel, key)
        add(internal, key)
        add(values.get(key), key)

    return tokens


def _keys_in(phrase, tokens):

    from iot_core.setup.manuals import fold

    folded = fold(phrase)
    found = set()
    shared = []

    for token, keys in sorted(tokens.items(), key=lambda item: -len(item[0])):
        pattern = rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9_])"
        if not re.search(pattern, folded):
            continue
        folded = re.sub(pattern, " ", folded, count=1)
        if len(keys) == 1:
            found.add(next(iter(keys)))
        else:
            shared.append(set(keys))

    if len(found) == 1:
        return next(iter(found))

    if not found and len(shared) == 1:
        return shared[0]

    return None


def _new_label(text):

    from iot_core.setup.manuals import fold

    text = " ".join(text.strip().strip("\"'“”„").rstrip(".!?,;").split())

    if not text:
        return ""

    folded = fold(text)

    if folded == "na":
        return "NA"

    if _WORD_NA.search(folded):
        return ""

    try:
        float(text.replace(",", "."))
    except ValueError:
        return text

    return ""


def label_change(text, values):

    """Jednoznačná zmena label. None, keď veta nie je premenovanie kanála."""

    from iot_core.setup.manuals import fold

    raw = (text or "").strip()
    folded = fold(raw)

    if not _LABEL_VERB.search(folded):
        return None

    hide = re.search(r"(?<![a-z0-9])skry\w*(?![a-z0-9])", folded) and not re.search(
        r"(?<![a-z0-9])(?:premenuj\w*|premenov\w*|oprav\w*)(?![a-z0-9])", folded
    )
    tokens = _label_tokens(values)

    if hide:
        found = _keys_in(raw, tokens)
        new = "NA"
    else:
        parts = _WORD_NA.split(raw, maxsplit=1)
        if len(parts) != 2:
            return None
        found = _keys_in(parts[0], tokens)
        new = _new_label(parts[1])
        if not new:
            return None

    if isinstance(found, set):
        channels = ", ".join(sorted(key.split(".")[1] for key in found))
        return {
            "reply": f"Tento názov majú kanály {channels}. Napíš číslo kanála, ktorý mám zmeniť.",
            "understood": "premenovanie názvu, ktorý majú dva kanály",
            "question": True,
            "proposal": None,
        }

    if not isinstance(found, str):
        return None

    built = proposal([{"key": found, "new": new}], values)
    channel = found.split(".")[1]
    internal = CHANNEL_LABELS[channel][1]
    old = values.get(found)

    if built["changes"]:
        if new == "NA":
            reply = (
                f"Navrhujem skryť kanál {channel}. Zobrazovaný názov z {old} na NA. "
                f"Interné meno {internal} ostáva."
            )
        else:
            reply = (
                f"Navrhujem zobrazovaný názov kanála {channel} zmeniť z {old} na {new}. "
                f"Interné meno {internal} ostáva."
            )
    else:
        reply = _label_error(built["errors"])

    return {
        "reply": reply,
        "understood": f"zobrazenie {channel} na {new}",
        "question": False,
        "proposal": built,
    }


def _label_error(errors):

    text = " ".join(errors)

    if "already" in text:
        return "Tento zobrazovaný názov už kanál má."

    if "same display name" in text:
        return "Dva kanály v tej istej tabuľke nesmú mať rovnaký názov. NA sa opakovať smie."

    if "at most" in text:
        return "Názov má najviac 24 znakov."

    if "control character" in text:
        return "Názov nesmie obsahovať #."

    return "Túto zmenu názvu navrhnúť nemôžem."


def _card_rename(folded):

    if _LABEL_VERB.search(folded):
        return True

    return bool(re.search(r"(?<![a-z0-9])zmen\w*(?![a-z0-9])", folded) and _CARD_WORD.search(folded))


def _card_device(key):

    for item_key, device, _words in _CARD_IDENTITY:
        if item_key == key:
            return device

    return key


def _card_roster(values):

    return ", ".join(
        f"{device} alias {values.get(key)}" for key, device, _words in _CARD_IDENTITY
    )


def _card_tokens(values):

    from iot_core.setup.manuals import fold

    tokens = {}

    def add(token, key):

        token = fold(str(token or "")).strip()
        if len(token) < 2 or token == "na":
            return
        tokens.setdefault(token, set()).add(key)

    for key, _device, words in _CARD_IDENTITY:
        for word in words:
            add(word, key)
        add(values.get(key), key)

    return tokens


def _cards_in(phrase, values):

    folded = phrase
    found = set()

    for token, keys in sorted(_card_tokens(values).items(), key=lambda item: -len(item[0])):
        pattern = rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])"
        if not re.search(pattern, folded):
            continue
        folded = re.sub(pattern, " ", folded, count=1)
        found |= keys

    if len(found) == 1:
        return next(iter(found))

    if found:
        return found

    return None


def _fixed_card(phrase):

    names = [name for name, pattern in _FIXED_CARDS if re.search(pattern, phrase)]

    if not names:
        return None

    return " a ".join(names)


def _card_reply(reply, understood, question=False):

    return {
        "reply": reply,
        "understood": understood,
        "question": question,
        "proposal": None,
    }


def _card_error(errors):

    text = " ".join(errors)

    if "same name" in text:
        return "Dve karty nesmú mať rovnaký názov."

    if "already" in text:
        return "Tento názov karta už má."

    if "empty or NA" in text:
        return "Názov karty nesmie byť prázdny ani NA."

    if "at most" in text:
        return "Názov má najviac 24 znakov."

    if "control character" in text:
        return "Názov nesmie obsahovať #."

    return "Túto zmenu názvu karty navrhnúť nemôžem."


def _rename_card(key, parts, values, propose):

    from iot_core.setup.manuals import fold

    device = _card_device(key)
    old = values.get(key)
    source = fold(parts[0])
    hide = re.search(r"(?<![a-z0-9])skry\w*(?![a-z0-9])", source) and not re.search(
        r"(?<![a-z0-9])(?:premenuj\w*|premenov\w*|oprav\w*|zmen\w*)(?![a-z0-9])", source
    )

    if hide:
        return _card_reply(
            f"Alias karty {old} sa neskryje. Dá sa premenovať na iný text.",
            f"alias {device} ostáva",
        )

    if len(parts) != 2:
        return _card_reply(
            f"Na aký názov mám kartu {old} premenovať?",
            f"alias {device}, chýba nový názov",
            question=True,
        )

    new = _new_label(parts[1])

    if not new:
        return _card_reply(
            "Názov karty je text s dĺžkou 1 až 24 znakov.",
            f"alias {device}, nový názov chýba",
            question=True,
        )

    if not propose:
        return _card_reply(
            f"Zmenu názvu karty z {old} na {new} robí karta Setup-Agent v servisnom režime. "
            f"Zariadenie ostáva {device}. Alias je len text v menu a ukáže sa po reštarte.",
            f"alias {device} na {new}",
        )

    built = proposal([{"key": key, "new": new}], values)

    if built["changes"]:
        reply = (
            f"Navrhujem premenovať kartu {old} na {new}. "
            f"Zariadenie ostáva {device}. Alias je len text v menu a ukáže sa po reštarte."
        )
    else:
        reply = _card_error(built["errors"])

    return {
        "reply": reply,
        "understood": f"alias {device} na {new}",
        "question": False,
        "proposal": built,
    }


def _host_alias_question(folded, values):

    if not _HOST_WORD.search(folded):
        return None

    if not re.search(
        r"(?<![a-z0-9])(?:alias\w*|skrat\w*|nazov|zariaden\w*|kart\w*|vol\w*)(?![a-z0-9])",
        folded,
    ):
        return None

    return _card_reply(
        "Raspberry Pi je riadiaci počítač tohto dashboardu. "
        "Skratky raspi, pi, rpi, raspberry a raspbery nie sú alias karty. "
        f"Alias majú štyri zariadenia na zbernici: {_card_roster(values)}.",
        "Raspberry Pi nie je zariadenie na zbernici",
    )


def card_alias_answer(text, values, propose=False):

    """Alias karty zariadenia. Skratka Pi kartu teplôt nepremenuje. None, keď veta nie je o karte."""

    from iot_core.setup.manuals import fold

    raw = (text or "").strip()
    folded = fold(raw)

    if not _card_rename(folded):
        return _host_alias_question(folded, values)

    parts = _WORD_NA.split(raw, maxsplit=1)
    source = fold(parts[0])
    found = _cards_in(source, values)
    fixed = _fixed_card(source)

    if isinstance(found, set):
        names = ", ".join(_card_device(key) for key in sorted(found))
        return _card_reply(
            f"Tento názov sedí na viac zariadení: {names}. Napíš jedno z nich.",
            "premenovanie aliasu, nejednoznačná karta",
            question=True,
        )

    if isinstance(found, str) and fixed:
        return _card_reply(
            f"Karta {fixed} sa nepremenúva. Napíš len zariadenie, ktorého alias sa má zmeniť.",
            "premenovanie aliasu, menu a zariadenie v jednej vete",
            question=True,
        )

    if isinstance(found, str):
        return _rename_card(found, parts, values, propose)

    if fixed:
        return _card_reply(
            f"Karta {fixed} sa nepremenúva. Alias sa dá zmeniť len štyrom zariadeniam na zbernici: {_card_roster(values)}.",
            f"karta {fixed} ostáva",
        )

    if _HOST_WORD.search(source):
        temp = values.get("card.ck_3083es_8ch")
        return _card_reply(
            "Pi, raspi, rpi, raspberry ani raspbery nie je karta zariadenia. "
            f"Alias sa touto vetou nemení. Modul teplôt ostáva {temp}. "
            f"Karty sú: {_card_roster(values)}.",
            "skratka Pi nie je alias karty",
        )

    return None


def _whole_number(value):

    number = float(value)
    return str(int(number)) if number.is_integer() else str(number).replace(".", ",")


def pi_temperature_answer(text):

    """Teplota dosky Raspberry Pi. None, keď veta nie je o nej."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or "teplot" not in folded:
        return None

    if not re.search(r"(?<![a-z0-9])(?:pi|raspberry)(?![a-z0-9])", folded):
        return None

    return {
        "reply": (
            "Nie. Teplota dosky Raspberry Pi sa nemeria a do archívu sa nezapisuje. "
            "Záznam o Pi má model, revíziu, systém, jadro a pamäť. "
            "Merané teploty sú len PT100 t1 až t8 na module CK-3083ES."
        ),
        "understood": "teplota dosky Raspberry Pi",
        "question": False,
        "proposal": None,
    }


def _read_pi_record():

    """Model, revízia, systém, jadro a pamäť z miestneho záznamu dosky."""

    from iot_core.hostinfo import INFO

    path = ROOT / INFO

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return None

    pi = data.get("pi") if isinstance(data, dict) else None
    return pi if isinstance(pi, dict) else None


def _pi_field(record, key):

    value = record.get(key)
    text = str(value).strip() if value is not None else ""
    return text or "nie je v zázname"


def pi_configuration_answer(text):

    """Konfigurácia dosky Raspberry Pi. None, keď veta nie je o nej."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded) or "konfigurac" not in folded:
        return None

    if not re.search(r"(?<![a-z0-9])(?:pi|raspberry)(?![a-z0-9])", folded):
        return None

    record = _read_pi_record()

    if not record:
        reply = (
            "Záznam o doske teraz nie je. "
            "Konfigurácia Raspberry Pi má model, revíziu, systém, jadro a pamäť. "
            "Teplota dosky sa nemeria."
        )
    else:
        mem = record.get("mem_mb")
        mem_text = (
            f"{int(mem)} MB"
            if isinstance(mem, (int, float)) and not isinstance(mem, bool)
            else "nie je v zázname"
        )
        reply = (
            f"Raspberry Pi: model {_pi_field(record, 'model')}, "
            f"revízia {_pi_field(record, 'revision')}. "
            f"Systém {_pi_field(record, 'os')}, "
            f"jadro {_pi_field(record, 'kernel')}, "
            f"pamäť {mem_text}. "
            "Teplota dosky sa nemeria. Záznam je stav dosky. "
            "Zariadenia na zbernici majú vlastné súbory."
        )

    return {
        "reply": reply,
        "understood": "konfigurácia Raspberry Pi",
        "question": False,
        "proposal": None,
    }


def loop_warning_answer(text):

    """Warning slučky po nábehu meniča ostane alarm. None, keď veta nie je o tom."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or "warning" not in folded or "sluc" not in folded:
        return None

    if not re.search(r"nabeh|medzitym", folded):
        return None

    return {
        "reply": (
            "Áno. Mimo pásma pri státí je žltý warning. "
            "Keď menič medzitým nabehne, tá istá slučka prejde na červený alarm, ostane latched a chce Ack. "
            "Keď je na lište už alarm a nová vzorka by bola len warning, trieda ostane ALARM, latch aj inhibit ostanú. "
            "Nový výpadok pri behu vznikne rovno ako alarm. Strážia sa i6, i7 a i8."
        ),
        "understood": "warning prúdovej slučky po nábehu meniča",
        "question": False,
        "proposal": None,
    }


def comm_loss_answer(text):

    """Výpadok komunikácie po zariadeniach. None, keď veta nie je o výpadku linky."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or "komunik" not in folded:
        return None

    if not re.search(r"vypad|strat", folded):
        return None

    return {
        "reply": (
            "Po 3 cykloch bez odpovede vznikne červený alarm COMM_LOSS. "
            "Jeden cyklus trvá 5 s, spolu 15 s. Alarm ostane, kým linka nenabehne a servis nedá Ack. "
            "Výpadok meniča blokuje nové RUN. Master mu STOP nepošle, lebo neodpovedá. "
            "Ventil po 15 s ide na park 50 %, aj keď čerpadlo ešte môže bežať. "
            "Karta meniča je OFFLINE a starý beh sa neponechá. "
            "Výpadok modulu prúdových slučiek blokuje RUN. "
            "Výpadok modulu teplôt RUN neblokuje, štart však nepustí, lebo vzorka teploty chýba. "
            "Výpadok ventilu RUN neblokuje a čerpadlo nezastaví. Teploty pritom ostávajú."
        ),
        "understood": "výpadok komunikácie so zariadením",
        "question": False,
        "proposal": None,
    }


def ambiguous_start_answer(text, values):

    """Štart od teploty je stred alebo hrana. Žiadny návrh, kým to veta nepovie."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if not re.search(r"start\w*.{0,40}\bod\s+\d+", folded):
        return None

    if re.search(r"(?<![a-z0-9])(?:stred|hyster)\w*(?![a-z0-9])", folded):
        return None

    center = float(values["channels.t3.ready_min"])
    hyst = float(values["channels.t3.ready_hyst"])
    parts = [
        "Štart od uvedenej teploty môže byť stred ready_min, alebo štartovacia hrana ready_min + ready_hyst. "
        "Ktorú z nich máte na mysli? "
        f"Pri dnešnom strede {_whole_number(center)} °C a hysterézii {_whole_number(hyst)} °C "
        f"je hrana štartu {_whole_number(center + hyst)} °C a hrana stopu {_whole_number(center - hyst)} °C."
    ]

    if "pid" in folded:
        parts.append(
            "Spomalenie PID táto karta nerobí. Parametre P09.04 až P09.06 master nezapisuje, beží hodnota uložená v meniči."
        )

    if "ventil" in folded and re.search(r"zavri|zatvor", folded):
        parts.append("Zavretie ventilu je povel na karte ventilu, nie zmena parkovacej polohy ani prahu stopu.")

    return {
        "reply": " ".join(parts),
        "understood": "nejednoznačný štart od teploty",
        "question": True,
        "proposal": None,
    }


def _named_channels(path):

    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    channels = data.get("channels") if isinstance(data, dict) else {}
    rows = []

    for key, item in (channels or {}).items():
        if not isinstance(item, dict) or not re.fullmatch(r"[tip][1-8]", str(key)):
            continue
        rows.append((str(key), str(item.get("name") or "").strip(), str(item.get("label") or "").strip(), str(item.get("unit") or "")))

    return sorted(rows, key=lambda row: (row[0][0], int(row[0][1:])))


def _loop_conversion(path):

    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    channels = ((data.get("conversion") or {}).get("channels") or {}) if isinstance(data, dict) else {}
    return channels if isinstance(channels, dict) else {}


def _unit_word(unit):

    text = str(unit or "")

    if "kpa" in text.lower():
        return "kPa"

    if "l/s" in text:
        return "l/s"

    return ""


def _sensor_label_reply():

    temps = _named_channels(ROOT / CK)
    loops = _named_channels(ROOT / CK7082)
    conversion = _loop_conversion(ROOT / CK7082)
    by_key = {row[0]: row for row in temps + loops}
    same = []
    hidden = []
    different = []

    for key, name, label, _unit in temps + loops:
        if label.lower() == "na":
            hidden.append(key)
        elif label == name:
            same.append(f"{key} {name}")
        else:
            different.append(f"{key} má meno {name} a label {label}")

    pairs = []

    for index in range(4, 9):
        current = by_key.get(f"i{index}")
        pressure = by_key.get(f"p{index}")
        spec = conversion.get(f"p{index}") or {}

        if not current or not pressure:
            continue

        source = str(spec.get("source") or "")

        if current[1] != pressure[1] or current[2] != pressure[2] or source != f"i{index}":
            different.append(
                f"i{index} a p{index} nesedia: mená {current[1]} a {pressure[1]}, zdroj {source or 'chýba'}"
            )
            continue

        if current[2].lower() == "na":
            continue

        unit = _unit_word(pressure[3])
        span = f", {_whole_number(spec['a'])} až {_whole_number(spec['b'])} {unit}".rstrip()
        pairs.append(f"i{index} a p{index} {current[1]}{span}")

    parts = [
        "Áno. Label je na tom istom kanáli ako interné meno a nameraná hodnota. "
        "Štart a alarmy hľadajú snímač podľa mena."
    ]

    if same:
        parts.append("Zhodné sú " + ", ".join(same) + ".")

    if pairs:
        parts.append("Jeden snímač majú " + ". ".join(pairs) + ".")

    if hidden:
        parts.append("Label NA majú " + ", ".join(hidden) + ". Snímač na nich nie je.")

    if different:
        parts.append("Rozdiel je pri " + ". ".join(different) + ".")

    return " ".join(parts)


def sensor_label_answer(text):

    """Zhoda labelu a snímača. None, keď veta nie je táto kontrola."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded) or "label" not in folded:
        return None

    if not re.search(r"senzor|snimac|prirad", folded):
        return None

    return {
        "reply": _sensor_label_reply(),
        "understood": "priradenie labelov k snímačom",
        "question": False,
        "proposal": None,
    }


def _card_alias(values, key, fallback):

    text = str((values or {}).get(key) or "").strip()
    return text or fallback


def _hz(value):

    return format(float(value), "g").replace(".", ",")


def test_plan_answer(text):

    """Karta Test-Plans. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold
    from iot_core.test_plans import find_plan

    folded = fold(text or "")

    if _CHANGE.search(folded):
        return None

    about = (
        "test-plans" in folded
        or "test plans" in folded
        or "testovac" in folded
        or "pump test" in folded
        or "valve test" in folded
        or "test cerpad" in folded
        or ("test" in folded and "plan" in folded)
        or ("postup" in folded and "set" in folded and "run" in folded)
        or ("rametr" in folded and "set" in folded and "run" in folded)
    )

    if not about:
        return None

    plan = find_plan("pump_test") or {}
    low = _hz(plan.get("frequency_min_hz", 0))
    high = _hz(plan.get("frequency_max_hz", 50))
    step = _hz(plan.get("frequency_step_hz", 0.5))

    if "hodnot" in folded or "zobraz" in folded:
        reply = (
            "Pump test aj Valve test ukazujú tú istú tabuľku. "
            "p_gen_prim_from_frq, tlak z AI2 meniča v kPa, je v tabuľke. "
            "Bez otvoreného plánu sa neukazuje. Nie je to slučka p_gen_prim. "
            "Ďalej FRQ Drive (RUN alebo STOP), External stop (rozopnuté S4), "
            "Frequency (skutočná Hz), Set frequency (žiadaná Hz) a Frequency source. "
            "Pressure control (internal PID regulator) znamená interný PID regulátor meniča. "
            "Manual frequency je ručná frekvencia. "
            "Keď je zdroj ručná frekvencia, popis je Manual frequency. "
            "Keď je interný PID, popis je Pressure control (internal PID regulator). "
            "V tej istej tabuľke sú Valve Actual Position, Set position a State: Idle keď ventil stojí, Active keď ide, Alarm pri poruche. "
            "Prepínanie plánov kvôli aktuálnemu nastaveniu netreba. "
            "Tlačidlá frekvencie Valve test neukazuje a tlačidlá polohy Pump test neukazuje. "
            "Poznámka Alarms off znamená, že počas plánu sa nové alarmy nezakladajú. "
            "End test or leaving this card restores the state from when the card was opened "
            "znamená návrat do stavu spred prvého Confirm."
        )
    elif ("tlacid" in folded or "button" in folded) and not any(
        word in folded for word in ("odid", "odchod", "opust", "obnov", "refresh")
    ):
        reply = (
            f"Confirm otvorí vybraný plán. Naraz je otvorený len jeden. "
            "End test aj odchod z karty vrátia stav spred prvého Confirm. "
            "Prepnutie plánu ventil ani frekvenciu neprepíše. "
            f"Pump test má −, +, SET, RUN a STOP. SET odošle frekvenciu {low}–{high} Hz s krokom {step} Hz. "
            "RUN spustí menič a STOP ho zastaví. RUN je sivý, kým v tomto otvorení neprejde SET alebo −/+. "
            "Confirm a stará hodnota ho neodomknú. STOP ostane aktívne. "
            "Valve test má −, +, SET, RUN a STOP. SET polohu len uloží a tým odomkne RUN. "
            "RUN posun spustí a STOP pohyb zastaví. Aj tam je RUN sivý, kým SET alebo −/+ polohu neuloží."
        )
    elif (
        "odid" in folded
        or "odchod" in folded
        or "opust" in folded
        or "obnov" in folded
        or "refresh" in folded
    ):
        reply = (
            "Odchod z karty Test-Plans iným tlačidlom, keď karta prestane posielať dotazy, "
            "asi po 15 sekundách vráti stav spred prvého Confirm a plán zatvorí. "
            "End test spraví ten istý návrat hneď. Obnovenie stránky návrat nespustí. "
            "Čerpadlo sa zastaví len vtedy, keď pred kartou stálo."
        )
    elif "end" in folded or "ukon" in folded or "odhlas" in folded:
        reply = (
            "End test aj odhlásenie zo servisu hneď vrátia ventil, beh čerpadla, zdroj frekvencie "
            "a žiadaný tlak do stavu spred prvého Confirm na karte Test-Plans a plán zatvoria. "
            "Čerpadlo sa zastaví len vtedy, keď pred kartou stálo."
        )
    elif "p_gen" in folded or "ai2" in folded:
        reply = (
            "p_gen_prim_from_frq je na karte Test-Plans v tabuľke, keď je plán otvorený. "
            "Bez otvoreného plánu sa neukazuje. "
            "Je to AI2 meniča v kPa. Slučka p_gen_prim je iný snímač."
        )
    elif "ventil" in folded or "expanz" in folded or "valve" in folded:
        reply = (
            "Pump test ventilu žiadnu polohu nezadá. "
            "Valve test: SET uloží 0 až 100 % a ventil sa nepohne. Tým odomkne RUN. "
            "Bez SET alebo −/+ v tomto otvorení je RUN sivý a posun sa nespustí. "
            "Po tom SET spustí RUN posun aj v STOP. "
            "STOP ostane aktívne, pohyb zastaví a z nedotiahnutej polohy neurobí alarm. "
            "Alarm ventilu posun nezastaví. Bez platného Homingu sa posun nezačne. "
            "Prepnutie plánu polohu aj frekvenciu nechá a RUN znova zasiví. "
            "End test, odchod z karty aj odhlásenie zo servisu vrátia stav spred prvého Confirm."
        )
    elif "alarm" in folded or "warning" in folded or "s4" in folded or "extern" in folded:
        reply = (
            "Kým je plán otvorený a servis je čerstvý, nové alarmy sa nezakladajú, mail neodíde "
            "a automatický stop od teploty, zatvoreného ventilu a kavitácie sa neurobí. "
            "Rozopnuté S4 menič zastaví aj počas plánu. Už zapnuté alarmy ostanú a samy sa nepotvrdia. "
            "Červené alarmy sú hore pod menu. Žlté warningy sú dole na karte."
        )
    elif "manual" in folded and ("zapn" in folded or "0" in folded or "nula" in folded):
        reply = (
            "Pump test po Confirm prepne zdroj frekvencie A na ručné zadávanie, P00.06 = 8. "
            "Za behu ide najprv frekvencia, aby menič neprevzal starú hodnotu. "
            "Keď menič stojí a zápis frekvencie odmietne, zdroj sa prepne skôr a frekvencia sa zapíše hneď znova."
        )
    elif (
        "zdroj" in folded
        or "source" in folded
        or "p00" in folded
        or "odmiet" in folded
        or ("pid" in folded and "frekvenc" in folded)
    ):
        reply = (
            "Pump test po Confirm prepne P00.06 z interného PID na ručnú frekvenciu. "
            "RUN zdroj neprepína, len spustí menič na frekvencii, ktorú už má. "
            "Za behu ide najprv zápis frekvencie. Keď menič stojí a zápis frekvencie odmietne, "
            "zdroj sa prepne skôr a frekvencia sa zapíše hneď znova. "
            "Na karte je potom Manual frequency. Návrat na interný PID spraví End test alebo odchod, "
            "keď bol pred kartou interný PID."
        )
    elif ("set" in folded and "run" in folded) or "porad" in folded:
        reply = (
            "Postup na Pump test je najprv SET a potom RUN. SET alebo −/+ zapíše frekvenciu a motor nespustí. "
            "RUN stlač až vtedy, keď Set frequency ukáže zadané Hz. "
            "RUN spustí menič na frekvencii, ktorú už má. "
            "Ďalší SET za behu Hz zmení a nový RUN netreba. "
            "RUN je sivý, kým v tomto otvorení neprejde SET alebo −/+. "
            "Confirm a stará hodnota ho neodomknú. STOP ostane aktívne. "
            "Na Valve test SET polohu len uloží a ventil sa nepohne. "
            "RUN posun spustí aj v STOP. Treba platný Homing. "
            "Aj tam je RUN sivý, kým SET alebo −/+ v tomto otvorení polohu neuloží. "
            "STOP pohyb zastaví a z nedotiahnutej polohy neurobí alarm."
        )
    elif "limit" in folded or "krok" in folded or "hz" in folded:
        reply = (
            f"Ručná frekvencia na karte Test-Plans je {low}–{high} Hz s krokom {step} Hz. "
            "Zadáva sa tlačidlami − a + a tlačidlom SET. Hodnota mimo limitu sa do meniča nepošle."
        )
    elif "potvrd" in folded or "confirm" in folded:
        reply = (
            "Confirm otvorí vybraný plán. Naraz je otvorený len jeden. "
            "Pump test sa sám prepne do ručnej frekvencie a ukáže −, +, SET, RUN a STOP. "
            "Prázdna frekvencia začne na 0 Hz a menič ide na P00.06 = 8. "
            "Confirm RUN neodomkne, ani keď frekvencia začne na 0 Hz. "
            "RUN ostane sivý, kým v tomto otvorení neprejde SET alebo −/+. "
            "Valve test prepne ventil do Manual. SET polohu uloží, RUN posun spustí a STOP ho zastaví. "
            "Aj tam Confirm RUN neodomkne."
        )
    elif "ake" in folded or "zoznam" in folded or "pump" in folded:
        reply = "Na karte Test-Plans sú dva plány, Pump test a Valve test. Zoznam je v config/test_plans.yaml."
    else:
        reply = (
            "Test-Plans je servisná karta, aj na mobile. Mimo servisu v menu nie je. "
            "Má plány Pump test a Valve test. Confirm plán otvorí. "
            "Pump test je ručná frekvencia, najprv SET a potom RUN. "
            "RUN je sivý, kým v tomto otvorení neprejde SET alebo −/+. Confirm ho neodomkne. "
            "Valve test má polohu 0 až 100 %, najprv SET a potom RUN. STOP pohyb zastaví. "
            "End test aj odchod vrátia stav spred prvého Confirm. "
            "Karta ostáva v menu na mobile a mimo servisu v menu nie je."
        )

    return {
        "reply": reply,
        "understood": "karta Test-Plans",
        "question": False,
        "proposal": None,
    }


def hmi_cards_answer(text, values):

    """Obsah kariet HMI. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded) or "kart" not in folded:
        return None

    if "hmi" not in folded and "obsah" not in folded:
        return None

    temp = _card_alias(values, "card.ck_3083es_8ch", "Temp")
    loops = _card_alias(values, "card.ck_7082e_8ch", "Loop")
    drive = _card_alias(values, "card.invt_gd20", "INVT GD20")
    valve = _card_alias(values, "card.em2rs_556", "Step-Driver")

    return {
        "reply": (
            "Menu má vždy Main a Graph. Lišta alarmov je na každej stránke. "
            "Mimo servisu je v menu Assistant. "
            f"V servise sú karty {temp}, {loops}, {drive}, {valve} a Test-Plans. "
            "Setup-Agent je v servise a na mobile v menu nie je. "
            "Main ukazuje t_evap_in a t_evap_out, stavy READY alebo NOT READY, "
            "ONLINE alebo OFFLINE, RUN, STOP alebo UNKNOWN, RUN HOURS, "
            "NO FAULT alebo FAULT, EXT STOP a AUTO START. Má tlačidlo RUN. Mimo servisu má aj Service. "
            f"{temp} je tabuľka PT100. Riadok s labelom NA nie je. Je tam čas posledného zápisu. "
            f"{loops} má prúdy a prepočítané tlaky a prietoky. Riadok s labelom NA nie je. "
            f"{drive} má ONLINE, RUN alebo STOP, NO FAULT alebo FAULT a EXT STOP. "
            "Dá sa zadať žiadaná hodnota, SET, RUN v servise a STOP. "
            "Tabuľka má Setpoint, Setpoint command, PID feedback, AI2, Frequency, Set frequency, "
            "Current, Output voltage, DC bus a Speed. "
            f"{valve} má ONLINE, AUTO alebo MANUAL, RUNNING alebo STOP a ALARM alebo OK. "
            "Tlačidlá sú Clear alarm, Manual, Homing, poloha 0 až 100 %, Auto a setpoint v kPa. "
            "Tabuľka má Mode, Setpoint p7, Requested, Actual, Pulse check, Phase, Homing, tlak p7 a INVT. "
            "Graph kreslí vybrané teploty, prepočty, AI2 a PID. Rozsah je 5 min až 24 h, je tam LIVE a Autoscale. "
            "Assistant odpovedá na otázky a parameter nezapisuje. "
            "Setup-Agent navrhne zmenu, ukáže posledné zmeny a po zápise reštart, keď menič stojí."
        ),
        "understood": "obsah kariet HMI",
        "question": False,
        "proposal": None,
    }


_ITEM_MEANINGS = (
    ("setpoint command", (
        "Setpoint command je posledná žiadaná hodnota tlaku, ktorú karta poslala meniču. "
        "Riadok Setpoint je hodnota, ktorú menič práve hlási. Obe sú v kPa."
    )),
    ("pid feedback", (
        "PID feedback je spätná väzba PID meniča v kPa. Porovnáva sa so žiadanou hodnotou. "
        "Je to iný riadok ako AI2."
    )),
    ("run in service", (
        "RUN in service mode je servisný beh meniča. "
        "Obchádza automatický stop od teploty, od zatvoreného ventilu a od kavitácie. "
        "S4 ostáva. Teplá kavitácia ostane červený alarm a mail odíde."
    )),
    ("run hours", (
        "RUN HOURS je čas behu meniča v hodinách na jedno desatinné miesto. "
        "Počíta sa z nabehnutých sekúnd RUN."
    )),
    ("ext stop", (
        "EXT STOP je externý stop S4 meniča. Nie je to riadok v lište alarmov. "
        "Keď svieti, menič sa nespustí. Platí aj v servise."
    )),
    ("auto start", (
        "AUTO START na Main je čakajúca obnova. Menič sa sám rozbehne len po automatickom stope, "
        "keď sa podmienky vrátia. Ručný STOP, S4, porucha meniča a červená kavitácia túto obnovu zrušia. "
        "Keď menič stojí bez obnovy, treba RUN."
    )),
    ("pulse check", (
        "Pulse check porovná skutočný posun ventilu v krokoch s očakávaným. "
        "MATCH znamená zhodu, DIFFERENT rozdiel a TIMEOUT prekročený čas pohybu. "
        "V zátvorke je skutočný posun a očakávaný posun."
    )),
    ("clear alarm", (
        "Clear alarm ruší alarm krokového pohonu. Master ho vykoná, až keď ventil stojí. "
        "Keď ventil práve ide, povel počká a vykoná sa po zastavení. "
        "Fáza sa vráti na IDLE a Pulse check sa vymaže. "
        "Homing alebo poloha zadané počas alarmu sa nespustia, treba ich stlačiť znova. "
        "Tlačidlo potvrdí len alarm tohto ventilu. Žlté varovania a porucha meniča ostanú."
    )),
    ("dc bus", "DC bus je napätie medziobvodu meniča vo voltoch."),
    ("autoscale", (
        "Autoscale prispôsobí osu grafu nameraným hodnotám. "
        "Druhý stav tlačidla je Full a ten berie pevný rozsah kanála."
    )),
    ("(?<![a-z0-9])ready(?![a-z0-9_])", (
        "READY na Main znamená, že štartovacie teploty držia po celý potrebný čas a vzorka je čerstvá. "
        "NOT READY znamená, že to neplatí a bežné RUN ostane sivé. Samotné READY menič nespustí."
    )),
    ("(?<![a-z0-9])homing(?![a-z0-9])", (
        "Homing je referenčný pohyb ventilu smerom CLOSE, 650 krokov, bez koncových spínačov. "
        "Po ňom je poloha nula. Ručný Homing ide len v Manual, keď je ventil online, bez alarmu a práve nejde. "
        "Prvý Homing bez platnej polohy ide aj pri stojacom meniči. "
        "Ďalší Homing pri platnej polohe chce bežiaci menič. V STOP sa povel označí ako videný a po RUN sa sám nespustí. "
        "V Auto a pri alarme ventilu nejde. Po Clear alarm treba Homing stlačiť znova. "
        "Otvorený Pump test ďalší Homing podrží, kým čerpadlo beží. "
        "V tabuľke valid znamená platnú polohu a required znamená, že homing ešte treba."
    )),
    ("(?<![a-z0-9])phase(?![a-z0-9])", (
        "Phase je fáza pohybu ventilu. IDLE je pokoj, HOMING_MOVE a HOMING_ZERO sú referenčný pohyb, "
        "POSITION_MOVE je jazda na polohu, TRIM_SETTLE je čakanie po kroku doladenia a pri ňom beží odpočet, "
        "TRIM_HOLD je čakanie, kým menič nie je v pásme, a ALARM je porucha pohybu."
    )),
    ("(?<![a-z0-9])live(?![a-z0-9])", (
        "LIVE na grafe obnovuje okno 5 min, 10 min, 30 min alebo 1 h. "
        "Dlhší rozsah ukazuje posledných 10 min."
    )),
    ("(?<![a-z0-9])ai2(?![a-z0-9])", (
        "AI2 na karte meniča je analógový vstup meniča v kPa, na obrazovke ako p_gen_prim_from_frq. "
        "Podľa neho sa sleduje kavitácia. Nie je to slučka i6 a nie je to riadok PID feedback."
    )),
    ("invt na karte ventil|polozka invt", (
        "Položka INVT na karte ventilu hovorí, či menič drží tlak v pásme pre Auto trim. "
        "stable je zelené, keď je menič online, beží, vzorka je čerstvá a rozdiel spätnej väzby "
        "a žiadanej hodnoty je v tolerancii. Číslo v zátvorke je spätná väzba mínus žiadaná hodnota. "
        "Kladné je tlak nad žiadanou hodnotou. no je červené, keď pásmo neplatí. "
        "no bez čísla znamená, že žiadaná hodnota alebo spätná väzba chýba. Vtedy trim čaká."
    )),
)


def item_meaning_answer(text):

    """Význam jednej položky na karte. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    if not re.search(r"znamena|vyznam|(?<![a-z0-9])co je(?![a-z0-9])", folded):
        return None

    for pattern, reply in _ITEM_MEANINGS:
        if not re.search(pattern, folded):
            continue
        if pattern in ("(?<![a-z0-9])phase(?![a-z0-9])", "pulse check", "clear alarm") and "ventil" not in folded:
            continue
        if pattern == "(?<![a-z0-9])live(?![a-z0-9])" and "graf" not in folded:
            continue
        return {
            "reply": reply,
            "understood": "význam položky na karte",
            "question": False,
            "proposal": None,
        }

    return None


def valve_card_item_answer(text):

    """Význam jednej položky na karte Step-Driver. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "step-driver" not in folded and "step driver" not in folded:
        return None

    if not re.search(r"znamena|vyznam|(?<![a-z0-9])co je(?![a-z0-9])", folded):
        return None

    if _CHANGE.search(folded) or _LABEL_VERB.search(folded):
        return None

    blocked = (
        "Tlačidlá polohy, −, + a jej SET sú sivé, keď je ventil offline, v AUTO, práve ide, "
        "v alarme, alebo keď menič nebeží a poloha už je platná."
    )
    items = (
        ("offline", (
            "OFFLINE je červený stav, keď budič ventilu neodpovedá. "
            "Nie je to tlačidlo. Last DB write je pri tom červený."
        )),
        ("(?<![a-z0-9])online(?![a-z0-9])", (
            "ONLINE je zelený stav, keď budič ventilu odpovedá. "
            "Čerstvosť vzorky tým sama nie je. Tú farbí Last DB write."
        )),
        ("running", (
            "RUNNING je zelený stav, keď budič ventilu práve ide. "
            "Nie je to RUN meniča a nie je to tlačidlo."
        )),
        ("(?<![a-z0-9])stop(?![a-z0-9])", (
            "STOP na karte ventilu je sivý stav, keď budič práve nejde. "
            "Nie je to tlačidlo STOP. Táto karta tlačidlo STOP nemá."
        )),
        ("(?<![a-z0-9])alarm(?![a-z0-9])", (
            "ALARM je červený stav poruchy pohybu ventilu. Text je pod tlačidlami. "
            "Žlté varovanie teploty a porucha meniča sú iné. Ruší ho Clear alarm."
        )),
        ("(?<![a-z0-9])ok(?![a-z0-9])", (
            "OK je zelený stav, keď ventil poruchu pohybu nemá."
        )),
        ("tlacidlo manual|manual tlacidlo", (
            "Tlačidlo Manual prepne ventil do Manual. Samo ním nepohne. "
            "Ostáva dostupné aj v AUTO. Posun polohy ide až potom, keď sú jeho tlačidlá zelené."
        )),
        ("tlacidlo auto|auto tlacidlo", (
            "Tlačidlo Auto prepne ventil do Auto. Samo polohu nezadá. "
            "V Auto ventil dolaďuje p7 a ručný posun percentami neberie. Tlačidlo ostáva dostupné."
        )),
        ("(?<![a-z0-9])auto(?![a-z0-9])", (
            "AUTO na karte ventilu je sivý stav, keď je ventil v doladení p7. "
            "Nie je to tlačidlo Auto a nie je to Auto na karte Test-Plans."
        )),
        ("(?<![a-z0-9])manual(?![a-z0-9])", (
            "MANUAL na karte ventilu je zelený stav, keď ventil nie je v Auto. "
            "Vtedy sa dá zadať poloha. Nie je to ručná frekvencia meniča."
        )),
        ("minus|plus", (
            "− a + na karte ventilu len menia návrh polohy o 1 % v rozsahu 0 až 100. "
            "Príkaz nepošlú. Pošle ho až SET. " + blocked
        )),
        ("set poloh|set polo", (
            "SET pri polohe pošle návrh 0 až 100 %. Mimo rozsahu sa nepošle. "
            "Ventil ide, len keď sú splnené podmienky pohybu. " + blocked
        )),
        ("position|poloh 0|0-100|0 az 100", (
            "Position 0–100 % je návrh polohy. Po otvorení karty je v ňom 0, nie Actual. "
            "− a + ho len menia a SET ho pošle. " + blocked
        )),
        ("set setpoint", (
            "SET pri setpointe uloží zadaný tlak p7, keď je v rozsahu na štítku. "
            "Mimo rozsahu sa neuloží. Ventilom sám nepohne. "
            "Ide v Manual aj v Auto a tlačidlo ostáva dostupné."
        )),
        ("setpoint", (
            "Setpoint na karte ventilu je žiadaný tlak p7. "
            "Štítok ukazuje dovolený rozsah. SET ho uloží v Manual aj v Auto a ventilom sám nepohne. "
            "Riadok Setpoint p7 ukazuje uloženú hodnotu v kPa na jedno desatinné miesto."
        )),
        ("(?<![a-z0-9])mode(?![a-z0-9])", (
            "Mode je uložený režim ventilu, AUTO alebo MANUAL."
        )),
        ("requested", (
            "Requested je posledná zadaná poloha. "
            "Percentá sú celé číslo a za lomkou sú kroky. Keď príkaz chýba, je tam pomlčka."
        )),
        ("(?<![a-z0-9])actual(?![a-z0-9])", (
            "Actual je poloha z počítadla krokov budiča, nie zo snímača na ventile. "
            "Percentá sú na jedno desatinné miesto a za lomkou sú kroky. "
            "600 krokov je 100 %. Keď počítadlo chýba, je tam pomlčka."
        )),
        ("p_evap_prim", (
            "p_evap_prim na karte ventilu je nameraný tlak p7 zo slučky, v kPa na jedno desatinné miesto. "
            "Auto ho porovnáva so setpointom. Nie je to žiadaná hodnota."
        )),
        ("last db write|posledn.{0,12}zapis", (
            "Last DB write na karte ventilu je čas poslednej vzorky budiča. "
            "Keď vzorka chýba, je tam čas stavu. "
            "Červený a tučný je, keď je ventil offline alebo je tento čas starší ako 15 s."
        )),
        ("values unchanged|hodnot.{0,24}nezmen", (
            "Values unchanged since sa ukáže, keď je nová vzorka čerstvá, "
            "ale uložené hodnoty ventilu sa nezmenili a ich čas je iný a starší ako 15 s."
        )),
    )

    for pattern, reply in items:
        if re.search(pattern, folded):
            return {
                "reply": reply,
                "understood": "položka na karte Step-Driver",
                "question": False,
                "proposal": None,
            }

    return None


def valve_manual_stop_answer(text):

    """Ručný posun ventilu v STOP. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if "manual" not in folded:
        return None

    if not re.search(r"stop|stoji", folded):
        return None

    if re.search(r"park_percent|closed_stop", folded):
        return None

    if not re.search(r"mozn|da sa|smie|mozem|pohne|posun|nastav|ovlad|otvor|percent", folded):
        return None

    return {
        "reply": (
            "Nie na percentá. Prepnutie expanzného ventilu do Manual ide aj v STOP. "
            "Posun na zadané percentá pri platnej polohe nie. Karta má SET, + a − vypnuté "
            "a master povel označí ako videný. Keď menič neskôr nabehne, ten povel sa sám nespustí. "
            "Treba ho poslať znova za behu. Teploty na to netreba. "
            "Prvý Homing bez platnej polohy ide aj v STOP. "
            "Pump test ventilu polohu nezadá. "
            "Valve test na karte Test-Plans pohne ventilom aj v STOP."
        ),
        "understood": "ručný posun ventilu pri stojacom meniči",
        "question": False,
        "proposal": None,
    }


def valve_reboot_display_answer(text):

    """Čo karta ukáže po reboote pred platným Homingom. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "homing" not in folded and "hominig" not in folded:
        return None

    if not re.search(r"reboot|restart", folded):
        return None

    if not re.search(r"zobraz|obrazov|ukaz|karta|pred.{0,20}plat|plat.{0,20}pred", folded):
        return None

    return {
        "reply": (
            "Kým Homing nie je platný, karta ukazuje Homing required. Číslo v Actual sa za polohu neberie. "
            "Kým budič neodpovie, ostane posledný riadok spred reštartu a stav OFFLINE. "
            "Keď budič odpovie, Phase je HOMING_MOVE počas 650 krokov do zatvorenia a potom HOMING_ZERO, "
            "kým sa počítadlo nenuluje. IDLE je len vtedy, keď počítadlo ešte neprišlo. "
            "Actual je surové počítadlo v percentách a krokoch, môže tam byť stará poloha. "
            "Ak počítadlo chýba, Actual je pomlčka. Requested a Pulse check sú pomlčka. "
            "Alarm je OK. Režim Manual alebo Auto ostane taký, aký bol pred reštartom. "
            "valid sa objaví, až keď počítadlo ukáže nulu. Potom ventil ide na park."
        ),
        "understood": "zobrazenie ventilu po reboote pred platným Homingom",
        "question": False,
        "proposal": None,
    }


def homing_answer(text):

    """Kedy ide ručný Homing. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "homing" not in folded and "hominig" not in folded:
        return None

    if not re.search(r"kedy|mozn|spust|rucn|opakovan|prvy|stoji|stop", folded):
        return None

    return {
        "reply": (
            "Ručný Homing ide len v režime Manual, keď je ventil online, bez alarmu a práve nejde. "
            "Prvý Homing, kým poloha ešte nie je platná, ide aj pri stojacom alebo neznámom meniči. "
            "Teploty na to netreba. "
            "Ďalší Homing, keď poloha už platná je, ide len pri potvrdenom behu meniča. "
            "V STOP je tlačidlo vypnuté a master povel označí ako videný. "
            "Po neskoršom RUN sa sám nespustí. "
            "V Auto sa Homing neprijme. Počas alarmu ventilu tiež nie. "
            "Po Clear alarm treba Homing stlačiť znova. "
            "Pri otvorenom Pump test povel na ďalší Homing master podrží a ventil sa pohne, až keď čerpadlo beží."
        ),
        "understood": "kedy ide ručný Homing",
        "question": False,
        "proposal": None,
    }


def _valve_trim():

    data = yaml.safe_load((ROOT / EM2RS).read_text(encoding="utf-8")) or {}
    return ((data.get("valve") or {}).get("p7_trim") or {})


def valve_auto_percent_answer(text):

    """Posun na percentá v Auto. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if "manual" in folded or not re.search(r"(?<![a-z0-9])auto(?![a-z0-9])", folded):
        return None

    if "percent" not in folded or not re.search(r"posl|posun|zad|da sa|mozn", folded):
        return None

    if re.search(r"neotvor|nad kolko|nad ko", folded):
        return None

    return {
        "reply": (
            "Nie. V Auto master posun na percentá neberie. "
            "Polohu 0 až 100 % tlačidlami −, + a SET berie len Manual. "
            "V Auto ventil dolaďuje tlak výparníka p7 na žiadanú hodnotu z karty."
        ),
        "understood": "posun na percentá v režime Auto",
        "question": False,
        "proposal": None,
    }


def valve_trim_switch_answer(text):

    """Koniec doladenia po prepnutí do Manual. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if "manual" not in folded or not re.search(r"dolad|trim|p7", folded):
        return None

    if not re.search(r"prepn|prepne|vypn", folded):
        return None

    return {
        "reply": (
            "Prepnutie do Manual doladenie p7 hneď ukončí. Ventil sa sám na 50 % nepresunie. "
            "50 % je parkovacia poloha po STOP, nie dôsledok Manual. "
            "V Manual polohu zadáva obsluha a tlak p7 sa sám nedorovnáva. "
            "Nie je to ručná frekvencia meniča."
        ),
        "understood": "doladenie p7 po prepnutí do Manual",
        "question": False,
        "proposal": None,
    }


def valve_trim_limit_answer(text):

    """Horná hranica Auto doladenia. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if not re.search(r"dolad|trim", folded) or not re.search(r"neotvor|nad ", folded):
        return None

    limit = _whole_number(_valve_trim().get("max_open_percent", 50))

    return {
        "reply": (
            f"Auto doladenie expanzný ventil neotvorí nad {limit} %. "
            "To je max_open_percent. Vyššie čerpadlo nestíha dodávať kvapalinu. "
            "Ručný Manual táto hranica neviaže, ten ide až po 100 %."
        ),
        "understood": "horná hranica Auto doladenia",
        "question": False,
        "proposal": None,
    }


def valve_trim_band_answer(text):

    """Odchýlky p7 pre štart a koniec doladenia. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if not re.search(r"p7|dolad|trim", folded):
        return None

    if not re.search(r"odchyl|pokoj|skon|sensitivity|stop_band", folded):
        return None

    if re.search(r"znamena|polozka", folded):
        return None

    trim = _valve_trim()
    sensitive = _whole_number(trim.get("sensitivity_kpa", 1.98))
    stop_band = _whole_number(trim.get("stop_band_kpa", 1.08))
    confirm = _whole_number(trim.get("confirm_samples", 3))
    drive = _whole_number(trim.get("invt_tolerance_kpa", 50))

    return {
        "reply": (
            f"Z pokoja Auto doladenie ide, až keď je odchýlka p7 aspoň {sensitive} kPa "
            f"po {confirm} vzorkách za sebou. "
            f"Skončí, keď je odchýlka {stop_band} kPa alebo menšia. "
            f"Medzi {stop_band} a {sensitive} kPa ventil stojí. "
            f"Pásmo meniča {drive} kPa je invt_tolerance_kpa. "
            "To nie je odchýlka p7. Hovorí, či menič drží svoj tlak, aby doladenie smelo bežať."
        ),
        "understood": "odchýlky p7 pre Auto doladenie",
        "question": False,
        "proposal": None,
    }


def valve_park_answer(text, values):

    """Kam ide ventil po STOP. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if not re.search(r"(?<![a-z0-9])kam(?![a-z0-9])|po stop", folded):
        return None

    if not re.search(r"stop", folded):
        return None

    park = (values or {}).get("valve.park_percent")
    if park is None:
        data = yaml.safe_load((ROOT / EM2RS).read_text(encoding="utf-8")) or {}
        park = (data.get("valve") or {}).get("park_percent", 50)

    return {
        "reply": (
            f"Po STOP ide expanzný ventil na park {_whole_number(park)} %, v Manual aj v Auto. "
            "To isté spraví po poruche meniča a po výpadku jeho komunikácie. "
            "Treba platnú polohu, ventil bez alarmu a ukončený pohyb. "
            "Parkovanie samo čerpadlo nezastaví ani nespustí."
        ),
        "understood": "parkovacia poloha ventilu po STOP",
        "question": False,
        "proposal": None,
    }


def valve_setpoint_answer(text):

    """Kde je žiadaný p7. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "p7" not in folded or not re.search(r"yaml|zadav|ziadan|setpoint", folded):
        return None

    if re.search(r"odchyl|neotvor|k_kpa|sensitivity|max_open", folded):
        return None

    return {
        "reply": (
            "Žiadaný tlak p7 sa zadáva na karte ventilu, v Manual aj v Auto. "
            "Ukladá sa do riadiaceho stavu, nie do YAML. "
            "V YAML blok p7_trim tento kľúč nemá. Doladenie ho použije, keď je ventil v Auto. "
            "Riadok Setpoint p7 ukazuje uloženú hodnotu v kPa na jedno desatinné miesto. "
            "Keď chýba, je tam pomlčka."
        ),
        "understood": "žiadaný tlak p7 expanzného ventilu",
        "question": False,
        "proposal": None,
    }


def valve_position_locked_answer(text):

    """Prečo nejde zadať polohu na karte Step-Driver. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "step-driver" not in folded and "step driver" not in folded and "position" not in folded and "poloh" not in folded:
        return None

    if not re.search(r"position|poloh", folded):
        return None

    if re.search(r"znamena|vyznam|(?<![a-z0-9])co je(?![a-z0-9])", folded):
        return None

    if not re.search(r"neviem|nejde|nemozem|neda|sivy|siva|sive|vypnut|zablok|nedari", folded):
        return None

    return {
        "reply": (
            "Position na karte Step-Driver je sivá, keď je ventil offline, v AUTO, práve ide, v alarme, "
            "alebo keď menič nebeží a poloha už je platná. "
            "− a + len menia číslo v rozsahu 0 až 100 a príkaz nepošlú. "
            "Pošle ho až SET, a to len keď je pole zelené. "
            "Pole sa odomkne, keď je ventil ONLINE, v MANUAL, stojí, bez alarmu a menič beží. "
            "Bežiaci menič zapne RUN in service mode na karte INVT. "
            "Prvý Homing bez platnej polohy ide aj pri stojacom meniči, posun percentami nie."
        ),
        "understood": "sivá poloha na karte Step-Driver",
        "question": False,
        "proposal": None,
    }


def valve_position_answer(text):

    """Teoretická poloha ventilu bez snímača. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if "poloh" not in folded:
        return None

    if not re.search(r"snimac|teoret|aktual|pocitad|viem|aka poloh|akej poloh", folded):
        return None

    return {
        "reply": (
            "Áno. Karta ukazuje teoretickú polohu z počítadla krokov v budiči, nie z merania na ventile. "
            "Po úspešnom Homingu je počítadlo nula. 0 krokov je 0 %, úplne zatvorený ventil. "
            "Plný zdvih je 600 krokov, takže 100 % je 600 krokov. "
            "Na karte je to riadok Actual, v percentách aj v krokoch. "
            "Homing musí byť valid. Kým je required, číslo sa za polohu neberie. "
            "Pulse check porovná počítadlo s príkazom. MATCH znamená zhodu počítadla, nie pohyb vretena. "
            "Stratený krok alebo doraz systém nevidí, lebo snímač polohy ani koncový spínač na ventile nie je. "
            "Po reboote Raspberry sa poloha berie až po novom Homingu. "
            "Prvý Homing ide aj pri stojacom meniči. Kým poloha nie je platná, ostatný posun nejde."
        ),
        "understood": "teoretická poloha ventilu bez snímača",
        "question": False,
        "proposal": None,
    }


def valve_later_move_answer(text):

    """Či sa povel zo STOP vykoná po neskoršom RUN. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if "ventil" not in folded and "expanz" not in folded:
        return None

    if not re.search(r"stop|stoji", folded):
        return None

    if not re.search(r"posun|povel|percent", folded):
        return None

    if not re.search(r"nabeh|neskor|potom|vykon|caka", folded):
        return None

    return {
        "reply": (
            "Nie. Posun zadaný na karte ventilu počas STOP master označí ako videný "
            "a po neskoršom nabehnutí čerpadla ho sám nespustí. Treba ho poslať znova za behu. "
            "Výnimka je otvorený Pump test: ventil sa pohne, až keď čerpadlo beží."
        ),
        "understood": "posun ventilu zadaný počas STOP",
        "question": False,
        "proposal": None,
    }


def valve_mode_answer(text, values):

    """Manual a Auto expanzného ventilu. None, keď veta nie je táto otázka."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")
    expansion = "expanz" in folded or "ventil" in folded
    called_inverter = "expanz" in folded and "menic" in folded
    modes = "manual" in folded or "automat" in folded or re.search(r"(?<![a-z0-9])auto(?![a-z0-9])", folded)

    if not expansion or not (called_inverter or modes):
        return None

    if not called_inverter and not re.search(r"funguj|rezim|pracuj|rozdiel|ovlad|chod", folded):
        return None

    data = yaml.safe_load((ROOT / EM2RS).read_text(encoding="utf-8")) or {}
    valve = data.get("valve") or {}
    trim = valve.get("p7_trim") or {}
    park = (values or {}).get("valve.park_percent")
    if park is None:
        park = valve.get("park_percent")
    k = _whole_number(trim.get("k_kpa_per_step", 0.18))
    limit = _whole_number(trim.get("max_open_percent", 50))
    band = _whole_number(trim.get("invt_tolerance_kpa", 50))
    sensitive = _whole_number(trim.get("sensitivity_kpa", 1.98))
    stop_band = _whole_number(trim.get("stop_band_kpa", 1.08))
    confirm = _whole_number(trim.get("confirm_samples", 3))
    parked = _whole_number(park if park is not None else 50)

    return {
        "reply": (
            "Expanzný menič v systéme nie je. Expanzný je ventil. "
            "Manual a Auto sú jeho režimy na karte ventilu. "
            "Manual a Automatic na karte Test-Plans sú frekvencia frekvenčného meniča. "
            f"V Manual obsluha zadá polohu 0 až 100 % tlačidlami −, + a SET. "
            "Ventil ide na toto percento a tlak p7 sám nedorovnáva. "
            "Posun pri platnej polohe prebehne, keď menič beží. "
            "V STOP sa režim zapnúť dá, povel na percentá master označí ako videný a po RUN ho sám nespustí. "
            "Prvý Homing bez platnej polohy ide aj v STOP. "
            "V Auto ventil dolaďuje tlak výparníka p7 na žiadanú hodnotu z karty. "
            "Ručný posun percentami neberie. "
            f"Pohyb chce zapnuté doladenie, platný homing, bežiaci menič v pásme {band} kPa a číselnú žiadanú hodnotu. "
            f"Krok je round((žiadané p7 − namerané p7) / {k}). Kladný krok otvára a p7 stúpa. "
            f"Nad {limit} % doladenie nejde. "
            f"Z pokoja sa pohne, až keď je odchýlka aspoň {sensitive} kPa po {confirm} vzorkách. "
            f"Beží, kým je odchýlka väčšia ako {stop_band} kPa. Medzi týmito hranami stojí. "
            "Štartovacie teploty na pohyb netreba. "
            f"V oboch režimoch po STOP, poruche meniča alebo výpadku jeho komunikácie ide ventil na park {parked} %, "
            "ak má platnú polohu, nie je v alarme a pohyb skončil."
        ),
        "understood": "Manual a Auto expanzného ventilu",
        "question": False,
        "proposal": None,
    }


def explained_answer(text, values):

    """Odpoveď bez návrhu zmeny. None, keď veta ide do modelu alebo je to úprava."""

    stopped = valve_manual_stop_answer(text)

    if stopped:
        return stopped

    reboot_display = valve_reboot_display_answer(text)

    if reboot_display:
        return reboot_display

    homing = homing_answer(text)

    if homing:
        return homing

    wired = wiring_answer(text, values)

    if wired:
        return wired

    alarmed = alarm_answer(text)

    if alarmed:
        return alarmed

    measured = measurement_answer(text, values)

    if measured:
        return measured

    lost = comm_loss_answer(text)

    if lost:
        return lost

    promoted = loop_warning_answer(text)

    if promoted:
        return promoted

    board = pi_temperature_answer(text)

    if board:
        return board

    configured = pi_configuration_answer(text)

    if configured:
        return configured

    labeled = sensor_label_answer(text)

    if labeled:
        return labeled

    planned = test_plan_answer(text)

    if planned:
        return planned

    auto_percent = valve_auto_percent_answer(text)

    if auto_percent:
        return auto_percent

    switched = valve_trim_switch_answer(text)

    if switched:
        return switched

    limited = valve_trim_limit_answer(text)

    if limited:
        return limited

    band = valve_trim_band_answer(text)

    if band:
        return band

    setpoint = valve_setpoint_answer(text)

    if setpoint:
        return setpoint

    parked = valve_park_answer(text, values)

    if parked:
        return parked

    later = valve_later_move_answer(text)

    if later:
        return later

    locked = valve_position_locked_answer(text)

    if locked:
        return locked

    position = valve_position_answer(text)

    if position:
        return position

    modes = valve_mode_answer(text, values)

    if modes:
        return modes

    cards = hmi_cards_answer(text, values)

    if cards:
        return cards

    item = item_meaning_answer(text)

    if item:
        return item

    valve_item = valve_card_item_answer(text)

    if valve_item:
        return valve_item

    return ambiguous_start_answer(text, values)


def ask(text, history, values, drive, cfg, var_dir=None, client_factory=_client):

    opts = settings(cfg)

    if not opts["enabled"]:
        raise AgentError("The agent is disabled in common.yaml.")

    text = (text or "").strip()

    if not text:
        raise AgentError("Write what should change.")

    if len(text) > MAX_TEXT:
        raise AgentError(f"The sentence is longer than {MAX_TEXT} characters.")

    if is_channel_catalog(text):
        return {
            "reply": channel_catalog(),
            "understood": "zoznam čísiel kanálov, zariadení a aliasov kariet",
            "question": False,
            "proposal": None,
        }

    renamed = label_change(text, values)

    if renamed:
        return renamed

    cards = card_alias_answer(text, values, propose=True)

    if cards:
        return cards

    hours = run_hours_answer(text, drive, cfg)

    if hours:
        return hours

    explained = explained_answer(text, values)

    if explained:
        return explained

    _reserve(var_dir, opts)
    answer = _call(build_messages(text, history, values, drive), opts, client_factory)

    if not isinstance(answer, dict) or not isinstance(answer.get("reply"), str):
        raise AgentError("The agent replied unclearly. Try another sentence.")

    changes = [] if answer.get("question") else [c for c in answer.get("changes") or [] if isinstance(c, dict)]

    return {
        "reply": answer["reply"],
        "understood": answer.get("understood") or "",
        "question": bool(answer.get("question")),
        "proposal": proposal(changes, values) if changes else None,
    }
