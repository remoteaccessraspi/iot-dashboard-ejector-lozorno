"""Vygeneruje docs/kontrola-200-otazok.md zo zoznamu otázok a ich kontrol.

Spustenie z koreňa projektu:  .venv/bin/python -m tests.system_questions.render
"""

import sys
from collections import OrderedDict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.system_questions import QUESTIONS  # noqa: E402

OUT = ROOT / "docs" / "kontrola-200-otazok.md"


def run(item):

    try:
        return item["check"]() is True
    except Exception:
        return False


def render():

    results = {item["id"]: run(item) for item in QUESTIONS}
    areas = OrderedDict()

    for item in QUESTIONS:
        areas.setdefault(item["area"], []).append(item)

    passed = sum(results.values())
    lines = [
        "# Kontrola vlastností systému: otázky a overené odpovede",
        "",
        f"Stav k {date.today().isoformat()}. Otázok: {len(QUESTIONS)}, odpovedí potvrdených kódom: {passed}.",
        "",
        "Každá odpoveď má spustiteľnú kontrolu v `tests/system_questions/`. Kontrola číta skutočné YAML,",
        "volá skutočné funkcie alebo spustí scenár nad skutočnou konfiguráciou (kniha alarmov v pamäti, HTTP",
        "klient bez databázy, bez mailu a bez Modbus zbernice). Keď sa kód alebo YAML zmení a odpoveď prestane",
        "platiť, test `tests/test_system_questions.py` spadne.",
        "",
        "Obnovenie tohto súboru: `.venv/bin/python -m tests.system_questions.render`.",
        "",
        "## Prehľad",
        "",
        "| Oblasť | Otázok | Potvrdených |",
        "| --- | ---: | ---: |",
    ]

    for name, items in areas.items():
        ok = sum(results[item["id"]] for item in items)
        lines.append(f"| {name} | {len(items)} | {ok} |")

    lines += [f"| **Spolu** | **{len(QUESTIONS)}** | **{passed}** |", ""]

    for name, items in areas.items():
        lines += [f"## {name}", ""]

        for item in items:
            mark = "potvrdené" if results[item["id"]] else "NEPOTVRDENÉ"
            lines += [
                f"**{item['id']}. {item['question']}**",
                "",
                f"Odpoveď: {item['answer']}",
                "",
                f"Zdroj: `{item['source']}`. Kontrola: {mark}.",
                "",
            ]

    OUT.write_text("\n".join(lines), encoding="utf-8")
    return passed, len(QUESTIONS)


if __name__ == "__main__":
    ok, total = render()
    print(f"{OUT}: {ok}/{total}")
