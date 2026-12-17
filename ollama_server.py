#!/usr/bin/env python3
"""Local LLM Dashboard (llama.cpp Vulkan via llama-swap) — servidor ligero para control en tiempo real.

All models are served by llama-swap (llama-swap.service, http://192.168.1.244:8086/v1),
which loads one llama-server at a time on the 12 GiB GPU and swaps on demand.

API:
  GET  /                         -> dashboard HTML
  GET  /api/stats                -> {runtime, service, active_model, mem, cpu, gpu, models}
  GET  /api/model/<id>/stats     -> CPU/RAM del proceso de un modelo concreto
  POST /api/service/<action>     -> start | stop | restart  (llama-swap; stop = unload all models)
  POST /api/model/<id>/<action>  -> start | stop | restart | load | unload | enable | disable
                                    enable/disable = preload this model when llama-swap starts
"""

import collections
import http.server
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

PORT = 8090
HOST_IP = "192.168.1.244"

SWAP_UNIT = "llama-swap.service"
SWAP_PORT = 8086
SWAP_URL = f"http://{HOST_IP}:{SWAP_PORT}"
SWAP_KEY_FILE = os.path.expanduser("~/.config/llama-swap/api-key")
SWAP_CONFIG = os.path.expanduser("~/.config/llama-swap/config.yaml")
SWAP_BIN = os.path.expanduser("~/.local/share/llama-swap/llama-swap")
PRELOAD_BEGIN = "# BEGIN preload (managed by ollama-dashboard)"
PRELOAD_END = "# END preload"

MODELS = [
    {
        "id": "qwen3.5-9b",
        "aliases": ["qwen3.5-9b", "qwen3.5", "qwen35"],
        "name": "Qwen3.5-9B (Q4_K_M)",
        "unit": SWAP_UNIT,
        "port": SWAP_PORT,
        "default": True,
        "mode": "100% VRAM · 64K · ~60 tok/s · por defecto",
        "gguf_size_gb": 5.7,
        "context_length": 65536,
    },
    {
        "id": "qwen3-14b",
        "aliases": ["qwen3-14b", "qwen3"],
        "name": "Qwen3-14B (Q4_K_M)",
        "unit": SWAP_UNIT,
        "port": SWAP_PORT,
        "default": False,
        "mode": "100% VRAM · 64K yarn · ~39 tok/s",
        "gguf_size_gb": 8.4,
        "context_length": 65536,
    },
    {
        "id": "qwen4-35b-a3b",
        "aliases": ["qwen4-35b-a3b", "qwen4", "qwen4-uncensored-64k", "qwen4-uncensored-64k:latest"],
        "name": "Qwen4-35B-A3B MoE (Q4_K_M)",
        "unit": SWAP_UNIT,
        "port": SWAP_PORT,
        "default": False,
        "mode": "MoE RAM + caché VRAM · 64K · ~25 tok/s",
        "gguf_size_gb": 33.5,
        "context_length": 65536,
    },
]

_prev_cpu = None
_cpu_lock = threading.Lock()
_gpu_name_cache = None
_cpu_name_cache = None
_history_lock = threading.Lock()
_cpu_history = collections.deque(maxlen=120)
_gpu_history = collections.deque(maxlen=120)


def _user_systemd_env():
    """Garantiza XDG_RUNTIME_DIR y DBUS_SESSION_BUS_ADDRESS desde el servicio system."""
    env = os.environ.copy()
    uid = os.getuid()
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{uid}/bus")
    return env


