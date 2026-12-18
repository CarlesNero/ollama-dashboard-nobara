#!/usr/bin/env python3
"""
Dashboard multi-instancia para llama-swap v2.

Gestiona dos instancias:
  - nobara: llama-swap local de Nobara
  - cachy: llama-swap remoto de CachyOS

Funcionalidades:
  - Activación/desactivación exclusiva de modelos
  - Matado de procesos al desactivar un modelo
  - Chat integrado
"""

import collections
import os
import re
import subprocess
import threading
import time
import urllib.parse
import requests
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder='.')
CORS(app)

PORT = int(os.environ.get("PORT", "8090"))

# ---------------------------------------------------------------------------
# Instancias de llama-swap
# ---------------------------------------------------------------------------
INSTANCES = [
    {
        "id": "nobara",
        "name": "Nobara (local)",
        "url": os.environ.get(
            "OLLAMA_BASE_URL",
            os.environ.get("LLAMA_SWAP_URL", "http://127.0.0.1:8086")
        ),
        "api_key": os.environ.get(
            "LLAMA_SWAP_API_KEY",
            "e3e3235f12fe72706ef73445a1effeb5c266257bf2f982bf6a94d75f7c7a66f4"
        ),
    },
    {
        "id": "cachy",
        "name": "CachyOS (.244)",
        "url": os.environ.get("OLLAMA_REMOTE_URL", "http://192.168.1.244:8086"),
        "api_key": os.environ.get(
            "OLLAMA_REMOTE_API_KEY",
            "sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"
        ),
    },
]


def get_instance(inst_id):
    """Obtener instancia por ID."""
    for inst in INSTANCES:
        if inst["id"] == inst_id:
            return inst
    return None


def _find_model_instance(model_name):
    """Devuelve la instancia que tiene el modelo (según el último monitor)."""
    for inst in INSTANCES:
        models = instance_status.get(inst["id"], {}).get("models", [])
        for m in models:
            if m.get("id") == model_name:
                return inst
    return None


# ---------------------------------------------------------------------------
# Telemetría local (contrato del plasmoid: cpu, mem, gpu, system)
# ---------------------------------------------------------------------------
_prev_cpu = None
_cpu_lock = threading.Lock()
_gpu_name_cache = None
_cpu_name_cache = None
_history_lock = threading.Lock()
_cpu_history = collections.deque(maxlen=120)
_gpu_history = collections.deque(maxlen=120)

SWAP_CONFIG = os.environ.get(
    "LLAMA_SWAP_CONFIG", os.path.expanduser("~/.config/llama-swap/config.yaml")
)
SWAP_BIN = os.path.expanduser("~/.local/share/llama-swap/llama-swap")
PRELOAD_BEGIN = "# BEGIN preload (managed by ollama-dashboard)"
PRELOAD_END = "# END preload"
_config_lock = threading.Lock()


def get_cpu_usage():
    """Porcentaje de uso de CPU desde /proc/stat (delta entre llamadas)."""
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
                    raw = re.sub(r"\s*\d+-Core", "", raw)
                    name = raw.strip()
                    break
    except Exception:
        pass
    _cpu_name_cache = name
    return name


def _read_hwmon_sensors():
    """Lee temperaturas de CPU (k10temp/coretemp), GPU (amdgpu) y disco (nvme)."""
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


def get_mem_info():
    """Memoria RAM desde /proc/meminfo (valores en GB)."""
    try:
        with open("/proc/meminfo") as f:
            info = {}
            for line in f:
                k, v = line.split(":", 1)
                info[k.strip()] = int(v.split()[0])  # kB
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", 0)
        used = total - avail
        return {
            "total": round(total / 1024**2, 1),
            "used": round(used / 1024**2, 1),
            "free": round(avail / 1024**2, 1),
        }
    except Exception:
        return {"total": 0, "used": 0, "free": 0}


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
    """CPU/RAM de un proceso local (para el campo process del plasmoid)."""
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


def _local_llama_server_pid(model_id):
    """PID del llama-server de un modelo si corre en ESTA máquina (por --alias)."""
    try:
        pids = os.listdir("/proc")
    except OSError:
        return 0
    for pid_dir in pids:
        if not pid_dir.isdigit():
            continue
        try:
            with open(f"/proc/{pid_dir}/cmdline", "rb") as f:
                args = f.read().decode(errors="replace").split("\0")
        except OSError:
            continue
        if not args or not os.path.basename(args[0]).startswith("llama-server"):
            continue
        for i in range(len(args) - 1):
            if args[i] == "--alias" and args[i + 1] == model_id:
                return int(pid_dir)
    return 0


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


