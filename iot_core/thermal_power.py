"""Orientačné tepelné výkony pre kartu Main.

Počíta sa len z posledných riadkov, ktoré už API číta (temperature a
conversion_table). Nič sa neukladá, nepridáva sa tabuľka ani stĺpec a nič
sa nezapisuje do zariadení. Výsledok je informatívny: bez alarmov a limitov.

Q0   = cp * F_evap * (t_evap_in  - t_evap_out)   [kW]
Qk   = cp * F_cond * (t_cond_out - t_cond_in)    [kW]
Qgen = cp * F_gen  * (t_gen_in   - t_gen_out)    [kW]
EER  = Q0 / Qgen                                 [-]
dQ   = Qk - Q0 - Qgen  (energy_balance)           [kW]

Voda: hustota 1 kg/l, cp = 4,2 kJ/(kg*K), prietok v l/s. F_gen je ručný
parameter (thermal_power.generator_flow_ls), nie meranie. Hodnota, ktorú
nemožno doložiť, sa nevracia (None s dôvodom); nikdy sa nenahrádza nulou.
"""

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LIVE_PATH = ROOT / "config" / "common.yaml"

DEFAULTS = {
    "generator_flow_ls": 2.6,
    "cp_kj_kg_k": 4.2,
    # Prietok pod týmto prahom je šum pri 4 mA, nie prietok.
    "min_flow_ls": 0.05,
    # Pod týmto Qgen sa EER nepočíta (malý menovateľ).
    "min_generator_kw": 5.0,
    # Najstaršia vzorka, ktorá sa ešte berie ako aktuálna.
    "max_age_s": 10.0,
}

# Interné mená kanálov (name sa nemení, label áno).
EVAP_IN = "t_evap_in"
EVAP_OUT = "t_evap_out"
COND_IN = "t_cond_in"
COND_OUT = "t_cond_out"
GEN_IN = "t_gen_in"
GEN_OUT = "t_gen_out"
EVAP_FLOW = "evaporator_flow"
COND_FLOW = "condenser_flow"


_live = {"sig": None, "section": None}


