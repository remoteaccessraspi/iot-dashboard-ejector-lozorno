"""Akcie Setup-Agenta, ktoré nie sú zmenou kľúča v YAML.

Dnes jediná: vynulovanie RUN HOURS (stĺpec run_seconds v invt_gd20_state).
Model o akcii nerozhoduje. Vetu rozpozná intent(), zapíše ju až endpoint
po dvojitom potvrdení a len pri stojacom meniči.
"""

import re

from iot_core.devices.invt_gd20 import gd20_run_hours

RESET = "run_hours_reset"
RESTORE = "run_hours_restore"
ACTIONS = (RESET, RESTORE)

LABEL = "RUN HOURS (drive run counter)"
LABEL_RESTORE = "RUN HOURS (undo the reset)"


class ActionError(Exception):
    pass


# --------------------------------------------------
# ROZPOZNANIE VETY
# --------------------------------------------------

_SUBJECT = re.compile(
    r"(?<![a-z0-9])(?:run[\s_-]*hours?|prevadzkov\w*\s+hodin\w*|hodin\w*\s+(?:behu|chodu|prevadzky)"
    r"|pocitadl\w*\s+(?:hodin\w*|behu))(?![a-z0-9])"
)
# Slovo o nulovaní v akomkoľvek tvare (aj podstatné meno: „po resete“, „vynulovanie“).
_RESET = re.compile(
    r"(?<![a-z0-9])(?:z|vy|pre)?(?:nul\w*|reset\w*)(?![a-z0-9])"
    r"|(?<![a-z0-9])(?:vynul\w*|zmaz\w*|vymaz\w*|odznova|nanovo)(?![a-z0-9])"
    r"|(?<![a-z0-9])od\s+nuly(?![a-z0-9])"
    r"|(?<![a-z0-9])na\s+0(?![0-9.,])"
    r"|(?<![a-z0-9])(?:pocitat\s+znova|znova\s+pocitat)(?![a-z0-9])"
)
_NEGATED = re.compile(r"(?<![a-z0-9])ne(?:vynul|nuluj|nulov|reset|zresetuj|zmaz|vymaz)")

# Povel: rozkazovací tvar, „chcem/potrebujem + neurčitok“, zdvorilá výzva alebo samotný neurčitok na začiatku.
_IMPERATIVE = re.compile(
    r"(?<![a-z0-9])(?:vynuluj|nuluj|resetuj|zresetuj|zmaz|vymaz|zacni|pocitaj)(?:te)?(?![a-z0-9])"
)
_INFINITIVE = r"(?:vynulovat|nulovat|resetovat|zresetovat|vymazat|zmazat)"
_DESIRE = re.compile(
    r"(?<![a-z0-9])(?:chcem|chceme|potrebujem|potrebujeme|prosim|mozes|mozete|vies|vieme|musime|musim)"
    r"(?:\s+\w+){0,3}?\s+" + _INFINITIVE + r"(?![a-z0-9])"
)
_BARE = re.compile(r"^\s*(?:prosim\s+)?" + _INFINITIVE + r"(?![a-z0-9])")
_SET_NUMBER = re.compile(
    r"(?<![a-z0-9])(?:nastav|zadaj|zmen|daj|dajte|pridaj|odpocitaj|zvys|znиz)\w*\b.{0,40}?\b[1-9]\d*(?:[.,]\d+)?"
)
_SET_ZERO = re.compile(r"(?<![a-z0-9])(?:nastav|daj|dajte)\w*\b.{0,40}?\bna\s+(?:nulu|0(?![0-9.,]))")

# Otázkové znaky: vtedy sa neprijme ani povel (napr. „Ako vynulujem…“, „Dá sa vynulovať…“).
_HOW = re.compile(
    r"(?<![a-z0-9])(?:ako|da\s+sa|je\s+mozne|mozem|co\s+sa\s+stane|preco|kedy|kde)(?![a-z0-9])"
)


