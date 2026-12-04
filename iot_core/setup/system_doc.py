"""Úryvky z opisu riadiaceho systému pre otázky o správaní a nastavení.

Heslá, účty a postup vzdialeného pripojenia sa do podkladu nedostanú.
"""

import re

from iot_core.setup.manuals import REGISTER, fold, sanitize
from iot_core.setup.keys import ROOT

PATH = ROOT / "docs/latex/riadiaci-system-ejektorove-chladenie.tex"
WORD = re.compile(r"[a-z0-9]{3,}")
HEADING = re.compile(
    r"\\((?:sub)?section)\{((?:[^{}]|\\[a-zA-Z]+\{[^{}]*\})*)\}"
)
SPLIT = re.compile(r"(?=\\(?:sub)?section\{)")
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.I)
SECRET = re.compile(r"password|identifed by|identified by|-padmin", re.I)
SKIP = ("vzdialeny pristup", "pripojenie k databaze", "mapovanie obrazkov", "secrets.yaml")
STOP = {
    "ako", "aby", "ale", "alebo", "bez", "bol", "bude", "cize", "iba", "ked",
    "kde", "kto", "kym", "nie", "ona", "ono", "pre", "pri", "pro", "som",
    "tak", "ten", "toto", "tato", "the", "and", "co", "sa", "na", "je",
}


def excerpts(question, limit=3, max_chars=8000):

    """Najviac `limit` kapitol, ktorých slová sa kryjú s otázkou."""

    asked = set(WORD.findall(fold(question or ""))) - STOP

    if not asked:
        return ""

    scored = []

    for title, text in _chapters():
        score = len(asked & set(WORD.findall(fold(text))))

        if score:
            scored.append((score, title, text))

    if not scored:
        return ""

    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = []
    used = 0

    for _score, title, text in scored[:limit]:
        room = max_chars - used

        if room <= 0:
            break

        body = text if len(text) <= room else text[:room] + "\n…\n"
        chosen.append(f"### {title}\n\n{body}")
        used += len(body)

    if not chosen:
        return ""

    return (
        "Opis riadiaceho systému na tejto lokalite. "
        "Použi ho na otázky o správaní a nastavení: štart, stop, teploty, "
        "ventil, kavitácia, alarmy, servis a čo Setup-Agent mení.\n"
        "Číslo zapisovateľného kľúča ber zo správy s aktuálnymi hodnotami. "
        "Keď sa líši od tohto opisu, číslo ber odtiaľ a význam odtiaľto.\n"
        "Vysvetlenie nie je návrh, takže changes nechaj prázdne.\n"
        "Adresu registra, heslo, účet a postup vzdialeného pripojenia do odpovede nepíš. "
        "Čo tu nie je, povedz a nevymýšľaj.\n\n"
        + "\n\n".join(chosen)
    )


def _chapters():

    raw = PATH.read_text(encoding="utf-8")
    start = raw.find("\\section{")

    if start < 0:
        return []

    chapters = []
    skipping = False

    for part in SPLIT.split(raw[start:]):
        found = HEADING.match(part)

        if not found:
            continue

        kind, title = found.groups()
        hidden = any(name in fold(title) for name in SKIP)

        if kind == "section":
            skipping = hidden

        if skipping or hidden:
            continue

        text = _plain(part)

        if text:
            chapters.append((f"Riadiaci systém / {_plain(title)}", text))

    return chapters


def _plain(text):

    text = re.sub(r"(?<!\\)%.*", "", text)
    text = text.replace("\\%", "%")
    text = re.sub(
        r"\\(?:diagramfigure|hmifigure)(?:\[[^\]]*\])?\{.*?\}\{.*?\}\{.*?\}",
        "",
        text,
        flags=re.S,
    )
    text = text.replace("\\\\", "\n")
    text = text.replace("&", " | ")
    text = text.replace("~", " ")
    text = text.replace("\\_", "_")
    text = text.replace("\\,", " ")
    text = text.replace("\\ ", " ")
    text = text.replace("\\le", " <= ").replace("\\leq", " <= ")
    text = text.replace("\\ge", " >= ").replace("\\geq", " >= ")
    text = text.replace("\\lvert", "|").replace("\\rvert", "|")

    previous = None

    while previous != text:
        previous = text
        text = re.sub(r"\\SI\{([^{}]*)\}\{\\second\}", r"\1 s", text)
        text = re.sub(r"\\si\{\\celsius\}", "°C", text)
        text = re.sub(r"\\(?:texttt|textbf|emph|textit|text)\{([^{}]*)\}", r"\1", text)
        text = re.sub(r"\\enquote\{([^{}]*)\}", r"\1", text)

    text = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?", " ", text)
    text = text.replace("{", "").replace("}", "").replace("$", "")
    text = sanitize(text)
    text = EMAIL.sub("", text)
    text = SECRET.sub("", text)
    lines = []

    for line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", line).strip()

        if not line or line.startswith(("[", "@", "tab:", "fig:", "sec:")):
            continue

        if re.fullmatch(r"[\W\d]+", line):
            continue

        if re.fullmatch(
            r"(table|tabular|itemize|enumerate|description|figure|center|verbatim|small)(\[.*\])?",
            line,
        ):
            continue

        if "@" in line and "cm" in line:
            continue

        lines.append(line)

    return "\n".join(lines).strip()