def _telemetry_sampler_loop():
    """Muestrea CPU y GPU cada 5 s para el historial del plasmoid."""
    get_cpu_usage()
    while True:
        time.sleep(5)
        cpu = get_cpu_usage()
        gpu_list = get_gpu_info()
        gpu = gpu_list[0]["util"] if gpu_list else 0.0
        with _history_lock:
            _cpu_history.append(cpu)
            _gpu_history.append(gpu)


# ---------------------------------------------------------------------------
# Precarga (contrato del plasmoid: enable/disable)
# ---------------------------------------------------------------------------
def get_preload():
    """Modelos precargados por llama-swap al arrancar (bloque gestionado)."""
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
    """Reescribe el bloque de precarga. Devuelve (ok, error)."""
    with _config_lock:
        try:
            with open(SWAP_CONFIG) as f:
                text = f.read()
        except OSError as e:
            return False, str(e)
        block = re.compile(r"\n*" + re.escape(PRELOAD_BEGIN) + r".*?" + re.escape(PRELOAD_END) + r"\n?", re.S)
        text = block.sub("\n", text).rstrip("\n") + "\n"
        if model_ids:
            items = "".join(f'      - "{m}"\n' for m in model_ids)
            text += f"\n{PRELOAD_BEGIN}\nhooks:\n  on_startup:\n    preload:\n{items}{PRELOAD_END}\n"
        tmp = SWAP_CONFIG + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o600)
        # Validar con el binario de llama-swap si está disponible
        if os.path.exists(SWAP_BIN):
            env = os.environ.copy()
            env.setdefault("LLAMA_SWAP_API_KEY", INSTANCES[0]["api_key"])
            r = subprocess.run([SWAP_BIN, "-validate", "-config", tmp],
                               capture_output=True, text=True, timeout=15, env=env)
            if r.returncode != 0:
                os.remove(tmp)
                return False, (r.stderr.strip() or r.stdout.strip())[:200]
        try:
            os.replace(tmp, SWAP_CONFIG)
        except OSError as e:
            os.remove(tmp)
            return False, str(e)
        return True, ""


_modes_cache = {}
_modes_cache_time = 0.0


def get_model_modes():
    """Mapa id->mode ('gpu'|'hybrid'|'cpu') derivado de la config local.

    El contrato del plasmoid espera un campo `mode` por modelo. llama-swap
    no lo expone en /models, así que se deduce del comando de cada modelo
    en config.yaml (-cmoe -> hybrid, -ngl -> gpu, resto -> cpu).
    """
    global _modes_cache, _modes_cache_time
    now = time.time()
    if _modes_cache and now - _modes_cache_time < 30:
        return _modes_cache
    modes = {}
    try:
        with open(SWAP_CONFIG) as f:
            text = f.read()
    except OSError:
        text = ""
    if text:
        in_models = False
        current = None
        bodies = {}
        for line in text.splitlines():
            if re.match(r"^models:\s*$", line):
                in_models = True
                continue
            if in_models and line and not line.startswith(" "):
                in_models = False
                current = None
                continue
            if not in_models:
                continue
            m = re.match(r'^  "?([^"\s:]+)"?:\s*$', line)
            if m:
                current = m.group(1)
                bodies[current] = []
                continue
            if current is not None:
                bodies[current].append(line)
        for mid, body in bodies.items():
            joined = "\n".join(body)
            if "-cmoe" in joined:
                modes[mid] = "hybrid"
            elif "-ngl" in joined:
                modes[mid] = "gpu"
            else:
                modes[mid] = "cpu"
    _modes_cache = modes
    _modes_cache_time = now
    return modes


# ---------------------------------------------------------------------------
# Monitor: consulta ambas instancias cada 5 segundos
# ---------------------------------------------------------------------------
instance_status = {}
instance_info = {}  # Información adicional (VRAM, etc.)


