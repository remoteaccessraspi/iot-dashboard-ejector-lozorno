"""Stav tohto Pi do var/info.yaml.

Súbor je miestny záznam, nie nastavenie. Heslá ani sériové číslo dosky tam nie sú.
"""

import asyncio
import hashlib
import json
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
INFO = "var/info.yaml"
BOOT_WINDOW_S = 120
BOOT_RETRY_S = 20
POLL_S = 15 * 60
_SKIP = {"secrets.yaml"}


def ssh_established(text):

    return any(line.strip() for line in str(text or "").splitlines())


def ssh_connected(run=None):

    run = run or _run
    text, error = run(["ss", "-H", "-tn", "state", "established", "sport", "=", ":22"], timeout=1)

    if error and not text:
        return False

    return ssh_established(text)


_CPU_MIN_S = 1.0
_cpu_last = {"at": 0.0, "total": 0, "idle": 0, "temp": None, "load": None}


def cpu_temp_c(path="/sys/class/thermal/thermal_zone0/temp"):

    text = _read(path).strip()

    if not text.lstrip("-").isdigit():
        return None

    return round(int(text) / 1000.0, 1)


def _cpu_times(text):

    for line in str(text or "").splitlines():
        if not line.startswith("cpu "):
            continue

        parts = line.split()[1:]

        if len(parts) < 5 or not all(part.isdigit() for part in parts):
            return None

        values = [int(part) for part in parts]
        idle = values[3] + values[4]

        return sum(values[:8]), idle

    return None


def cpu_stats(now=None, stat_text=None, temp=None):
    """Teplota CPU a záťaž CPU v % od posledného čítania. Čítania bližšie ako 1 s zdieľajú výsledok."""

    now = time.monotonic() if now is None else now
    state = _cpu_last

    if state["at"] and now - state["at"] < _CPU_MIN_S:
        return {"cpu_temp_c": state["temp"], "cpu_load_pct": state["load"]}

    times = _cpu_times(_read("/proc/stat") if stat_text is None else stat_text)
    load = state["load"]

    if times:
        total, idle = times
        span = total - state["total"]

        if state["total"] and span > 0:
            load = round(max(0.0, min(100.0, 100.0 * (span - (idle - state["idle"])) / span)), 1)

        state["total"], state["idle"] = total, idle

    state["at"] = now
    state["temp"] = cpu_temp_c() if temp is None else temp
    state["load"] = load

    return {"cpu_temp_c": state["temp"], "cpu_load_pct": state["load"]}


def wait_seconds(record, started, now):

    online = bool((record.get("tailscale") or {}).get("online"))

    if online or now >= started + BOOT_WINDOW_S:
        return POLL_S

    return BOOT_RETRY_S


def refresh(root=None, run=None):

    root = Path(root or ROOT)
    path = root / INFO
    previous = _load(path)
    fresh = collect(root, run=run, previous=previous)

    if _body(previous) != _body(fresh):
        fresh["updated_at"] = _now()
        _write(path, fresh)
    else:
        fresh["updated_at"] = previous.get("updated_at")

    return fresh


def collect(root, run=None, previous=None, pi=None, app=None):

    root = Path(root)
    run = run or _run
    previous = previous or {}

    return {
        "updated_at": previous.get("updated_at"),
        "tailscale": _tailscale(run, previous),
        "pi": _pi() if pi is None else pi,
        "app": _app(root, run) if app is None else app,
        "config": {"files": _config_files(root)},
    }


def _tailscale(run, previous):

    prev = previous.get("tailscale") if isinstance(previous.get("tailscale"), dict) else {}
    binary = _tailscale_bin()
    status_text, status_err = run([binary, "status", "--json"])
    ip_text, ip_err = run([binary, "ip", "-4"])
    parsed = _status(status_text)
    ipv4 = _ipv4_line(ip_text) or parsed.get("ipv4") or ""
    dns = parsed.get("dns") or ""
    online = parsed["online"] if parsed.get("seen") else bool(ipv4 and not ip_err)

    if not ipv4:
        ipv4 = str(prev.get("ipv4") or "")

    if not dns and ipv4 and ipv4 == str(prev.get("ipv4") or ""):
        dns = str(prev.get("dns") or "")

    error = None

    if not online:
        error = _tailscale_error(status_err or ip_err)

    return {"ipv4": ipv4 or None, "dns": dns or None, "online": bool(online and ipv4), "error": error}


