"""Úryvok z PDF manuálu výrobcu. Čísla sa do kritérií neprepisujú."""

import re
import subprocess
from pathlib import Path

from iot_core.setup.manuals import MANUALS, fold, sanitize

_CACHE = {}
_PAGE_CHARS = 2500

# Nainštalované zariadenia a slová, ktorými sa na ne otázka pýta.
_DEVICES = (
    ("CK-7082E", "(已瘦身)CK-7082E Specifications-Vr1.1.pdf", ("7082", "prudov", "sluck")),
    ("CK-3083ES", "CK-3043ES-3083ES Specifications-Vr1.0.pdf", ("3083", "3043", "pt100")),
    ("INVT GD20", "GD20-EU VFD Manual _V1.9.pdf", ("gd20", "invt", "menic")),
    ("EM2RS-556", "EM2RS_User_Manual_V1.5.pdf", ("em2rs", "ventil", "krok")),
)

# Otázka na vec z manuálu výrobcu, nie na prevádzkové kritérium.
_TOPICS = (
    ("rozmer", ("dimension", "mm")),
    ("velkost", ("dimension", "mm")),
    ("kota", ("dimension", "mm")),
    ("sirka", ("dimension", "mm")),
    ("vyska", ("dimension", "mm")),
    ("hlbka", ("dimension", "mm")),
    ("montaz", ("install", "din")),
    ("oled", ("oled", "menu")),
    ("displej", ("oled", "menu")),
)


def excerpts(question):

    """Strana PDF, ktorá k otázke sedí. Inak prázdny reťazec."""

    folded = fold(question or "")
    terms = _terms(folded)
    device = _device(folded)

    if not terms or device is None:
        return ""

    name, filename, _hints = device
    path = MANUALS / filename

    if not path.is_file():
        return ""

    pages = _pages(path)
    ranked = []

    for number, page in enumerate(pages, start=1):
        body = sanitize(page).strip()

        if not body:
            continue

        score = _score(body, terms)

        if score:
            ranked.append((score, number, body))

    if not ranked:
        return ""

    ranked.sort(key=lambda item: (-item[0], item[1]))
    best = ranked[0][0]
    chosen = [item for item in ranked if item[0] * 2 >= best][:2]
    blocks = []

    for _rank, number, body in chosen:
        if len(body) > _PAGE_CHARS:
            body = body[:_PAGE_CHARS] + "\n…"
        note = _dimension_lines(path, number) if "mm" in terms else ""
        blocks.append(f"### {name}, strana {number}, {filename}\n\n{body}")
        if note:
            blocks[-1] += "\n\n" + note

    drawing = ""

    if any("dimension" in fold(item[2]) for item in chosen):
        drawing = (
            "Na výkrese Mechanical Dimensions je vodorovná kóta spredu šírka, "
            "zvislá kóta výška a kóta z boku hĺbka.\n"
        )

    return (
        "Strany PDF manuálu výrobcu nainštalovaného zariadenia. "
        "Rozmery, montáž a menu ber len odtiaľ. Čísla iného zariadenia do odpovede nepatria.\n"
        + drawing
        + "Čo na týchto stranách nie je, povedz a nevymýšľaj.\n\n"
        + "\n\n".join(blocks)
    )


def _terms(folded):

    found = []

    for stem, english in _TOPICS:
        if stem in folded:
            found.extend(english)

    return tuple(dict.fromkeys(found))


def _device(folded):

    best = None
    hits = 0

    for item in _DEVICES:
        count = sum(1 for hint in item[2] if hint in folded)

        if count > hits:
            best = item
            hits = count

    return best


def _score(page, terms):

    folded = fold(page)
    score = 0

    for term in terms:
        if term in folded:
            score += 3 if term == "dimension" else 1

    if re.search(r"\d+\s*mm", folded):
        score += 5

    if "contents" in folded and not re.search(r"\d+\s*mm", folded):
        return 0

    return score


def _dimension_lines(path, page_number):

    """Šírka, výška a hĺbka podľa toho, ako sú kóty na strane položené."""

    callouts = _callouts(path, page_number)
    horizontal = sorted((item for item in callouts if item[0] == "h"), key=lambda item: item[2])
    vertical = [item for item in callouts if item[0] == "v"]

    if not horizontal or not vertical:
        return ""

    width = horizontal[0][1]
    depth = None

    if len(horizontal) > 1 and horizontal[-1][2] - horizontal[0][2] > 40:
        depth = horizontal[-1][1]

    heights = []

    for _kind, value, _y in vertical:
        if value not in heights:
            heights.append(value)

    lines = [f"- šírka {width} mm, vodorovná kóta hore"]
    lines.append("- výška " + ", ".join(f"{value} mm" for value in heights) + ", zvislá kóta")

    if depth and depth != width:
        lines.append(f"- hĺbka {depth} mm, vodorovná kóta dole")

    return "Kóty podľa polohy na tejto strane:\n" + "\n".join(lines)


def _callouts(path, page_number):

    words = _bbox_words(path, page_number)
    used = set()
    found = []

    for index, (x, y, token) in enumerate(words):
        if not re.fullmatch(r"\d+", token):
            continue

        for other, (mx, my, mtoken) in enumerate(words):
            if other in used or mtoken != "mm":
                continue

            same_row = abs(y - my) < 8 and 0 < mx - x < 50
            turned = abs(x - mx) < 15 and 8 <= abs(y - my) < 50

            if same_row or turned:
                used.add(other)
                found.append(("h" if same_row else "v", token, y))
                break

    return found


def _bbox_words(path, page_number):

    path = Path(path)
    key = (path, "bbox", page_number, path.stat().st_mtime)
    cached = _CACHE.get(key)

    if cached:
        return cached

    try:
        result = subprocess.run(
            ["pdftotext", "-f", str(page_number), "-l", str(page_number), "-bbox-layout", str(path), "-"],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []

    words = []

    for match in re.finditer(
        r'<word xMin="([^"]+)" yMin="([^"]+)"[^>]*>([^<]*)</word>',
        result.stdout or "",
    ):
        words.append((float(match.group(1)), float(match.group(2)), match.group(3)))

    _CACHE[key] = words
    return words


def _pages(path):

    text = _text(path)
    return text.split("\f")


def _text(path):

    path = Path(path)
    mtime = path.stat().st_mtime
    cached = _CACHE.get(path)

    if cached and cached[0] == mtime:
        return cached[1]

    try:
        result = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""

    text = result.stdout or ""
    _CACHE[path] = (mtime, text)
    return text