def fetch_instance(inst):
    """Consultar /models de una instancia y filtrar los alias."""
    headers = {"Authorization": f"Bearer {inst['api_key']}"}
    try:
        r = requests.get(f"{inst['url']}/models", headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            models = data.get("data") or data.get("models") or []
            # Filtrar alias: mostrar solo modelos reales, no sus alias
            models = [
                m for m in models
                if not (isinstance(m.get("meta"), dict)
                        and isinstance(m["meta"].get("llamaswap"), dict)
                        and m["meta"]["llamaswap"].get("type") == "alias")
            ]
            # Obtener información adicional si está disponible
            info = {}
            try:
                info_r = requests.get(
                    f"{inst['url']}/info",
                    headers=headers,
                    timeout=10
                )
                if info_r.status_code == 200:
                    info = info_r.json()
            except:
                pass
            return {
                "online": True,
                "models": models,
                "error": None,
                "info": info
            }
        return {
            "online": False,
            "models": [],
            "error": f"HTTP {r.status_code}",
            "info": {}
        }
    except Exception as e:
        return {
            "online": False,
            "models": [],
            "error": str(e),
            "info": {}
        }


def status_monitor():
    """Monitoreo continuo de instancias."""
    while True:
        for inst in INSTANCES:
            instance_status[inst["id"]] = fetch_instance(inst)
            instance_info[inst["id"]] = instance_status[inst["id"]].get("info", {})
        time.sleep(5)


monitor_thread = threading.Thread(target=status_monitor, daemon=True)
monitor_thread.start()

sampler_thread = threading.Thread(target=_telemetry_sampler_loop, daemon=True)
sampler_thread.start()


# ---------------------------------------------------------------------------
# Rutas API
# ---------------------------------------------------------------------------
@app.route('/api/stats')
def stats():
    """Estado de ambas instancias con sus modelos.

    Además del campo `instances` (contrato v2), incluye los campos del
    contrato del plasmoid: cpu, mem, gpu, system, models y active_model.
    """
    instances = []
    plasmoid_models = []
    preload = get_preload()
    modes = get_model_modes()
    for inst in INSTANCES:
        st = instance_status.get(inst["id"]) or {
            "online": False,
            "models": [],
            "error": "iniciando...",
            "info": {}
        }
        try:
            port = urllib.parse.urlparse(inst["url"]).port or 8086
        except ValueError:
            port = 8086
        for m in st["models"]:
            status_val = (m.get("status") or {}).get("value", "unloaded")
            plasmoid_models.append({
                "id": m.get("id"),
                "name": m.get("name") or m.get("id"),
                "instance": inst["id"],
                "active": status_val == "loaded",
                "health": {"loaded": "ready", "loading": "loading"}.get(status_val, "offline"),
                "port": port,
                "process": get_pid_stats(_local_llama_server_pid(m.get("id"))),
                "mode": modes.get(m.get("id"), "gpu"),
                "enabled": m.get("id") in preload,
                "context_length": m.get("context_length"),
            })
        instances.append({
            "id": inst["id"],
            "name": inst["name"],
            "url": inst["url"],
            "online": st["online"],
            "error": st["error"],
            "models": st["models"],
            "vram": st["info"].get("total_vram", "12 GiB"),
            "ram": st["info"].get("total_ram", "0"),
            "active_model": (get_active_model(inst["id"]) or {}).get("id"),
        })
    active = get_active_model()
    return jsonify({
        "status": "ok",
        "instances": instances,
        # --- Contrato del plasmoid (Local LLM & System Monitor) ---
        "cpu": get_cpu_usage(),
        "mem": get_mem_info(),
        "gpu": get_gpu_info() or [],
        "system": get_system_telemetry(),
        "models": plasmoid_models,
        "active_model": active.get("id") if active else "",
        "timestamp": time.time(),
    })


@app.route('/api/models')
def models():
    """Lista combinada de modelos de ambas instancias."""
    out = []
    for inst in INSTANCES:
        st = instance_status.get(inst["id"]) or {}
        for m in st.get("models", []):
            m = dict(m)
            m["instance"] = inst["id"]
            m["instance_name"] = inst["name"]
            out.append(m)
    return jsonify({"models": out, "timestamp": time.time()})


@app.route('/api/load', methods=['POST'])
@app.route('/api/pull', methods=['POST'])
def load_model():
    """Cargar un modelo en memoria (alias: /api/pull).

    Desactiva el modelo previamente activo de la misma instancia
    (exclusividad por instancia: cada instancia puede tener un modelo
    encendido a la vez).
    """
    data = request.json or {}
    model_name = data.get('model')
    inst_id = data.get('instance')

    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    if not inst_id:
        return jsonify({"error": "Instancia no especificada"}), 400

    inst = get_instance(inst_id)
    if not inst:
        return jsonify({"error": f"Instancia desconocida: {inst_id}"}), 400

    # Buscar el modelo en la instancia
    models_list = instance_status.get(inst_id, {}).get("models", [])
    if not any(m.get("id") == model_name for m in models_list):
        return jsonify({"error": f"Modelo no encontrado: {model_name}"}), 404

    ok, msg = _load_model(inst, model_name)
    if ok:
        return jsonify({
            "status": "loaded",
            "message": msg,
            "instance": inst_id,
        })
    return jsonify({"error": msg, "instance": inst_id}), 500


def _load_model(inst, model_name, exclusive=True):
    """Cargar modelo en memoria. Devuelve (ok, mensaje).

    Con exclusive=True desactiva antes el modelo activo de ESA MISMA
    instancia: cada instancia (nobara, cachy) puede tener su propio
    modelo encendido a la vez, pero solo uno por instancia.
    """
    if exclusive:
        active = get_active_model(inst["id"])
        if active and active.get("id") != model_name:
            ok, _ = _unload_model(inst, active.get("id"))
            if not ok:
                print(f"Warning: No se pudo desactivar modelo activo: {active.get('id')}")
    try:
        # Intentar cargar con una petición mínima
        r = requests.post(
            f"{inst['url']}/v1/chat/completions",
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": "."}],
                "max_tokens": 1,
                "stream": False,
            },
            headers={"Authorization": f"Bearer {inst['api_key']}"},
            timeout=180,
        )
        if r.status_code == 200:
            # Refrescar el estado de la instancia para que la UI se
            # actualice al instante (sin esperar al monitor de 5 s).
            instance_status[inst["id"]] = fetch_instance(inst)
            return True, f"{model_name} cargado en {inst['name']}"
        # Si falla, intentar con el endpoint específico de llama-swap
        try:
            r2 = requests.post(
                f"{inst['url']}/api/models/load/{model_name}",
                headers={"Authorization": f"Bearer {inst['api_key']}"},
                timeout=180,
            )
            if r2.status_code in (200, 204):
                instance_status[inst["id"]] = fetch_instance(inst)
                return True, f"{model_name} cargado en {inst['name']} (via llama-swap)"
        except Exception:
            pass
        return False, f"HTTP {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return False, str(e)


