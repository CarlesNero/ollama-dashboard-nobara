#!/usr/bin/env python3
"""Multi-instance LLM Dashboard (llama.cpp + llama-swap) — gestiona hasta 2 instancias.

Soporta:
  - Instancia LOCAL (192.168.1.244): llama-swap con RX 6700 XT 12GB
  - Instancia NOBARA (192.168.1.243): llama-server directo con RTX 2060 Mobile 6GB

API:
  GET  /                         -> dashboard HTML
  GET  /api/stats                -> estado de ambas instancias
  GET  /api/instance/<id>/stats -> detalles de un modelo de una instancia concreta
  POST /api/instance/<id>/<action> -> acciones sobre modelos
  POST /api/instance/<id>/service/<action> -> acciones sobre el servicio de la instancia
"""

import collections
import http.server
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# --- CONFIGURACIÓN DE INSTANCIAS ---
INSTANCES = [
    {
        "id": "local",
        "name": "Local (RX 6700 XT 12GB)",
        "ip": "192.168.1.244",
        "port": 8086,
        "type": "llama-swap",
        "unit": "llama-swap.service",
        "key_file": "~/.config/llama-swap/api-key",
        "models_file": "~/.config/llama-swap/config.yaml",
    },
    {
        "id": "nobara",
        "name": "Nobara (RTX 2060 6GB)",
        "ip": "192.168.1.243",
        "port": 18100,
        "type": "llama-server",
        "unit": None,
        "key_file": None,
        "models_file": None,
    },
]

# --- MODELOS LOCAL (llama-swap) ---
MODELS_LOCAL = [
    {
        "id": "qwen3.5-9b",
        "aliases": ["qwen3.5-9b", "qwen3.5", "qwen35"],
        "name": "Qwen3.5-9B (Q4_K_M)",
        "mode": "100% VRAM · 64K · ~60 tok/s · por defecto",
        "gguf_size_gb": 5.7,
        "context_length": 65536,
    },
    {
        "id": "qwen3-14b",
        "aliases": ["qwen3-14b", "qwen3"],
        "name": "Qwen3-14B (Q4_K_M)",
        "mode": "100% VRAM · 64K yarn · ~39 tok/s",
        "gguf_size_gb": 8.4,
        "context_length": 65536,
    },
    {
        "id": "qwen4-35b-a3b",
        "aliases": ["qwen4-35b-a3b", "qwen4", "qwen4-uncensored-64k", "qwen4-uncensored-64k:latest"],
        "name": "Qwen4-35B-A3B MoE (Q4_K_M)",
        "mode": "MoE RAM + caché VRAM · 64K · ~25 tok/s",
        "gguf_size_gb": 33.5,
        "context_length": 65536,
    },
]

# --- MODELOS NOBARA (llama-server directo) ---
MODELS_NOBARA = [
    {
        "id": "qwen3.5-4b",
        "aliases": ["qwen3.5-4b", "qwen3.5-4b-q6k", "qwen3.5-4b-q6_k", "qwen35-4b"],
        "name": "Qwen3.5-4B (Q6_K)",
        "mode": "100% VRAM · 64K · ~95 tok/s · rápido",
        "gguf_size_gb": 5.5,
        "context_length": 65536,
        "description": "Kanban y acciones simples",
    },
]

# --- CONSTANTES GLOBALES ---
PORT = 8091
HOST_IP = "192.168.1.244"

# Cache de estados
_instance_states = {}
_state_lock = threading.Lock()

# --- FUNCIONES DE UTILIDAD ---


def _expand_home(path):
    """Expande ~ a la ruta completa del usuario."""
    if path.startswith("~"):
        return os.path.expanduser(path)
    return path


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


def _find_model(identifier, models):
    """Busca un modelo por ID o alias."""
    key = urllib.parse.unquote(identifier or "").strip().lower()
    for m in models:
        if key == m["id"].lower() or key in [a.lower() for a in m.get("aliases", [])]:
            return m
    return None


