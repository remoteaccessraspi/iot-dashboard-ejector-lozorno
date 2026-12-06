"""Čítanie kódu pre Setup-Agent a Assistant. Len vybrané súbory, nič sa nezapisuje."""

import json
import re
from pathlib import Path

from iot_core.setup.keys import ROOT

MAX_MATCHES = 12
MAX_LINE = 180
READ_LINES = 80
READ_BEFORE = 40
MAX_CHARS = 6000

_DIRS = ("iot_core", "tests", "config/devices", "docs/agent", "static/js", "templates")
_FILES = (
    "config/common.yaml",
    "docs/latex/riadiaci-system-ejektorove-chladenie.tex",
)
_SUFFIXES = {".py", ".yaml", ".yml", ".md", ".tex", ".js", ".html"}
_DENY = {"secrets.yaml", ".env"}
_HEX = re.compile(r"0x[0-9A-Fa-f]+")
_FC = re.compile(r"\bFC0\d\b")
_SECRET = re.compile(r"(password|api_key|secret|token)\s*[:=]\s*\S+", re.I)
_MODBUS = re.compile(
    r"^(\s*(?:-\s*)?(?:address|slave_id|baudrate|parity|stopbits)\s*:).*$",
    re.I,
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_code",
            "description": (
                "Nájde riadky v kóde, v nastavení a na kartách HMI (static/js, templates). "
                "Pri otázke, čo znamená položka, hľadaj jej nápis, nie len názov karty. "
                "query je doslovný text, aspoň 3 znaky."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Prečíta výrez súboru. path je relatívna cesta od koreňa projektu, "
                "line je riadok, ktorý chceš vidieť. Výrez začína 40 riadkov pred ním, "
                "aby bolo vidno, z čoho sa ten riadok skladá."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "line": {"type": "integer"},
                },
                "required": ["path"],
            },
        },
    },
]


def run(name, arguments, root=ROOT):

    try:
        args = _args(arguments)
    except ValueError:
        return "Argumenty nástroja nie sú JSON."

    if name == "search_code":
        return search(args.get("query"), root)

    if name == "read_file":
        return read_file(args.get("path"), args.get("line"), root)

    return "Tento nástroj nie je povolený."


def search(query, root=ROOT):

    text = " ".join(str(query or "").split())

    if len(text) < 3:
        return "Hľadanie potrebuje aspoň 3 znaky."

    if len(text) > 80:
        text = text[:80]

    needle = text.casefold()
    hits = []

    for path in _files(root):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue

        rel = path.relative_to(Path(root).resolve()).as_posix()

        for number, line in enumerate(lines, start=1):
            score = _hit_score(line, needle, rel)

            if score is None:
                continue

            hits.append((score, rel, number, f"{rel}:{number}: {_clean(line)[:MAX_LINE]}"))

    if not hits:
        return "Nič sa nenašlo."

    hits.sort(key=lambda item: (-item[0], item[1], item[2]))
    shown = [item[3] for item in hits[:MAX_MATCHES]]

    if len(hits) > MAX_MATCHES:
        shown.append("Ďalšie zhody sú skrátené.")

    return _clip("\n".join(shown))


def read_file(raw, line=1, root=ROOT):

    path = _resolve(raw, root)

    if path is None:
        return "Tento súbor sa čítať nesmie."

    try:
        rows = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "Súbor sa nepodarilo prečítať."

    try:
        start = int(line)
    except (TypeError, ValueError):
        start = 1

    if start < 1:
        start = 1

    start = max(1, start - READ_BEFORE)

    if start > len(rows):
        return "Súbor tu končí."

    rel = path.relative_to(Path(root).resolve()).as_posix()
    chunk = rows[start - 1:start - 1 + READ_LINES]
    body = [f"{rel}:{start + offset}: {_clean(item)[:MAX_LINE]}" for offset, item in enumerate(chunk)]
    return _clip("\n".join(body))


def _hit_score(line, needle, rel):

    folded = line.casefold()

    if needle not in folded:
        return None

    whole = rf"(?<![a-z0-9_]){re.escape(needle)}(?![a-z0-9_])"
    score = 10 if re.search(whole, folded) else 1

    if rel.startswith("static/") or rel.startswith("templates/"):
        score += 8
    elif rel.startswith("docs/"):
        score += 2

    return score


def _args(raw):

    if isinstance(raw, dict):
        return raw

    if not isinstance(raw, str) or not raw.strip():
        return {}

    data = json.loads(raw)

    if not isinstance(data, dict):
        raise ValueError

    return data


def _files(root):

    base = Path(root).resolve()
    found = []

    for folder in _DIRS:
        directory = base / folder

        if not directory.is_dir():
            continue

        for path in sorted(directory.rglob("*")):
            if _allowed(path, base):
                found.append(path)

    for name in _FILES:
        path = base / name

        if _allowed(path, base):
            found.append(path)

    return found


def _resolve(raw, root):

    text = str(raw or "").strip().replace("\\", "/")

    if not text or text.startswith("/") or ".." in Path(text).parts:
        return None

    base = Path(root).resolve()
    path = (base / text).resolve()

    try:
        path.relative_to(base)
    except ValueError:
        return None

    if not _allowed(path, base):
        return None

    return path


def _allowed(path, root):

    if not path.is_file() or path.suffix.lower() not in _SUFFIXES:
        return False

    if path.name in _DENY or any(part.startswith(".") or part == "__pycache__" for part in path.parts):
        return False

    try:
        rel = path.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return False

    if rel in _FILES:
        return True

    return any(rel == folder or rel.startswith(folder + "/") for folder in _DIRS)


def _clean(line):

    if _MODBUS.match(line):
        return _MODBUS.sub(r"\1 [vynechané]", line)

    line = _SECRET.sub(r"\1=[vynechané]", line)
    line = _HEX.sub("register", line)
    return _FC.sub("funkcia", line)


def _clip(text):

    if len(text) <= MAX_CHARS:
        return text

    return text[:MAX_CHARS] + "\n…"