@app.route('/api/unload', methods=['POST'])
@app.route('/api/delete', methods=['POST'])
def unload_model():
    """Descargar modelo de memoria (alias: /api/delete).

    Esta función mata todos los procesos relacionados con el modelo.
    """
    data = request.json or {}
    model_name = data.get('model')
    inst_id = data.get('instance')

    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    if not inst_id:
        return jsonify({"error": "Instancia no especificada"}), 400

    inst = get_instance(inst_id)
    if not inst:
        return jsonify({"error": f"Instancia desconocida: {inst_id}"}), 400

    # Verificar que el modelo existe
    models_list = instance_status.get(inst_id, {}).get("models", [])
    if not any(m.get("id") == model_name for m in models_list):
        return jsonify({"error": f"Modelo no encontrado: {model_name}"}), 404

    ok, msg = _unload_model(inst, model_name)
    if ok:
        return jsonify({
            "status": "unloaded",
            "message": msg,
            "instance": inst_id,
        })
    return jsonify({"error": msg, "instance": inst_id}), 500


def _unload_model(inst, model_name):
    """Descargar modelo de memoria (mata su proceso llama-server).

    Devuelve (ok, mensaje).
    """
    try:
        r = requests.post(
            f"{inst['url']}/api/models/unload/{model_name}",
            headers={"Authorization": f"Bearer {inst['api_key']}"},
            timeout=30,
        )
        if r.status_code in (200, 204):
            # Refrescar el estado de la instancia para que la UI se
            # actualice al instante (sin esperar al monitor de 5 s).
            instance_status[inst["id"]] = fetch_instance(inst)
            return True, f"{model_name} descargado de memoria ({inst['name']})"
        return False, f"HTTP {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return False, str(e)