def _default_model(models):
    """Devuelve el modelo por defecto (el primero con default=True o el primero)."""
    for m in models:
        if m.get("default"):
            return m
    return models[0] if models else None


def _get_instance_config(instance_id):
    """Obtiene la configuración de una instancia."""
    for inst in INSTANCES:
        if inst["id"] == instance_id:
            return inst
    return None


def _get_models_for_instance(instance_id):
    """Obtiene la lista de modelos para una instancia."""
    inst = _get_instance_config(instance_id)
    if inst["type"] == "llama-swap":
        return MODELS_LOCAL
    elif inst["type"] == "llama-server":
        return MODELS_NOBARA
    return []


# --- ESTADO DE INSTANCIAS ---


def get_instance_state(instance_id):
    """Devuelve (active_state, enabled_state, main_pid) para llama-swap."""
    inst = _get_instance_config(instance_id)
    if inst["type"] != "llama-swap" or not inst.get("unit"):
        # Para llama-server directo, asumimos que está activo si el puerto responde
        try:
            socket = urllib.request.urlopen(f"http://{inst['ip']}:{inst['port']}", timeout=2)
            return "active", "active", 0
        except Exception:
            return "inactive", "inactive", 0

    try:
        r = _systemctl_user(
            "show", inst["unit"], "-p", "ActiveState", "-p", "UnitFileState", "-p", "MainPID",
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


def get_llama_server_pid(ip, port):
    """Encuentra el PID de llama-server que está escuchando en un puerto."""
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


def get_running_models(instance_id):
    """Obtiene los modelos que están corriendo en una instancia."""
    inst = _get_instance_config(instance_id)
    if inst["type"] == "llama-swap":
        code, data = _instance_request(
            inst["id"], f"/running", "GET", timeout=2
        )
        if code != 200:
            return {}
        out = {}
        for r in data.get("running", []):
            m = re.search(r"--port\s+(\d+)", r.get("cmd", ""))
            out[r.get("model")] = {
                "state": r.get("state", "unknown"),
                "port": int(m.group(1)) if m else None,
                "cmd": r.get("cmd", ""),
            }
        return out
    elif inst["type"] == "llama-server":
        # Para llama-server directo, intentamos detectar modelos por PID
        pid = get_llama_server_pid(inst["ip"], inst["port"])
        if pid:
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    cmdline = f.read().decode(errors="replace")
                # Buscar -m para obtener el modelo
                match = re.search(r'-m\s+([^\s]+)', cmdline)
                if match:
                    model_path = match.group(1)
                    model_name = os.path.basename(model_path)
                    return {model_name: {"state": "running", "port": inst["port"], "cmd": cmdline}}
            except Exception:
                pass
        return {}
    return {}


def _instance_request(instance_id, path, method="GET", timeout=3, auth_key=None):
    """Realiza una solicitud a una instancia específica."""
    inst = _get_instance_config(instance_id)
    url = f"http://{inst['ip']}:{inst['port']}{path}"
    req = urllib.request.Request(url, method=method)
    headers = {}
    if auth_key:
        headers["Authorization"] = f"Bearer {auth_key}"
    try:
        with urllib.request.urlopen(req, timeout=timeout, headers=headers) as resp:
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


def get_preloaded_models(instance_id):
    """Obtiene los modelos precargados en llama-swap."""
    inst = _get_instance_config(instance_id)
    if inst["type"] != "llama-swap" or not inst.get("models_file"):
        return []
    try:
        models_file = _expand_home(inst["models_file"])
        with open(models_file) as f:
            text = f.read()
    except OSError:
        return []
    PRELOAD_BEGIN = "# BEGIN preload (managed by ollama-dashboard)"
    PRELOAD_END = "# END preload"
    m = re.search(re.escape(PRELOAD_BEGIN) + r"(.*?)" + re.escape(PRELOAD_END), text, re.S)
    if not m:
        return []
    return re.findall(r'^\s*-\s*"?([^"\n]+?)"?\s*$', m.group(1), re.M)


# --- TELEMETRÍA DEL SISTEMA ---


def _read_hwmon_sensors():
    """Lee temperaturas de CPU, GPU y disco."""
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


def get_system_telemetry():
    sensors = _read_hwmon_sensors()
    return {
        "uptime": _get_uptime_str(),
        "cpu_temp": sensors["cpu_temp"],
        "gpu_temp": sensors["gpu_temp"],
        "gpu_power_w": sensors["gpu_power_w"],
        "disk": _get_disk_info(sensors["disk_temp"]),
    }


# --- ACCIONES ---


def do_model_action(instance_id, action, model_name):
    """Ejecuta una acción sobre un modelo en una instancia específica."""
    inst = _get_instance_config(instance_id)
    if not inst:
        return {"ok": False, "msg": f"Instancia desconocida: {instance_id}"}

    models = _get_models_for_instance(instance_id)
    cfg = _find_model(model_name, models)
    if not cfg:
        return {"ok": False, "msg": f"Modelo desconocido en {inst['name']}: {model_name}"}

    mid = cfg["id"]

    if action in ("start", "load"):
        if inst["type"] == "llama-swap":
            # Para llama-swap, solo podemos pedir que cargue el modelo
            # La carga real la hace llama-swap
            key_file = _expand_home(inst.get("key_file", ""))
            auth_key = ""
            if key_file and os.path.exists(key_file):
                with open(key_file) as f:
                    auth_key = f.read().strip()

            code, data = _instance_request(
                instance_id, f"/upstream/{urllib.parse.quote(mid)}/health", "GET", timeout=600, auth_key=auth_key
            )
            return {"ok": True, "msg": f"Cargando {cfg['name']} en {inst['name']}"}
        elif inst["type"] == "llama-server":
            # Para llama-server directo, no hay acciones de carga/descarga
            return {"ok": False, "msg": f"llama-server no soporta acciones de carga/descarga. El modelo está siempre activo."}

    if action in ("stop", "unload"):
        if inst["type"] == "llama-swap":
            key_file = _expand_home(inst.get("key_file", ""))
            auth_key = ""
            if key_file and os.path.exists(key_file):
                with open(key_file) as f:
                    auth_key = f.read().strip()

            code, data = _instance_request(
                instance_id, f"/api/models/unload/{urllib.parse.quote(mid)}", "POST", timeout=30, auth_key=auth_key
            )
            if code != 200:
                return {"ok": False, "msg": f"Error al descargar {mid} en {inst['name']}: HTTP {code} {data}"[:200]}
            return {"ok": True, "msg": f"{cfg['name']} descargado de {inst['name']}"}
        elif inst["type"] == "llama-server":
            return {"ok": False, "msg": f"llama-server no soporta unload. Para parar, reinicia llama-server."}

    if action == "restart":
        if inst["type"] == "llama-swap":
            key_file = _expand_home(inst.get("key_file", ""))
            auth_key = ""
            if key_file and os.path.exists(key_file):
                with open(key_file) as f:
                    auth_key = f.read().strip()

            # Primero unload, luego load
            code, _ = _instance_request(
                instance_id, f"/api/models/unload/{urllib.parse.quote(mid)}", "POST", timeout=30, auth_key=auth_key
            )
            code, data = _instance_request(
                instance_id, f"/upstream/{urllib.parse.quote(mid)}/health", "GET", timeout=600, auth_key=auth_key
            )
            return {"ok": True, "msg": f"Recargando {cfg['name']} en {inst['name']}"}
        elif inst["type"] == "llama-server":
            return {"ok": False, "msg": f"llama-server no soporta restart de modelos individuales."}

    if action == "enable":
        if inst["type"] != "llama-swap":
            return {"ok": False, "msg": f"enable solo disponible para llama-swap"}
        # Habilitar preload
        models_file = _expand_home(inst.get("models_file", ""))
        try:
            with open(models_file) as f:
                text = f.read()
            PRELOAD_BEGIN = "# BEGIN preload (managed by ollama-dashboard)"
            PRELOAD_END = "# END preload"
            block = re.compile(r"\n*" + re.escape(PRELOAD_BEGIN) + r".*?" + re.escape(PRELOAD_END) + r"\n?", re.S)
            text = block.sub("\n", text).rstrip("\n") + "\n"
            items = "".join(f'      - "{m}"\n' for m in [mid])
            text += f"\n{PRELOAD_BEGIN}\nhooks:\n  on_startup:\n    preload:\n{items}{PRELOAD_END}\n"
            tmp = models_file + ".tmp"
            with open(tmp, "w") as f:
                f.write(text)
            os.chmod(tmp, 0o600)
            # Validar con llama-swap
            SWAP_BIN = _expand_home("~/.local/share/llama-swap/llama-swap")
            env = os.environ.copy()
            key_file = _expand_home(inst.get("key_file", ""))
            env["LLAMA_SWAP_API_KEY"] = ""
            if key_file and os.path.exists(key_file):
                with open(key_file) as f:
                    env["LLAMA_SWAP_API_KEY"] = f.read().strip()
            r = subprocess.run([SWAP_BIN, "-validate", "-config", tmp],
                               capture_output=True, text=True, timeout=15, env=env)
            if r.returncode != 0:
                os.remove(tmp)
                return {"ok": False, "msg": f"Config de llama-swap no válida: {(r.stderr or r.stdout).strip()}"}
            shutil.copy2(models_file, models_file + ".bak-dashboard")
            os.replace(tmp, models_file)
            return {"ok": True, "msg": f"{cfg['name']} se precargará al arrancar llama-swap en {inst['name']}"}
        except Exception as e:
            return {"ok": False, "msg": f"Error: {str(e)}"}

    if action == "disable":
        if inst["type"] != "llama-swap":
            return {"ok": False, "msg": f"disable solo disponible para llama-swap"}
        models_file = _expand_home(inst.get("models_file", ""))
        try:
            with open(models_file) as f:
                text = f.read()
            PRELOAD_BEGIN = "# BEGIN preload (managed by ollama-dashboard)"
            PRELOAD_END = "# END preload"
            block = re.compile(r"\n*" + re.escape(PRELOAD_BEGIN) + r".*?" + re.escape(PRELOAD_END) + r"\n?", re.S)
            text = block.sub("\n", text).rstrip("\n") + "\n"
            tmp = models_file + ".tmp"
            with open(tmp, "w") as f:
                f.write(text)
            # Validar
            SWAP_BIN = _expand_home("~/.local/share/llama-swap/llama-swap")
            env = os.environ.copy()
            key_file = _expand_home(inst.get("key_file", ""))
            env["LLAMA_SWAP_API_KEY"] = ""
            if key_file and os.path.exists(key_file):
                with open(key_file) as f:
                    env["LLAMA_SWAP_API_KEY"] = f.read().strip()
            r = subprocess.run([SWAP_BIN, "-validate", "-config", tmp],
                               capture_output=True, text=True, timeout=15, env=env)
            if r.returncode != 0:
                os.remove(tmp)
                return {"ok": False, "msg": f"Config de llama-swap no válida: {(r.stderr or r.stdout).strip()}"}
            shutil.copy2(models_file, models_file + ".bak-dashboard")
            os.replace(tmp, models_file)
            return {"ok": True, "msg": f"Precarga desactivada en {inst['name']}"}
        except Exception as e:
            return {"ok": False, "msg": f"Error: {str(e)}"}

    return {"ok": False, "msg": "Acción desconocida"}


def do_service_action(instance_id, action):
    """Ejecuta una acción sobre el servicio de una instancia."""
    inst = _get_instance_config(instance_id)
    if not inst:
        return {"ok": False, "msg": f"Instancia desconocida: {instance_id}"}

    if action == "start":
        if inst["type"] == "llama-swap":
            r = _systemctl_user("start", inst["unit"], timeout=30)
            if r.returncode != 0:
                return {"ok": False, "msg": f"Error al iniciar llama-swap: {(r.stderr or r.stdout).strip()}"}
            return {"ok": True, "msg": f"llama-swap iniciado en {inst['name']}"}
        elif inst["type"] == "llama-server":
            # Para llama-server, no hay systemctl
            return {"ok": False, "msg": f"llama-server no se gestiona con systemctl. Verifica que esté corriendo en {inst['ip']}:{inst['port']}"}

    if action == "stop":
        if inst["type"] == "llama-swap":
            r = _systemctl_user("stop", inst["unit"], timeout=30)
            if r.returncode != 0:
                return {"ok": False, "msg": f"Error al parar llama-swap: {(r.stderr or r.stdout).strip()}"}
            return {"ok": True, "msg": f"llama-swap parado en {inst['name']}"}
        elif inst["type"] == "llama-server":
            return {"ok": False, "msg": f"llama-server no se gestiona con systemctl. Para pararlo, mata el proceso llama-server."}

    if action == "restart":
        if inst["type"] == "llama-swap":
            r = _systemctl_user("restart", inst["unit"], timeout=60)
            if r.returncode != 0:
                return {"ok": False, "msg": f"Error al reiniciar llama-swap: {(r.stderr or r.stdout).strip()}"}
            return {"ok": True, "msg": f"llama-swap reiniciado en {inst['name']}"}
        elif inst["type"] == "llama-server":
            return {"ok": False, "msg": f"llama-server no se gestiona con systemctl."}

    return {"ok": False, "msg": "Acción desconocida"}


# --- INSPECCIÓN DE MODELOS ---


def inspect_model(instance_id, model_name, running_models):
    """Obtiene información detallada de un modelo."""
    inst = _get_instance_config(instance_id)
    models = _get_models_for_instance(instance_id)
    cfg = _find_model(model_name, models)
    if not cfg:
        return None

    info = running_models.get(model_name) or running_models.get(cfg["id"])
    state = info["state"] if info else "stopped"
    health = {"ready": "ready", "starting": "loading", "stopping": "stopping"}.get(state, "offline")
    pid = get_llama_server_pid(inst["ip"], inst["port"]) if inst["type"] == "llama-server" else 0

    # Para llama-swap, obtenemos el PID del proceso que maneja el modelo
    if inst["type"] == "llama-swap" and info:
        port_match = re.search(r"--port\s+(\d+)", info.get("cmd", ""))
        upstream_port = int(port_match.group(1)) if port_match else None
        pid = get_llama_server_pid(inst["ip"], upstream_port) if upstream_port else 0

    process = None
    if pid:
        try:
            r = subprocess.run(
                ["ps", "-p", str(pid), "-o", "%cpu=,%mem=,rss=,comm="],
                capture_output=True, text=True, timeout=3,
            )
            if r.returncode == 0 and r.stdout.strip():
                parts = r.stdout.strip().split(None, 3)
                process = {
                    "pid": str(pid),
                    "cpu": float(parts[0]),
                    "mem_pct": float(parts[1]),
                    "rss_gb": round(int(parts[2]) / 1024 / 1024, 2),
                    "cmd": parts[3] if len(parts) > 3 else "",
                }
        except Exception:
            pass

    return {
        "id": cfg["id"],
        "name": cfg["name"],
        "served_id": cfg["id"],
        "instance": inst["id"],
        "instance_name": inst["name"],
        "unit": inst.get("unit"),
        "port": inst["port"],
        "endpoint": f"http://{inst['ip']}:{inst['port']}/v1",
        "mode": cfg["mode"],
        "description": cfg.get("description", ""),
        "active": state in ("ready", "starting", "running"),
        "unit_state": state,
        "health": health,
        "size": int(cfg["gguf_size_gb"] * 1024**3),
        "context_length": cfg["context_length"],
        "process": process,
    }


# --- SERVIDOR HTTP ---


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
            # Obtener estado de ambas instancias
            instance_states = {}
            running_all = {}
            for inst in INSTANCES:
                iid = inst["id"]
                state = get_instance_state(iid)
                instance_states[iid] = state
                running_all.update(get_running_models(iid))

            models_all = []
            for inst in INSTANCES:
                iid = inst["id"]
                running = get_running_models(iid)
                models = _get_models_for_instance(iid)
                for cfg in models:
                    model_info = inspect_model(iid, cfg["id"], running)
                    if model_info:
                        models_all.append(model_info)

            system = get_system_telemetry()
            stats = {
                "runtime": "llama.cpp + llama-swap",
                "instances": {
                    iid: {
                        "state": state[0],
                        "enabled": state[1],
                        "pid": state[2],
                        "type": inst["type"],
                        "ip": inst["ip"],
                        "port": inst["port"],
                    }
                    for iid, state in instance_states.items()
                    for inst in INSTANCES
                    if inst["id"] == iid
                },
                "running_models": running_all,
                "models": models_all,
                "system": system,
            }
            self.send_json(stats)
        elif self.path.startswith("/api/instance/") and self.path.endswith("/stats"):
            # /api/instance/<id>/stats
            parts = self.path.strip("/").split("/")
            if len(parts) >= 3:
                instance_id = parts[1]
                self.send_json({"ok": True, "instance_state": instance_states.get(instance_id, "unknown")})
            else:
                self.send_error(404)
        elif self.path.startswith("/api/model/") and self.path.endswith("/stats"):
            # /api/model/<instance>/<model>/stats
            parts = self.path.strip("/").split("/")
            if len(parts) >= 4:
                instance_id = parts[1]
                model_name = parts[2]
                running = get_running_models(instance_id)
                model_info = inspect_model(instance_id, model_name, running)
                if model_info:
                    pid = model_info.get("process", {}).get("pid") if model_info.get("process") else 0
                    if pid:
                        try:
                            r = subprocess.run(
                                ["ps", "-p", str(pid), "-o", "%cpu=,%mem=,rss=,comm="],
                                capture_output=True, text=True, timeout=3,
                            )
                            if r.returncode == 0 and r.stdout.strip():
                                parts_ps = r.stdout.strip().split(None, 3)
                                model_info["process"] = {
                                    "pid": str(pid),
                                    "cpu": float(parts_ps[0]),
                                    "mem_pct": float(parts_ps[1]),
                                    "rss_gb": round(int(parts_ps[2]) / 1024 / 1024, 2),
                                    "cmd": parts_ps[3] if len(parts_ps) > 3 else "",
                                }
                        except Exception:
                            pass
                self.send_json({"ok": True, "stats": model_info})
            else:
                self.send_error(404)
        elif self.path.startswith("/api/"):
            # /api/instance/<id>/action o /api/instance/<id>/service/action
            parts = self.path.strip("/").split("/")
            if len(parts) >= 3 and parts[0] == "api":
                if parts[1] == "instance" and len(parts) >= 4:
                    instance_id = parts[2]
                    action = parts[3]
                    if len(parts) == 4:
                        # /api/instance/<id>/start/stop/restart
                        self.send_json(do_service_action(instance_id, action))
                    elif len(parts) == 5:
                        # /api/instance/<id>/model/action
                        model_name = parts[3]
                        self.send_json(do_model_action(instance_id, action, model_name))
                    else:
                        self.send_error(404)
                else:
                    self.send_error(404)
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def do_POST(self):
        parts = self.path.strip("/").split("/")
        if len(parts) >= 3 and parts[0] == "api":
            if parts[1] == "instance" and len(parts) >= 4:
                instance_id = parts[2]
                action = parts[3]
                if len(parts) == 4:
                    # /api/instance/<id>/start/stop/restart
                    self.send_json(do_service_action(instance_id, action))
                elif len(parts) == 5:
                    # /api/instance/<id>/model/action
                    model_name = parts[3]
                    self.send_json(do_model_action(instance_id, action, model_name))
                else:
                    self.send_error(404)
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
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Multi-instance LLM Dashboard en http://0.0.0.0:{PORT}")
    print(f"Instancias disponibles:")
    for inst in INSTANCES:
        print(f"  - {inst['name']}: {inst['ip']}:{inst['port']} ({inst['type']})")
    print(f"Abre http://{HOST_IP}:{PORT} en tu navegador")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAdios")
