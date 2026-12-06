import json
import re
import time
from pathlib import Path

import yaml

from iot_core.core.config import load_openai_secrets
from iot_core.setup import code_lookup
from iot_core.setup.keys import CHANNEL_LABELS, CK, CK7082, EM2RS, GD20, KEYS, ROOT, check, edges
from iot_core.setup.manuals import excerpts as manual_excerpts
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

Máš nástroje search_code a read_file. Opis systému môže byť stará snímka. Keď sa zákazník pýta, ako sa program zachová, alebo čo znamená položka na karte, prvé kolo musí byť search_code alebo read_file a až ďalšia správa je odpoveď. Pri položke hľadaj jej nápis v static/js a templates a prečítaj riadok, ktorý ju skladá. Názov karty nestačí. Jednotka v úvodzovkách pri riadku je jednotka veličiny: V je volt, nie palec. Pri holom návrhu zmeny kľúča nástroje netreba, keď stačia aktuálne hodnoty. Veta s premenuj, oprav … na … alebo skry je návrh zobrazovaného názvu. Nový text v kóde nehľadaj. Keď tam nie je, nie je to dôvod odmietnuť. Kľúč je channels a label, name sa nemení. Čítanie nič nezmení a nič nezapíše. Do reply nepíš adresu registra, slave ID, baud, heslo ani obsah secrets.yaml. Keď súbor nie je povolený, nástroj to povie. Nevymýšľaj namiesto toho. Vysvetlenie z kódu nie je návrh: changes nechaj prázdne, pokiaľ zákazník výslovne nežiadal zmenu kľúča.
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
        lines.append(f"- {key} = {json.dumps(values[key], ensure_ascii=False)} ({item.label}; {item.file})")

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
        "restart": any(KEYS[k].restart for k in accepted),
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
