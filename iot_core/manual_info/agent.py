"""Read-only poradňa karty Assistant. Rovnaké podklady ako Setup-Agent, bez návrhov zmien."""

import json
import time
from pathlib import Path

from iot_core.core.config import load_openai_secrets
from iot_core.setup.keys import KEYS, ROOT
from iot_core.setup.manuals import excerpts as manual_excerpts, wiring_section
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
}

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
        lines.append(f"- {key} = {json.dumps(values[key], ensure_ascii=False)} ({item.label}; {item.file})")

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


def _call(messages, opts, client_factory):

    import openai

    api_key = load_openai_secrets().get("api_key")

    if not api_key:
        raise AgentError("The agent is not configured. The key is missing.")

    client = client_factory(api_key, float(opts["timeout_s"]))

    try:
        response = client.chat.completions.create(
            model=opts["model"],
            messages=messages,
            response_format=_schema(),
            max_completion_tokens=int(opts["max_output_tokens"]),
            temperature=0.2,
        )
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

    try:
        return json.loads(response.choices[0].message.content)
    except (ValueError, TypeError, IndexError, AttributeError):
        raise AgentError("The agent replied unclearly. Try another sentence.") from None


def ask(text, history, values, drive, cfg, var_dir=None, client_factory=_client):

    opts = settings(cfg)

    if not opts["enabled"]:
        raise AgentError("The agent is disabled in common.yaml.")

    text = (text or "").strip()

    if not text:
        raise AgentError("Write your question.")

    if len(text) > MAX_TEXT:
        raise AgentError(f"The sentence is longer than {MAX_TEXT} characters.")

    _reserve(var_dir, opts)
    answer = _call(build_messages(text, history, values, drive), opts, client_factory)

    if not isinstance(answer, dict) or not isinstance(answer.get("reply"), str):
        raise AgentError("The agent replied unclearly. Try another sentence.")

    return {"reply": answer["reply"]}