def _systemctl_user(*args, timeout=15):
    return subprocess.run(
        ["systemctl", "--user", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_user_systemd_env(),
    )


def _find_model(identifier):
    key = urllib.parse.unquote(identifier or "").strip().lower()
    for m in MODELS:
        if key == m["id"].lower() or key in m["aliases"]:
            return m
    return None


def _default_model():
    for m in MODELS:
        if m.get("default"):
            return m
    return MODELS[0]


def get_unit_state(unit):
    """Devuelve (active_state, enabled_state, main_pid)."""
    try:
        r = _systemctl_user(
            "show", unit, "-p", "ActiveState", "-p", "UnitFileState", "-p", "MainPID",
            timeout=4,
        )
        if r.returncode != 0:
            return "unknown", "unknown", 0
        vals = {}
        for line in r.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
        pid = int(vals.get("MainPID", "0") or 0)
        return vals.get("ActiveState", "unknown"), vals.get("UnitFileState", "unknown"), pid
    except Exception:
        return "unknown", "unknown", 0


def get_ollama_status():
    try:
        r = subprocess.run(
            ["systemctl", "is-active", "ollama"],
            capture_output=True, text=True, timeout=3,
        )
        return r.stdout.strip() or "inactive"
    except Exception:
        return "unknown"


def get_mem_info():
    try:
        r = subprocess.run(["free", "-b"], capture_output=True, text=True, timeout=3)
        for line in r.stdout.splitlines():
            if line.startswith("Mem:"):
                parts = line.split()
                total = int(parts[1])
                used = int(parts[2])
                avail = int(parts[6]) if len(parts) > 6 else int(parts[3])
                return {
                    "total": round(total / 1024**3, 1),
                    "used": round(used / 1024**3, 1),
                    "free": round(avail / 1024**3, 1),
                }
    except Exception:
        pass
    return {"total": 0, "used": 0, "free": 0}


def get_cpu_usage():
    global _prev_cpu
    with _cpu_lock:
        try:
            with open("/proc/stat") as f:
                line = f.readline()
            t = [int(x) for x in line.split()[1:]]
            idle = t[3] + t[4]
            total = sum(t)
            if _prev_cpu is None:
                _prev_cpu = (idle, total)
                return 0.0
            prev_idle, prev_total = _prev_cpu
            _prev_cpu = (idle, total)
            d_idle = idle - prev_idle
            d_total = total - prev_total
            if d_total <= 0:
                return 0.0
            return round(100 * (1 - d_idle / d_total), 1)
        except Exception:
            return 0.0


def _detect_cpu_name():
    global _cpu_name_cache
    if _cpu_name_cache is not None:
        return _cpu_name_cache
    name = "CPU"
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    raw = line.split(":", 1)[1].strip()
                    raw = raw.replace("AMD ", "").replace(" Processor", "")
                    raw = raw.replace(" 8-Core", "").replace(" 6-Core", "").replace(" 12-Core", "").replace(" 16-Core", "")
                    name = raw.strip()
                    break
    except Exception:
        pass
    _cpu_name_cache = name
    return name


def _read_hwmon_sensors():
    """Lee temperaturas de CPU (k10temp), GPU (amdgpu) y disco (nvme), más potencia GPU."""
    sensors = {"cpu_temp": None, "gpu_temp": None, "gpu_power_w": None, "disk_temp": None}
    hwmon_base = "/sys/class/hwmon"
    try:
        for entry in sorted(os.listdir(hwmon_base)):
            hdir = os.path.join(hwmon_base, entry)
            name_p = os.path.join(hdir, "name")
            if not os.path.exists(name_p):
                continue
            with open(name_p) as f:
                hname = f.read().strip()
            if hname in ("k10temp", "coretemp") and sensors["cpu_temp"] is None:
                tp = os.path.join(hdir, "temp1_input")
                if os.path.exists(tp):
                    with open(tp) as f:
                        sensors["cpu_temp"] = round(int(f.read().strip()) / 1000)
            elif hname == "amdgpu":
                tp = os.path.join(hdir, "temp1_input")
                if os.path.exists(tp):
                    with open(tp) as f:
                        sensors["gpu_temp"] = round(int(f.read().strip()) / 1000)
                pp = os.path.join(hdir, "power1_average")
                if os.path.exists(pp):
                    with open(pp) as f:
                        sensors["gpu_power_w"] = round(int(f.read().strip()) / 1_000_000)
            elif hname == "nvme" and sensors["disk_temp"] is None:
                tp = os.path.join(hdir, "temp1_input")
                if os.path.exists(tp):
                    with open(tp) as f:
                        sensors["disk_temp"] = round(int(f.read().strip()) / 1000)
    except Exception:
        pass
    return sensors


def _get_uptime_str():
    try:
        with open("/proc/uptime") as f:
            secs = int(float(f.read().split()[0]))
        days, rem = divmod(secs, 86400)
        hours, rem = divmod(rem, 3600)
        mins = rem // 60
        parts = []
        if days:
            parts.append(f"{days} d")
        if hours:
            parts.append(f"{hours} h")
        parts.append(f"{mins} m")
        return "up " + ", ".join(parts)
    except Exception:
        return ""


def _get_load_1m():
    try:
        with open("/proc/loadavg") as f:
            return float(f.read().split()[0])
    except Exception:
        return 0.0


def _get_disk_info(disk_temp=None):
    try:
        st = os.statvfs("/")
        total = st.f_blocks * st.f_frsize
        avail = st.f_bavail * st.f_frsize
        used = total - (st.f_bfree * st.f_frsize)
        total_gb = round(total / 1024**3)
        used_gb = round(used / 1024**3)
        pct = round(100 * used / total, 1) if total else 0.0
        return {"used_gb": used_gb, "total_gb": total_gb, "pct": pct, "temp": disk_temp}
    except Exception:
        return {"used_gb": 0, "total_gb": 0, "pct": 0.0, "temp": disk_temp}


def _telemetry_sampler_loop():
    """Muestrea CPU y GPU cada 5s para mantener el historial de los últimos 10 minutos."""
    get_cpu_usage()
    while True:
        time.sleep(5)
        cpu = get_cpu_usage()
        gpu_list = get_gpu_info()
        gpu = gpu_list[0]["util"] if gpu_list else 0.0
        with _history_lock:
            _cpu_history.append(cpu)
            _gpu_history.append(gpu)


def get_system_telemetry():
    sensors = _read_hwmon_sensors()
    with _history_lock:
        cpu_hist = list(_cpu_history)
        gpu_hist = list(_gpu_history)
    return {
        "uptime": _get_uptime_str(),
        "cpu_name": _detect_cpu_name(),
        "cpu_temp": sensors["cpu_temp"],
        "load_1m": _get_load_1m(),
        "gpu_temp": sensors["gpu_temp"],
        "gpu_power_w": sensors["gpu_power_w"],
        "disk": _get_disk_info(sensors["disk_temp"]),
        "history": {"cpu": cpu_hist, "gpu": gpu_hist},
    }


def _detect_amd_gpu_name():
    global _gpu_name_cache
    if _gpu_name_cache is not None:
        return _gpu_name_cache
    name = "AMD Radeon GPU"
    try:
        r = subprocess.run(["lspci"], capture_output=True, text=True, timeout=3)
        for line in r.stdout.splitlines():
            if "VGA compatible controller" in line or "Display controller" in line:
                if "Radeon" in line or "AMD" in line:
                    # Extraer modelo legible si existe entre corchetes o tras ':'
                    desc = line.split(":", 2)[-1].strip()
                    if "[" in desc and "]" in desc:
                        parts = [p.split("]")[0] for p in desc.split("[")[1:]]
                        best = max(parts, key=len, default="")
                        if best:
                            if "6700 XT" in best:
                                name = "AMD RX 6700 XT"
                            elif "/" in best:
                                name = best.split("/")[0].strip()
                            else:
                                name = f"AMD {best}" if not best.startswith("AMD") else best
                    else:
                        name = desc[:32]
                    break
    except Exception:
        pass
    _gpu_name_cache = name
    return name


def get_gpu_info():
    """Lee GPU AMD desde sysfs DRM y usa nvidia-smi como fallback."""
    amd_cards = []
    try:
        drm_dir = "/sys/class/drm"
        for entry in sorted(os.listdir(drm_dir)):
            if not entry.startswith("card") or "-" in entry:
                continue
            dev = os.path.join(drm_dir, entry, "device")
            vram_used_p = os.path.join(dev, "mem_info_vram_used")
            vram_total_p = os.path.join(dev, "mem_info_vram_total")
            busy_p = os.path.join(dev, "gpu_busy_percent")
            if os.path.exists(vram_used_p) and os.path.exists(vram_total_p):
                with open(vram_used_p) as f:
                    vram_used = int(f.read().strip())
                with open(vram_total_p) as f:
                    vram_total = int(f.read().strip())
                util = 0.0
                if os.path.exists(busy_p):
                    with open(busy_p) as f:
                        util = float(f.read().strip())
                amd_cards.append({
                    "name": _detect_amd_gpu_name(),
                    "mem_used": round(vram_used / 1024**2, 0),
                    "mem_total": round(vram_total / 1024**2, 0),
                    "util": util,
                })
        if amd_cards:
            return amd_cards
    except Exception:
        pass

    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode != 0:
            return None
        out = []
        for line in r.stdout.strip().splitlines():
            if not line:
                continue
            parts = [p.strip() for p in line.split(",")]
            out.append({
                "name": parts[0],
                "mem_used": float(parts[1]),
                "mem_total": float(parts[2]),
                "util": float(parts[3]),
            })
        return out or None
    except Exception:
        return None


def get_pid_stats(pid):
    if not pid or pid <= 0:
        return None
    try:
        r = subprocess.run(
            ["ps", "-p", str(pid), "-o", "%cpu=,%mem=,rss=,comm="],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode != 0 or not r.stdout.strip():
            return None
        parts = r.stdout.strip().split(None, 3)
        return {
            "pid": str(pid),
            "cpu": float(parts[0]),
            "mem_pct": float(parts[1]),
            "rss_gb": round(int(parts[2]) / 1024 / 1024, 2),
            "cmd": parts[3] if len(parts) > 3 else "",
        }
    except Exception:
        return None


def _swap_key():
    try:
        with open(SWAP_KEY_FILE) as f:
            return f.read().strip()
    except OSError:
        return ""


def _swap_request(path, method="GET", timeout=3):
    """Call the llama-swap API with the shared API key. Returns (status, json_or_dict)."""
    req = urllib.request.Request(SWAP_URL + path, method=method)
    key = _swap_key()
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            try:
                return resp.status, json.loads(body)
            except ValueError:
                return resp.status, {"text": body.decode(errors="replace")[:200]}
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except Exception:
            body = {}
        return e.code, body
    except Exception:
        return 0, {}


def get_running():
    """Return {model_id: {"state", "port"}} from llama-swap /running, or None if unreachable."""
    code, data = _swap_request("/running", timeout=2)
    if code != 200:
        return None
    out = {}
    for r in data.get("running", []):
        m = re.search(r"--port\s+(\d+)", r.get("cmd", ""))
        out[r.get("model")] = {
            "state": r.get("state", "unknown"),
            "port": int(m.group(1)) if m else None,
        }
    return out


def _pid_for_port(port):
    """Find the llama-server PID started by llama-swap on an upstream port."""
    if not port:
        return 0
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().decode(errors="replace").split("\0")
        except OSError:
            continue
        if not args or not args[0].endswith("llama-server"):
            continue
        for i in range(len(args) - 1):
            if args[i] == "--port" and args[i + 1] == str(port):
                return int(pid)
    return 0


_config_lock = threading.Lock()


def get_preload():
    """Models preloaded by llama-swap at startup (managed block in config.yaml)."""
    try:
        with open(SWAP_CONFIG) as f:
            text = f.read()
    except OSError:
        return []
    m = re.search(re.escape(PRELOAD_BEGIN) + r"(.*?)" + re.escape(PRELOAD_END), text, re.S)
    if not m:
        return []
    return re.findall(r'^\s*-\s*"?([^"\n]+?)"?\s*$', m.group(1), re.M)


def set_preload(model_ids):
    """Rewrite the managed preload block, validate with llama-swap and keep a backup.

    Takes effect the next time llama-swap starts (boot/login); the running instance is untouched.
    """
    with _config_lock:
        with open(SWAP_CONFIG) as f:
            text = f.read()
        block = re.compile(r"\n*" + re.escape(PRELOAD_BEGIN) + r".*?" + re.escape(PRELOAD_END) + r"\n?", re.S)
        text = block.sub("\n", text).rstrip("\n") + "\n"
        if model_ids:
            items = "".join(f'      - "{m}"\n' for m in model_ids)
            text += f"\n{PRELOAD_BEGIN}\nhooks:\n  on_startup:\n    preload:\n{items}{PRELOAD_END}\n"
        tmp = SWAP_CONFIG + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o600)
        env = os.environ.copy()
        env["LLAMA_SWAP_API_KEY"] = _swap_key()
        r = subprocess.run([SWAP_BIN, "-validate", "-config", tmp],
                           capture_output=True, text=True, timeout=15, env=env)
        if r.returncode != 0:
            os.remove(tmp)
            return False, (r.stderr.strip() or r.stdout.strip())[:200]
        shutil.copy2(SWAP_CONFIG, SWAP_CONFIG + ".bak-dashboard")
        os.replace(tmp, SWAP_CONFIG)
        return True, ""


_loading = set()
_loading_lock = threading.Lock()


def _load_async(model_id):
    """Ask llama-swap to load a model (it unloads the current one first) without blocking the UI."""
    with _loading_lock:
        if model_id in _loading:
            return False
        _loading.add(model_id)

    def run():
        try:
            _swap_request(f"/upstream/{urllib.parse.quote(model_id)}/health", timeout=600)
        finally:
            with _loading_lock:
                _loading.discard(model_id)

    threading.Thread(target=run, daemon=True).start()
    return True


def inspect_llama_model(cfg, running, preload):
    info = (running or {}).get(cfg["id"])
    state = info["state"] if info else "stopped"
    with _loading_lock:
        pending = cfg["id"] in _loading
    if pending and state not in ("ready", "starting"):
        state = "starting"
    health = {"ready": "ready", "starting": "loading", "stopping": "stopping"}.get(state, "offline")
    pid = _pid_for_port(info["port"]) if info else 0
    return {
        "id": cfg["id"],
        "name": cfg["name"],
        "served_id": cfg["id"],
        "unit": SWAP_UNIT,
        "port": SWAP_PORT,
        "upstream_port": info["port"] if info else None,
        "endpoint": f"{SWAP_URL}/v1",
        "mode": cfg["mode"],
        "active": state in ("ready", "starting"),
        "unit_state": state,
        "enabled": cfg["id"] in preload,
        "health": health,
        "size": int(cfg["gguf_size_gb"] * 1024**3),
        "context_length": cfg["context_length"],
        "process": get_pid_stats(pid) if pid else None,
    }


def _ensure_swap_running():
    if get_unit_state(SWAP_UNIT)[0] != "active":
        _systemctl_user("start", SWAP_UNIT, timeout=30)
        deadline = time.time() + 10
        while time.time() < deadline and get_running() is None:
            time.sleep(0.3)


# --- Stopping llama-swap clients ---------------------------------------------------
# llama-swap loads a model on demand, so an unload is undone as soon as a client
# (OpenCode, Hermes, ...) sends its next request. "stop" therefore also stops the
# local processes that hold a connection to llama-swap, then keeps watching for a
# short time in case a client retries.

# Never stopped: browsers (llama-swap web UI), the desktop and the inference stack.
CLIENT_SKIP_COMMS = {
    "firefox", "firefox-bin", "librewolf", "chrome", "chromium", "brave", "vivaldi-bin", "opera",
    "plasmashell", "kded6", "kwin_wayland", "llama-swap", "llama-server", "systemd",
}
CLIENT_SKIP_UNITS = {SWAP_UNIT, "ollama-dashboard.service", "plasma-plasmashell.service"}
CLIENT_GUARD_SECONDS = 20
_guard_cancel = threading.Event()
_guard_lock = threading.Lock()


def _proc_comm(pid):
    try:
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip()
    except OSError:
        return ""


def _proc_label(pid, comm):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            args = [a for a in f.read().decode(errors="replace").split("\0") if a]
    except OSError:
        args = []
    name = " ".join([os.path.basename(args[0])] + args[1:2]) if args else comm
    return f"{name[:60]} (pid {pid})"


def _proc_uid(pid):
    try:
        return os.stat(f"/proc/{pid}").st_uid
    except OSError:
        return -1


def _proc_unit(pid):
    """Return (scope, unit): scope is 'user' or 'system'; unit is the last cgroup component."""
    try:
        with open(f"/proc/{pid}/cgroup") as f:
            path = f.read().strip().split("::", 1)[-1]
    except OSError:
        return "", ""
    return ("user" if "/user@" in path else "system"), path.rsplit("/", 1)[-1]


def find_swap_clients():
    """Return ({pid: comm} of local processes connected to llama-swap, {remote client IPs})."""
    local, remote = {}, set()
    try:
        out = subprocess.run(
            ["ss", "-tnpH", "state", "established",
             f"( dport = :{SWAP_PORT} or sport = :{SWAP_PORT} )"],
            capture_output=True, text=True, timeout=4,
        ).stdout
    except Exception:
        return local, remote
    me = os.getpid()
    own_ips = {HOST_IP, "127.0.0.1", "::1"}
    for line in out.splitlines():
        cols = line.split()
        if len(cols) < 4:
            continue
        src, dst = cols[2], cols[3]
        if src.endswith(f":{SWAP_PORT}"):  # server side of a connection
            peer = dst.rsplit(":", 1)[0].strip("[]").replace("::ffff:", "")
            if peer not in own_ips:
                remote.add(peer)
            continue
        for comm, pid in re.findall(r'\("([^"]+)",pid=(\d+)', line):
            if int(pid) != me:
                local[int(pid)] = comm
    return local, remote


def stop_swap_clients():
    """Stop local llama-swap clients. Returns (stopped, skipped) label lists."""
    clients, _ = find_swap_clients()
    stopped, skipped, units, procs = [], [], set(), {}
    for pid, comm in clients.items():
        comm = _proc_comm(pid) or comm
        scope, unit = _proc_unit(pid)
        label = _proc_label(pid, comm)
        if comm.lower() in CLIENT_SKIP_COMMS or unit in CLIENT_SKIP_UNITS:
            skipped.append(label)
        elif unit.endswith(".service") and scope == "user":
            units.add(unit)  # stop through systemd so Restart= does not bring it back
        elif unit.endswith(".service"):
            skipped.append(f"{label} [servicio del sistema]")
        elif _proc_uid(pid) == os.getuid():
            procs[pid] = label  # terminal, desktop app or SSH session
        else:
            skipped.append(f"{label} [otro usuario]")
    for unit in sorted(units):
        r = _systemctl_user("stop", unit, timeout=30)
        (stopped if r.returncode == 0 else skipped).append(unit)
    for pid in procs:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.time() + 5
    while time.time() < deadline and any(os.path.exists(f"/proc/{p}") for p in procs):
        time.sleep(0.25)
    for pid in procs:
        if os.path.exists(f"/proc/{pid}"):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    stopped.extend(procs.values())
    return stopped, skipped


def _guard_unload(model_ids):
    """For a short time, stop clients that reconnect and unload the models again.

    model_ids=None means every model. Cancelled by any load/start/restart action.
    """
    if not _guard_lock.acquire(timeout=10):  # a cancelled guard exits within a few seconds
        return
    _guard_cancel.clear()

    def run():
        try:
            end = time.time() + CLIENT_GUARD_SECONDS
            while time.time() < end and not _guard_cancel.wait(1):
                stop_swap_clients()
                for mid, info in (get_running() or {}).items():
                    if (model_ids is None or mid in model_ids) and info["state"] in ("ready", "starting"):
                        path = "/api/models/unload/" + urllib.parse.quote(mid)
                        _swap_request(path, method="POST", timeout=30)
        finally:
            _guard_lock.release()

    threading.Thread(target=run, daemon=True).start()


def _clients_msg(stopped, skipped):
    _, remote = find_swap_clients()
    parts = []
    if stopped:
        parts.append("Parados: " + ", ".join(stopped))
    if skipped:
        parts.append("No parados: " + ", ".join(skipped))
    if remote:
        parts.append("Clientes remotos (párelos en su equipo): " + ", ".join(sorted(remote)))
    return (". " + ". ".join(parts)) if parts else ""


def do_model_action(action, name):
    cfg = _find_model(name)
    if not cfg:
        return {"ok": False, "msg": f"Modelo desconocido: {name}"}
    mid = cfg["id"]

    if action in ("start", "load"):
        _guard_cancel.set()
        _ensure_swap_running()
        others = [m for m in (get_running() or {}) if m != mid]
        _load_async(mid)
        extra = f" (llama-swap descarga {', '.join(others)})" if others else ""
        return {"ok": True, "msg": f"Cargando {cfg['name']} en :{SWAP_PORT}{extra}"}

    if action in ("stop", "unload"):
        _guard_cancel.set()
        stopped, skipped = stop_swap_clients()
        code, data = _swap_request(f"/api/models/unload/{urllib.parse.quote(mid)}", method="POST", timeout=30)
        if code != 200:
            return {"ok": False, "msg": f"Error al descargar {mid}: HTTP {code} {data}"[:200]}
        # También deshabilitar preload para que no se reactive automáticamente
        if mid in get_preload():
            ok, err = set_preload([])
            if not ok:
                return {"ok": False, "msg": f"Error al deshabilitar preload: {err}"[:200]}
        _guard_unload({mid})
        return {"ok": True, "msg": f"{cfg['name']} descargado{_clients_msg(stopped, skipped)}"}

    if action == "restart":
        _guard_cancel.set()
        _ensure_swap_running()
        _swap_request(f"/api/models/unload/{urllib.parse.quote(mid)}", method="POST", timeout=30)
        _load_async(mid)
        # También deshabilitar preload para que no se reactive automáticamente
        if mid in get_preload():
            ok, err = set_preload([])
            if not ok:
                return {"ok": False, "msg": f"Error al deshabilitar preload: {err}"[:200]}
        return {"ok": True, "msg": f"Recargando {cfg['name']} en :{SWAP_PORT}"}

    if action == "enable":
        ok, err = set_preload([mid])
        if not ok:
            return {"ok": False, "msg": f"Config de llama-swap no válida, sin cambios: {err}"}
        return {"ok": True, "msg": f"{cfg['name']} se precargará al arrancar llama-swap"}

    if action == "disable":
        if mid not in get_preload():
            return {"ok": True, "msg": f"{cfg['name']} no tenía precarga"}
        ok, err = set_preload([])
        if not ok:
            return {"ok": False, "msg": f"Config de llama-swap no válida, sin cambios: {err}"}
        return {"ok": True, "msg": f"Precarga desactivada; los modelos se cargan bajo demanda"}

    return {"ok": False, "msg": "Acción desconocida"}


def do_service_action(action):
    """Service-level actions act on llama-swap; 'stop' only unloads models so the endpoint stays up."""
    if action == "start":
        _ensure_swap_running()
        return do_model_action("start", _default_model()["id"])
    if action == "stop":
        _guard_cancel.set()
        stopped, skipped = stop_swap_clients()
        code, _ = _swap_request("/api/models/unload", method="POST", timeout=30)
        if code != 200:
            return {"ok": False, "msg": f"Error al descargar modelos: HTTP {code}"}
        # También deshabilitar todos los modelos del preload
        ok, err = set_preload([])
        if not ok:
            return {"ok": False, "msg": f"Error al deshabilitar preload: {err}"[:200]}
        _guard_unload(None)
        return {"ok": True, "msg": f"Modelos descargados, VRAM libre{_clients_msg(stopped, skipped)}"}
    if action == "restart":
        _guard_cancel.set()
        r = _systemctl_user("restart", SWAP_UNIT, timeout=60)
        if r.returncode != 0:
            return {"ok": False, "msg": f"Error al reiniciar llama-swap: {(r.stderr or r.stdout).strip()}"}
        return {"ok": True, "msg": "llama-swap reiniciado"}
    return {"ok": False, "msg": "Acción desconocida"}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        if self.path == "/":
            self.serve_file(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "ollama_dashboard.html"),
                "text/html; charset=utf-8",
            )
        elif self.path == "/api/stats":
            running = get_running()
            preload = get_preload()
            models = [inspect_llama_model(m, running, preload) for m in MODELS]
            active = next((m for m in models if m["active"]), None)
            swap_state = get_unit_state(SWAP_UNIT)[0]
            with _history_lock:
                cpu_now = _cpu_history[-1] if _cpu_history else get_cpu_usage()
            stats = {
                "runtime": "llama.cpp",
                "service": "active" if active else "inactive",
                "llama_swap": {"state": swap_state, "reachable": running is not None, "endpoint": f"{SWAP_URL}/v1"},
                "active_model": active["id"] if active else None,
                "ollama_service": get_ollama_status(),
                "mem": get_mem_info(),
                "cpu": cpu_now,
                "gpu": get_gpu_info(),
                "system": get_system_telemetry(),
                "models": models,
            }
            self.send_json(stats)
        elif self.path.startswith("/api/model/") and self.path.endswith("/stats"):
            name = self.path.split("/")[3]
            cfg = _find_model(name)
            if not cfg:
                self.send_json({"ok": False, "stats": None})
                return
            info = (get_running() or {}).get(cfg["id"])
            pid = _pid_for_port(info["port"]) if info else 0
            self.send_json({"ok": True, "stats": get_pid_stats(pid)})
        elif self.path.startswith("/api/"):
            action = self.path.split("/")[-1]
            self.send_json(do_service_action(action))
        else:
            self.send_error(404)

    def do_POST(self):
        parts = self.path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] == "api":
            if parts[1] == "service":
                self.send_json(do_service_action(parts[2]))
            elif parts[1] == "model" and len(parts) >= 4:
                self.send_json(do_model_action(parts[3], parts[2]))
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def serve_file(self, path, content_type):
        try:
            with open(path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", len(data))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_error(404)

    def send_json(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(data))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    sampler = threading.Thread(target=_telemetry_sampler_loop, daemon=True)
    sampler.start()
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"LLM Dashboard (llama.cpp) en http://0.0.0.0:{PORT}")
    print(f"Abre http://{HOST_IP}:{PORT} en tu navegador")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAdios")
