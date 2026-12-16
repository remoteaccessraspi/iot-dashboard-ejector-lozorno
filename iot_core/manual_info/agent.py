"""Read-only poradňa karty Assistant. Rovnaké podklady ako Setup-Agent, bez návrhov zmien."""

import json
import time
from pathlib import Path

from iot_core.core.config import load_openai_secrets
from iot_core.setup import code_lookup
from iot_core.setup.keys import KEYS, ROOT
from iot_core.setup.manuals import excerpts as manual_excerpts, wiring_section
from iot_core.setup.manual_pdf import excerpts as pdf_excerpts
from iot_core.setup.program import program_sheet
from iot_core.setup.system_doc import excerpts as system_excerpts

MANUAL_PATH = ROOT / "docs/agent/manual_info.md"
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

Máš nástroje search_code a read_file. Opis systému môže byť stará snímka. Keď sa obsluha pýta, ako sa program zachová, alebo čo znamená položka na karte, prvé kolo musí byť search_code alebo read_file a až ďalšia správa je odpoveď. Pri položke hľadaj jej nápis v static/js a templates a prečítaj riadok, ktorý ju skladá. Názov karty nestačí. Jednotka v úvodzovkách pri riadku je jednotka veličiny: V je volt, nie palec. Čítanie nič nezmení a nič nezapíše. Do reply nepíš adresu registra, slave ID, baud, heslo ani obsah secrets.yaml. Keď súbor nie je povolený, nástroj to povie. Nevymýšľaj namiesto toho. Vysvetlenie z kódu nie je návrh: zmenu YAML, mailu ani mena nenavrhuj. Body v sekcii Štart meniča a ventil — bez kruhu majú prednosť pred úryvkom aj pred čítaním. Posun ventilu z karty ventilu v STOP master označí ako videný a po RUN ho sám nespustí. Pre tento povel nepíš, že počká alebo že sa neuskutoční okamžite. Pump test ventilu polohu nezadá. Valve test na karte Test-Plans pohne ventilom hneď, aj v STOP. Prepnutie plánu túto polohu ani frekvenciu neprepíše. Odchod z karty vráti stav spred prvého Confirm. Manual v static/js/test_plans.js je frekvencia meniča.
"""

FORMAT = """
## Formát odpovede

Odpovedáš len JSON objektom podľa schémy:

- `reply`: text pre obsluhu po slovensky.

Žiadne návrhy zmien, žiadne kľúče na zápis. Iba vysvetlenie alebo doplňujúca otázka.
"""


class AgentError(Exception):
    pass


def settings(cfg):

    out = dict(DEFAULTS)
    out.update((cfg or {}).get("manual_info_agent") or {})
    return out


def _schema():

    return {
        "type": "json_schema",
        "json_schema": {
            "name": "manual_info_reply",
            "strict": True,
            "schema": {
                "type": "object",
                "additionalProperties": False,
                "required": ["reply"],
                "properties": {
                    "reply": {"type": "string"},
                },
            },
        },
    }


def _state_message(values, drive):

    lines = [
        "Aktuálne hodnoty povolených kľúčov, čítané práve teraz zo súborov. "
        "Slúžia len na vysvetlenie. Nič z nich sa cez túto kartu nemení:"
    ]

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
        {
            "role": "system",
            "content": MANUAL_PATH.read_text(encoding="utf-8").rstrip()
            + "\n\n"
            + wiring_section()
            + FORMAT,
        },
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


def _usage_path(var_dir):

    return Path(var_dir or ROOT / "var") / "manual-info-usage.json"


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
        print("manual info agent:", type(e).__name__, getattr(e, "status_code", ""))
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
                print(f"manual info agent lookup {name} {str(arguments)[:80]}")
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
                "content": "Odpovedaj teraz JSON objektom s poľom reply. Zmenu nenavrhuj.",
            })

    raise AgentError("The agent replied unclearly. Try another sentence.")


def _label_explanation(renamed):

    from iot_core.setup import agent as setup_agent

    proposal = renamed.get("proposal") or {}
    changes = proposal.get("changes") or []

    if not changes:
        return renamed["reply"]

    change = changes[0]
    channel = change["key"].split(".")[1]
    internal = setup_agent.CHANNEL_LABELS[channel][1]

    return (
        f"Zmenu zobrazovaného názvu kanála {channel} z {change['old']} na {change['new']} "
        f"robí karta Setup-Agent v servisnom režime. Interné meno {internal} ostáva."
    )


def ask(text, history, values, drive, cfg, var_dir=None, client_factory=_client):

    opts = settings(cfg)

    if not opts["enabled"]:
        raise AgentError("The agent is disabled in common.yaml.")

    text = (text or "").strip()

    if not text:
        raise AgentError("Write your question.")

    if len(text) > MAX_TEXT:
        raise AgentError(f"The sentence is longer than {MAX_TEXT} characters.")

    from iot_core.setup import agent as setup_agent

    if setup_agent.is_channel_catalog(text):
        return {"reply": setup_agent.channel_catalog()}

    renamed = setup_agent.label_change(text, values)

    if renamed:
        return {"reply": _label_explanation(renamed)}

    cards = setup_agent.card_alias_answer(text, values, propose=False)

    if cards:
        return {"reply": cards["reply"]}

    explained = setup_agent.explained_answer(text, values)

    if explained:
        return {"reply": explained["reply"]}

    _reserve(var_dir, opts)
    answer = _call(build_messages(text, history, values, drive), opts, client_factory)

    if not isinstance(answer, dict) or not isinstance(answer.get("reply"), str):
        raise AgentError("The agent replied unclearly. Try another sentence.")

    return {"reply": answer["reply"]}