def intent(text):

    """'reset' pre povel, 'how' pre otázku o resete, 'set' pre pokus zadať číslo, inak None."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")

    if not _SUBJECT.search(folded) or _NEGATED.search(folded):
        return None

    if not _RESET.search(folded):
        return "set" if _SET_NUMBER.search(folded) else None

    command = _IMPERATIVE.search(folded) or _DESIRE.search(folded) or _BARE.search(folded) or _SET_ZERO.search(folded)

    if command and not _HOW.search(folded):
        return "reset"

    return "how"


# Odpoveď na otázku z pevných faktov. Každá téma je jedna veta, spoja sa tie, ktoré otázka spomína.
_TOPICS = (
    (r"(?<![a-z0-9])(?:bezi|bezia|beziac\w*|za\s+behu|pocas\s+behu|pri\s+behu|stoji|stojac\w*)(?![a-z0-9])",
     "Za behu sa to nedá. RUN HOURS sa vynulujú len pri stojacom meniči a počas behu server zápis odmietne."),
    (r"spat|vrat|revert|obnov|naspat|undo",
     "Vrátiť sa to dá: v Recent changes je pri resete tlačidlo Revert. Pripočíta starú hodnotu späť k hodinám "
     "odbehnutým od resetu, ide len raz a len pri stojacom meniči."),
    (r"star\w+\s+hodnot\w*|povodn\w*\s+hodnot\w*|uloz|zapis\w*|zaznam|log|zostan|ostan",
     "Stará hodnota ostane v zozname zmien (Recent changes) a v súbore var/setup-changes.jsonl s dátumom a textom "
     "požiadavky. Do histórie meraní sa neukladá."),
    (r"restart|reboot",
     "Reštart netreba. Hodnota sa zapíše hneď do RAM databázy aj na kartu SD a karta Main ju ukáže po obnovení."),
    (r"(?<![a-z])(?:alarm\w*|start\w*|stop\w*|ventil\w*|pid|ovplyv\w*)",
     "RUN HOURS je len počítadlo. Nespúšťa ani nezastavuje menič, nevyvolá alarm a neovplyvní ventil ani PID. "
     "Zmení sa len zobrazená hodnota RUN HOURS."),
    (r"histori|graf|tabulk|archiv",
     "Hodnota sa neukladá do histórie ani do grafov. Je to jedno pole v stave meniča (run_seconds), zmení sa len ono "
     "a teploty, tlaky ani iné merania sa nedotknú."),
)

# Len keď otázka nespomína nič konkrétne.
_NEEDED = (
    "RUN HOURS počíta beh meniča, nie čerpadla. Vynulujte ich, keď chcete po výmene čerpadla počítať hodiny nového "
    "čerpadla od nuly. Postup: "
)

_HOW_TO = (
    "RUN HOURS vynulujete vetou, napríklad „Vynuluj run hours, vymenili sme čerpadlo“. "
    "Agent ukáže aktuálnu hodnotu a nulu. Zápis chce dvakrát Accept a ide len pri stojacom meniči. "
    "Počítadlo sa začne od nuly, stará hodnota ostane v zozname zmien a Revert ju pripočíta späť k hodinám od resetu. "
    "Reštart netreba."
)


SET_ANSWER = (
    "RUN HOURS sa cez Setup nedajú nastaviť na zadané číslo ani upraviť. Dá sa len vynulovať, vetou "
    "„Vynuluj run hours“. Ďalej počítadlo ráta samo z behu meniča."
)


def how_answer(text):

    """Odpoveď na otázku o resete RUN HOURS. Konkrétne témy z otázky, inak celý postup."""

    from iot_core.setup.manuals import fold

    folded = fold(text or "")
    parts = [sentence for pattern, sentence in _TOPICS if re.search(pattern, folded)]

    if parts:
        return " ".join(parts[:3])

    if re.search(r"treba|potrebn|zmysel|oplati|nutne", folded):
        return _NEEDED + _HOW_TO

    return _HOW_TO


# --------------------------------------------------
# NÁVRH PRE KARTU
# --------------------------------------------------

def hours(seconds):

    return gd20_run_hours(seconds)


def _item(action, old_seconds, new_seconds, label, **extra):

    return {
        "id": action,
        "label": label,
        "old": hours(old_seconds),
        "new": hours(new_seconds),
        "unit": "h",
        **extra,
    }


def reset_proposal(seconds):

    old = hours(seconds)

    return {
        "changes": [],
        "errors": [],
        "edges": [],
        "warnings": [
            f"The RUN HOURS counter of the drive on the Main card starts again from 0. "
            f"The previous value {old} h is kept only in the change list. "
            "Use it after the pump was replaced, not as a routine. "
            "Revert adds the previous hours back to the hours counted since the reset."
        ],
        "actions": [_item(RESET, seconds, 0, LABEL)],
        "restart": False,
    }


def restore_proposal(entry, seconds):

    back = int(entry.get("old_seconds") or 0)

    return {
        "changes": [],
        "errors": [],
        "edges": [],
        "warnings": [
            f"Adds the previous {hours(back)} h back to the hours counted since the reset. "
            "It can be done only once for this reset."
        ],
        "actions": [_item(RESTORE, seconds, int(seconds) + back, LABEL_RESTORE, ts=entry.get("ts"))],
        "restart": False,
    }


# --------------------------------------------------
# ZÁPIS DO DATABÁZY
# --------------------------------------------------

_SELECT = "SELECT run_seconds FROM invt_gd20_state WHERE device_id = %s"


def _value(row):

    if row is None:
        return None

    value = row["run_seconds"] if isinstance(row, dict) else row[0]
    return None if value is None else int(value)


def read_seconds(conn, device_id):

    with conn.cursor() as cur:
        cur.execute(_SELECT, (int(device_id),))
        return _value(cur.fetchone())


def change_hot(conn, device_id, action, add_seconds=0):

    """Atomicky nastaví alebo zvýši run_seconds. Vráti (stará, nová) v sekundách.

    updated_ts = updated_ts: stĺpec má ON UPDATE CURRENT_TIMESTAMP a bez toho by sa
    stará vzorka meniča tvárila ako čerstvá.
    """

    if action not in ACTIONS:
        raise ActionError("Unknown action.")

    conn.begin()

    try:
        with conn.cursor() as cur:
            cur.execute(_SELECT + " FOR UPDATE", (int(device_id),))
            old = _value(cur.fetchone())

            if old is None:
                raise ActionError("The drive state row was not found.")

            if action == RESET:
                cur.execute(
                    "UPDATE invt_gd20_state SET run_seconds = 0, updated_ts = updated_ts WHERE device_id = %s",
                    (int(device_id),),
                )
            else:
                cur.execute(
                    "UPDATE invt_gd20_state SET run_seconds = run_seconds + %s, updated_ts = updated_ts "
                    "WHERE device_id = %s",
                    (int(add_seconds), int(device_id)),
                )

            cur.execute(_SELECT, (int(device_id),))
            new = _value(cur.fetchone())

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return old, new


def mirror_archive(connect, device_id, seconds):

    """Rovnaká hodnota na kartu SD, aby reboot do 200 s nevrátil staré hodiny.

    Vráti False, keď karta neodpovie. Najbližšia synchronizácia ju potom dorovná.
    """

    try:
        conn = connect()
    except Exception as error:
        print("setup run hours archive:", error)
        return False

    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE invt_gd20_state SET run_seconds = %s, updated_ts = updated_ts WHERE device_id = %s",
                (int(seconds), int(device_id)),
            )
        return True
    except Exception as error:
        print("setup run hours archive:", error)
        return False
    finally:
        conn.close()


def log_entry(action, request_text, device_id, old, new, archive, reverts=None):

    entry = {
        "ts": None,
        "request": request_text,
        "confirmed": True,
        "action": action,
        "device_id": int(device_id),
        "changes": [{"key": "run_hours", "old": hours(old), "new": hours(new)}],
        "old_seconds": int(old),
        "new_seconds": int(new),
        "archive": bool(archive),
        "restart": False,
    }

    if reverts is not None:
        entry["reverts"] = reverts

    return entry