def _status(text):

    if not text:
        return {}

    try:
        data = json.loads(text)
    except ValueError:
        return {}

    self_node = data.get("Self") if isinstance(data, dict) else None

    if not isinstance(self_node, dict):
        return {}

    ips = self_node.get("TailscaleIPs") or []
    ipv4 = ""

    for item in ips:
        found = _ipv4_line(str(item))

        if found:
            ipv4 = found
            break

    dns = str(self_node.get("DNSName") or "").strip().rstrip(".")

    return {"seen": True, "ipv4": ipv4, "dns": dns, "online": bool(self_node.get("Online"))}


def _ipv4_line(text):

    for line in str(text or "").splitlines():
        parts = line.strip().split(".")

        if len(parts) != 4:
            continue

        if all(part.isdigit() and 0 <= int(part) <= 255 for part in parts):
            return line.strip()

    return ""


def _tailscale_error(text):

    raw = (text or "").strip()

    if "no such file" in raw or "not running" in raw or "Failed to connect" in raw:
        return "tailscaled nebeží"

    if not raw:
        return "tailscale neodpovedá"

    return raw.splitlines()[0][:200]


def _tailscale_bin():

    for candidate in ("/usr/bin/tailscale", "/usr/local/bin/tailscale"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    return "tailscale"


def _pi():

    model = _read("/proc/device-tree/model").replace("\x00", "").strip()
    cpu = _read("/proc/cpuinfo")
    os_release = _os_release(_read("/etc/os-release"))
    mem = _mem_mb(_read("/proc/meminfo"))

    if not model:
        model = _cpuinfo_value(cpu, "Model")

    return {
        "model": model or None,
        "revision": _cpuinfo_value(cpu, "Revision") or None,
        "os": os_release or None,
        "kernel": os.uname().release,
        "mem_mb": mem,
    }


def _app(root, run):

    commit, _commit_err = run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"])
    describe, _describe_err = run(["git", "-C", str(root), "describe", "--tags", "--always", "--dirty"])

    return {
        "commit": (commit or "").strip() or None,
        "describe": (describe or "").strip() or None,
    }


def _config_files(root):

    config = Path(root) / "config"
    files = {}

    if not config.is_dir():
        return files

    for path in sorted(config.rglob("*.yaml")):
        rel = path.relative_to(config).as_posix()

        if path.name in _SKIP or not path.is_file():
            continue

        files[rel] = hashlib.sha256(path.read_bytes()).hexdigest()

    return files


def _load(path):

    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}

    return data if isinstance(data, dict) else {}


def _body(record):

    data = dict(record or {})
    data.pop("updated_at", None)
    return data


def _write(path, record):

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    text = yaml.safe_dump(record, allow_unicode=True, sort_keys=False, default_flow_style=False)
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _now():

    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read(path):

    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _cpuinfo_value(text, key):

    prefix = key + "\t:"

    for line in text.splitlines():
        if line.startswith(prefix) or line.startswith(key + ":"):
            return line.split(":", 1)[1].strip()

    return ""


def _os_release(text):

    for line in text.splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')

    return ""


def _mem_mb(text):

    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()

            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1]) // 1024

    return None


def _run(args, timeout=5):

    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)

    if proc.returncode != 0:
        return None, (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()

    return proc.stdout, ""


async def loop(stop, root=None):

    root = root or ROOT
    started = time.monotonic()

    while not stop.is_set():
        record = {}

        try:
            record = await asyncio.to_thread(refresh, root)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            print("hostinfo:", type(error).__name__)

        try:
            await asyncio.wait_for(stop.wait(), wait_seconds(record, started, time.monotonic()))
            return
        except asyncio.TimeoutError:
            continue
        except asyncio.CancelledError:
            raise