@app.route('/api/chat', methods=['POST'])
def chat():
    """Chat contra la instancia indicada (formato OpenAI).
    
    Si el modelo no está cargado, llama-swap lo cargará automáticamente.
    """
    data = request.json or {}
    model_name = data.get('model')
    prompt = data.get('prompt', '')
    inst_id = data.get('instance')
    
    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    if not inst_id:
        return jsonify({"error": "Instancia no especificada"}), 400
    if not prompt:
        return jsonify({"error": "Prompt vacío"}), 400
    
    inst = get_instance(inst_id)
    if not inst:
        return jsonify({"error": f"Instancia desconocida: {inst_id}"}), 400
    
    try:
        r = requests.post(
            f"{inst['url']}/v1/chat/completions",
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            },
            headers={"Authorization": f"Bearer {inst['api_key']}"},
            timeout=300
        )
        
        if r.status_code == 200:
            resp = r.json()
            try:
                content = resp["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError):
                content = r.text
            return jsonify({"response": content, "instance": inst_id})
        return jsonify({"error": f"HTTP {r.status_code}: {r.text[:200]}"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/info')
def info_api():
    """Información del servidor."""
    return jsonify({
        "server": "Ollama Dashboard v2",
        "version": "2.1.0",
        "instances": [{"id": i["id"], "name": i["name"], "url": i["url"]} for i in INSTANCES],
        "status": "online",
    })


@app.route('/api/active')
def active_model():
    """Obtener el modelo activo.

    Devuelve el primero encontrado (contrato histórico) y además el
    mapa por instancia en `active_models` (contrato v2: cada instancia
    puede tener su propio modelo activo).
    """
    active = get_active_model()
    active_models = {
        inst["id"]: (get_active_model(inst["id"]) or {}).get("id")
        for inst in INSTANCES
    }
    return jsonify({
        "model": active.get("id") if active else None,
        "instance": active.get("instance") if active else None,
        "loaded": active is not None,
        "active_models": active_models,
    })


def get_active_model(inst_id=None):
    """Obtener el modelo activo de una instancia (o el primero que haya).

    Con inst_id devuelve el modelo cargado de esa instancia concreta;
    sin inst_id devuelve el primero encontrado (compatibilidad con el
    contrato del plasmoid, que espera un único active_model).
    """
    instances = [get_instance(inst_id)] if inst_id else INSTANCES
    for inst in instances:
        if not inst:
            continue
        models = instance_status.get(inst["id"], {}).get("models", [])
        for m in models:
            if m.get("status") and m["status"].get("value") == "loaded":
                return {
                    "id": m.get("id"),
                    "instance": inst["id"],
                    "name": m.get("name"),
                }
    return None


@app.route('/api/model/<model_id>/<action>', methods=['POST'])
def model_action(model_id, action):
    """Acciones del contrato del plasmoid.

    - start:   cargar el modelo (activación exclusiva).
    - stop:    descargar el modelo (mata su proceso).
    - restart: descargar y volver a cargar.
    - enable:  añadir el modelo al preload de llama-swap.
    - disable: quitar el modelo del preload.

    Devuelve {ok, msg} en todos los casos.
    """
    if action in ("enable", "disable"):
        preload = get_preload()
        if action == "enable":
            if model_id not in preload:
                preload.append(model_id)
        else:
            preload = [m for m in preload if m != model_id]
        ok, err = set_preload(preload)
        if ok:
            msg = f"{model_id}: precarga activada" if action == "enable" \
                else f"{model_id}: precarga desactivada"
        else:
            msg = err or "error al reescribir la config"
        return jsonify({"ok": ok, "msg": msg})

    inst = _find_model_instance(model_id)
    if not inst:
        return jsonify({"ok": False, "msg": f"Modelo no encontrado: {model_id}"}), 404

    if action == "start":
        ok, msg = _load_model(inst, model_id)
    elif action == "stop":
        ok, msg = _unload_model(inst, model_id)
    elif action == "restart":
        _unload_model(inst, model_id)
        ok, msg = _load_model(inst, model_id)
    else:
        return jsonify({"ok": False, "msg": f"Acción desconocida: {action}"}), 400

    return jsonify({"ok": ok, "msg": msg})


# ---------------------------------------------------------------------------
# Rutas estáticas
# ---------------------------------------------------------------------------
@app.route('/')
def index():
    return send_from_directory('.', 'index_v2.html')


@app.route('/<path:path>')
def static_files(path):
    if path.startswith('api/'):
        return jsonify({"error": "API routes handled separately"}), 404
    return send_from_directory('.', path)


if __name__ == '__main__':
    print("=" * 60)
    print("Starting Ollama Dashboard v2 (llama-swap)")
    print("=" * 60)
    for inst in INSTANCES:
        print(f"  - {inst['id']}: {inst['name']}")
        print(f"    URL: {inst['url']}")
    print("=" * 60)
    print("Funcionalidades:")
    print("  ✓ Activación exclusiva de modelos por instancia")
    print("  ✓ Matado de procesos al desactivar")
    print("  ✓ Chat integrado")
    print("=" * 60)
    app.run(host='0.0.0.0', port=PORT, debug=False)