def live_section(path=None):
    """Sekcia thermal_power zo súboru; číta sa znova, keď sa súbor zmení.

    Setup-Agent mení generator_flow_ls v config/common.yaml. Tento údaj slúži
    len na zobrazenie, preto sa preberie bez reštartu služieb. Pri chybe čítania
    sa vráti None a použije sa hodnota z pamäte (cfg).
    """

    path = Path(path) if path else LIVE_PATH

    try:
        stat = os.stat(path)
    except OSError:
        return None

    sig = (str(path), stat.st_mtime_ns, stat.st_size)

    if sig == _live["sig"]:
        return _live["section"]

    try:
        with open(path, encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except (OSError, yaml.YAMLError):
        return None

    section = data.get("thermal_power") if isinstance(data, dict) else None
    section = section if isinstance(section, dict) else None
    _live["sig"] = sig
    _live["section"] = section
    return section


def with_live_settings(cfg, path=None):
    """Kópia cfg s aktuálnou sekciou thermal_power zo súboru."""

    section = live_section(path)

    if section is None:
        return cfg

    merged = dict(cfg or {})
    base = merged.get("thermal_power")
    merged["thermal_power"] = {**(base if isinstance(base, dict) else {}), **section}
    return merged


def settings(cfg):

    section = (cfg or {}).get("thermal_power")
    section = section if isinstance(section, dict) else {}
    values = dict(DEFAULTS)

    for key in DEFAULTS:
        try:
            if key in section and section[key] is not None:
                values[key] = float(section[key])
        except (TypeError, ValueError):
            pass

    return values


def _number(value):

    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if number != number or number in (float("inf"), float("-inf")):
        return None

    return number


def _temperature(value):

    number = _number(value)

    # -999 je neplatná hodnota modulu PT100.
    if number is None or abs(number + 999.0) <= 0.01:
        return None

    return number


def channel_column(cfg, name, prefix):

    """Stĺpec (t1, p5, ...) podľa interného mena a skupiny t/i/p, alebo None.

    i4 aj p4 majú meno condenser_flow, preto sa skupina musí zadať."""

    channels = (cfg or {}).get("channels") or {}

    for column, channel in channels.items():
        if (
            isinstance(channel, dict)
            and channel.get("name") == name
            and str(column).startswith(prefix)
        ):
            return column

    return None


def _value(row, cfg, name, temperature):

    column = channel_column(cfg, name, "t" if temperature else "p")

    if column is None or not row:
        return None

    raw = row.get(column)

    return _temperature(raw) if temperature else _number(raw)


def _age_s(sample_ts, now):

    if sample_ts is None or now is None:
        return None

    try:
        return (now - sample_ts).total_seconds()
    except (TypeError, AttributeError):
        return None


def _gap_s(a, b):

    if a is None or b is None:
        return None

    try:
        return abs((a - b).total_seconds())
    except (TypeError, AttributeError):
        return None


def _item(kw=None, dt=None, flow=None, reason=None):

    return {"kw": kw, "dt_k": dt, "flow_ls": flow, "reason": reason}


def _power(cp, flow, hot, cold, min_flow):

    """Výkon z prietoku a dvoch teplôt, alebo (None, dôvod)."""

    if flow is None or hot is None or cold is None:
        return _item(None, None, flow, "no data")

    dt = hot - cold

    if flow <= min_flow:
        return _item(None, dt, flow, "no flow")

    if dt <= 0:
        return _item(None, dt, flow, "dT <= 0")

    return _item(cp * flow * dt, dt, flow, None)


def compute(temperature_row, loop_row, now, drive_running, cfg, poll_period_s=5.0):

    """Výkony z posledného riadku temperature a conversion_table.

    drive_running: 1/True beží, 0/False stojí, None neznáme (offline/stará vzorka).
    """

    conf = settings(cfg)
    cp = conf["cp_kj_kg_k"]
    min_flow = conf["min_flow_ls"]
    f_gen = conf["generator_flow_ls"]

    result = {
        "cooling": _item(reason="no data"),
        "condenser": _item(reason="no data"),
        "generator": _item(None, None, f_gen if f_gen > 0 else None, "no data"),
        "eer": {"value": None, "reason": "no data"},
        "energy_balance": {"kw": None, "reason": "no data"},
        "generator_flow_ls": f_gen if f_gen > 0 else None,
        "estimate": True,
    }

    if not temperature_row or not loop_row:
        return result

    t_ts = temperature_row.get("ts")
    p_ts = loop_row.get("ts")
    ages = [age for age in (_age_s(t_ts, now), _age_s(p_ts, now)) if age is not None]
    gap = _gap_s(t_ts, p_ts)

    # Vzorky sa párujú podľa času. Master ich zapisuje v jednom cykle, takže
    # tolerancia je jeden poll cyklus.
    if not ages or len(ages) < 2 or max(ages) > conf["max_age_s"]:
        reason = "stale"
    elif gap is None or gap > float(poll_period_s):
        reason = "unpaired"
    else:
        reason = None

    if reason is not None:
        for key in ("cooling", "condenser", "generator"):
            result[key]["reason"] = reason
        result["eer"]["reason"] = reason
        result["energy_balance"]["reason"] = reason
        return result

    evap = _power(
        cp,
        _value(loop_row, cfg, EVAP_FLOW, False),
        _value(temperature_row, cfg, EVAP_IN, True),
        _value(temperature_row, cfg, EVAP_OUT, True),
        min_flow,
    )
    cond = _power(
        cp,
        _value(loop_row, cfg, COND_FLOW, False),
        _value(temperature_row, cfg, COND_OUT, True),
        _value(temperature_row, cfg, COND_IN, True),
        min_flow,
    )

    gen_in = _value(temperature_row, cfg, GEN_IN, True)
    gen_out = _value(temperature_row, cfg, GEN_OUT, True)
    gen_dt = None if gen_in is None or gen_out is None else gen_in - gen_out

    if f_gen <= 0:
        gen = _item(None, gen_dt, None, "no F_gen")
    elif drive_running is None:
        gen = _item(None, gen_dt, f_gen, "drive unknown")
    elif not drive_running:
        # Po zastavení čerpadla ostáva teplotný rozdiel generátora nenulový.
        gen = _item(None, gen_dt, f_gen, "drive stopped")
    else:
        gen = _power(cp, f_gen, gen_in, gen_out, 0.0)

    result["cooling"] = evap
    result["condenser"] = cond
    result["generator"] = gen

    if evap["kw"] is None:
        result["eer"] = {"value": None, "reason": evap["reason"] or "no data"}
    elif gen["kw"] is None:
        result["eer"] = {"value": None, "reason": gen["reason"] or "no data"}
    elif gen["kw"] < conf["min_generator_kw"]:
        result["eer"] = {"value": None, "reason": "power too low"}
    else:
        result["eer"] = {"value": evap["kw"] / gen["kw"], "reason": None}

    # Bilancia sa počíta len z troch platných výkonov; chýbajúci člen sa
    # nikdy nenahrádza nulou.
    missing = next((item for item in (evap, cond, gen) if item["kw"] is None), None)

    if missing is not None:
        result["energy_balance"] = {"kw": None, "reason": missing["reason"] or "no data"}
    else:
        balance = cond["kw"] - evap["kw"] - gen["kw"]
        base = evap["kw"] + gen["kw"]
        result["energy_balance"] = {
            "kw": balance,
            # % z (Q0 + Qgen); pri nulovom základe sa percento neuvádza.
            "pct": balance / base * 100.0 if base > 0 else None,
            "reason": None,
        }

    return result


# ---------------------------------------------------------------------------
# História pre kartu Thermal (len čítanie, nič sa neukladá)
# ---------------------------------------------------------------------------

SERIES_KEYS = ("cooling", "condenser", "generator", "eer", "balance_kw", "balance_pct")


def drive_flags(sample_times, drive_rows, max_age_s, running_of):
    """Stav meniča pre každý čas vzorky: 1, 0 alebo None (neznáme).

    drive_rows: [(ts, status_code), ...] zoradené podľa času. Berie sa posledný
    záznam nie starší ako max_age_s a nie novší ako vzorka. running_of(status)
    vráti True/False/None. Bez takého záznamu je stav neznámy, nič sa nedomýšľa.
    """

    flags = []
    index = 0
    last = None

    for when in sample_times:
        while index < len(drive_rows) and drive_rows[index][0] <= when:
            last = drive_rows[index]
            index += 1

        age = _age_s(last[0], when) if last is not None else None

        if last is None or age is None or age > float(max_age_s):
            flags.append(None)
            continue

        known = running_of(last[1])
        flags.append(None if known is None else (1 if known else 0))

    return flags


def _round(value, digits):

    return None if value is None else round(float(value), digits)


def _mean(values):

    valid = [v for v in values if v is not None]

    return sum(valid) / len(valid) if valid else None


def series(samples, cfg, poll_period_s=5.0, max_points=360):
    """Výkony v čase z rovnakého výpočtu ako živé hodnoty.

    samples: [(ts, temperature_row, loop_row | None, drive_running)], zoradené podľa času.
    Vzorka sa hodnotí k svojmu času, takže nikdy nie je "stará". Neplatná hodnota
    je None (diera v grafe), nikdy 0.

    Pri viac ako max_points vzorkách sa vzorky zlúčia do rovnako dlhých časových
    úsekov a v každom sa spriemerujú len platné hodnoty. Úsek bez platnej hodnoty je
    diera. Krátky chod sa tak nestratí (ako pri vynechávaní vzoriek) a nič sa
    nedopočítava: bez platnej vzorky v úseku nie je hodnota.
    """

    out = {"t": []}

    for key in SERIES_KEYS:
        out[key] = []

    points = []

    for ts, trow, prow, running in samples:
        result = compute(trow, prow, ts, running, cfg, poll_period_s)
        balance = result["energy_balance"]
        points.append((
            ts.timestamp(),
            result["cooling"]["kw"],
            result["condenser"]["kw"],
            result["generator"]["kw"],
            result["eer"]["value"],
            balance["kw"],
            balance.get("pct"),
        ))

    bucket_s = float(poll_period_s)

    if points and max_points and len(points) > int(max_points):
        span = points[-1][0] - points[0][0]
        bucket_s = max(bucket_s, span / int(max_points))

    groups = []

    if len(points) <= int(max_points or len(points)):
        groups = [[p] for p in points]
    else:
        origin = points[0][0]
        last_key = None

        for p in points:
            key = int((p[0] - origin) // bucket_s)

            if key != last_key:
                groups.append([])
                last_key = key

            groups[-1].append(p)

    for group in groups:
        out["t"].append(int(sum(p[0] for p in group) / len(group)))

        for column, (key, digits) in enumerate(
            (("cooling", 2), ("condenser", 2), ("generator", 2), ("eer", 4), ("balance_kw", 2), ("balance_pct", 1)),
            start=1,
        ):
            out[key].append(_round(_mean([p[column] for p in group]), digits))

    # Dlhšia pauza medzi bodmi ako tento prah je diera v grafe, nie spojnica.
    out["gap_s"] = max(15.0, 3.0 * bucket_s)

    return out
