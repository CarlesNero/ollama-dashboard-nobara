#!/usr/bin/env python3
"""
Dashboard multi-instancia para llama-swap.

Gestiona dos instancias:
  - nobara: llama-swap local de Nobara (192.168.1.243:8086)
  - cachy:  llama-swap remoto de CachyOS (192.168.1.244:8086)

Se ejecuta en Nobara y se publica en Dokploy (ollama.csanchezm.es).
"""

import os
import time
import threading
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
        "url": os.environ.get("OLLAMA_BASE_URL") or os.environ.get("LLAMA_SWAP_URL") or "http://127.0.0.1:8086",
        "api_key": os.environ.get(
            "LLAMA_SWAP_API_KEY",
            "e3e3235f12fe72706ef73445a1effeb5c266257bf2f982bf6a94d75f7c7a66f4"),
    },
    {
        "id": "cachy",
        "name": "CachyOS (.244)",
        "url": os.environ.get("OLLAMA_REMOTE_URL", "http://192.168.1.244:8086"),
        "api_key": os.environ.get(
            "OLLAMA_REMOTE_API_KEY",
            "sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"),
    },
]


def get_instance(inst_id):
    for inst in INSTANCES:
        if inst["id"] == inst_id:
            return inst
    return None


# ---------------------------------------------------------------------------
# Monitor: consulta ambas instancias cada 5 segundos
# ---------------------------------------------------------------------------
instance_status = {}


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
            return {"online": True, "models": models, "error": None}
        return {"online": False, "models": [], "error": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"online": False, "models": [], "error": str(e)}


def status_monitor():
    while True:
        for inst in INSTANCES:
            instance_status[inst["id"]] = fetch_instance(inst)
        time.sleep(5)


monitor_thread = threading.Thread(target=status_monitor, daemon=True)
monitor_thread.start()


# ---------------------------------------------------------------------------
# Rutas API (deben ir antes que las rutas estáticas)
# ---------------------------------------------------------------------------
@app.route('/api/stats')
def stats():
    """Estado de ambas instancias con sus modelos."""
    instances = []
    for inst in INSTANCES:
        st = instance_status.get(inst["id"]) or {
            "online": False, "models": [], "error": "iniciando..."}
        instances.append({
            "id": inst["id"],
            "name": inst["name"],
            "url": inst["url"],
            "online": st["online"],
            "error": st["error"],
            "models": st["models"],
        })
    return jsonify({"status": "ok", "instances": instances, "timestamp": time.time()})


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


@app.route('/api/pull', methods=['POST'])
def pull_model():
    """Pulsar (cargar) un modelo.

    llama-swap no tiene endpoint /pull: carga los modelos bajo demanda,
    así que se fuerza la carga con una petición mínima de chat.
    """
    data = request.json or {}
    model_name = data.get('model')
    inst = get_instance(data.get('instance', 'nobara'))

    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    if not inst:
        return jsonify({"error": f"Instancia desconocida: {data.get('instance')}"}), 400

    try:
        r = requests.post(
            f"{inst['url']}/v1/chat/completions",
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": "."}],
                "max_tokens": 1,
                "stream": False,
            },
            headers={"Authorization": f"Bearer {inst['api_key']}"},
            timeout=180)

        if r.status_code == 200:
            return jsonify({
                "status": "loaded",
                "message": f"{model_name} cargado en {inst['name']}",
                "instance": inst["id"],
            })
        return jsonify({"error": f"HTTP {r.status_code}: {r.text[:200]}"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/delete', methods=['POST'])
def delete_model():
    """Eliminar = descargar de memoria (unload)."""
    data = request.json or {}
    model_name = data.get('model')
    inst = get_instance(data.get('instance', 'nobara'))

    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    if not inst:
        return jsonify({"error": f"Instancia desconocida: {data.get('instance')}"}), 400

    try:
        r = requests.post(
            f"{inst['url']}/api/models/unload/{model_name}",
            headers={"Authorization": f"Bearer {inst['api_key']}"},
            timeout=30)

        if r.status_code in (200, 204):
            return jsonify({
                "status": "unloaded",
                "message": f"{model_name} descargado de memoria ({inst['name']})",
                "instance": inst["id"],
            })
        return jsonify({"error": f"HTTP {r.status_code}: {r.text[:200]}"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/chat', methods=['POST'])
def chat():
    """Chat contra la instancia indicada (formato OpenAI)."""
    data = request.json or {}
    model_name = data.get('model')
    prompt = data.get('prompt', '')
    inst = get_instance(data.get('instance', 'nobara'))

    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    if not inst:
        return jsonify({"error": f"Instancia desconocida: {data.get('instance')}"}), 400

    try:
        r = requests.post(
            f"{inst['url']}/v1/chat/completions",
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            },
            headers={"Authorization": f"Bearer {inst['api_key']}"},
            timeout=300)

        if r.status_code == 200:
            resp = r.json()
            try:
                content = resp["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError):
                content = r.text
            return jsonify({"response": content, "instance": inst["id"]})
        return jsonify({"error": f"HTTP {r.status_code}: {r.text[:200]}"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/info')
def info_api():
    """Información del servidor."""
    return jsonify({
        "server": "Ollama Dashboard",
        "version": "2.0.0",
        "instances": [{"id": i["id"], "name": i["name"], "url": i["url"]} for i in INSTANCES],
        "status": "online",
    })


# ---------------------------------------------------------------------------
# Rutas estáticas (después de las rutas API)
# ---------------------------------------------------------------------------
@app.route('/')
def index():
    return send_from_directory('.', 'index_nobara.html')


@app.route('/<path:path>')
def static_files(path):
    if path.startswith('api/'):
        return jsonify({"error": "API routes handled separately"}), 404
    return send_from_directory('.', path)


if __name__ == '__main__':
    print("Starting Ollama Dashboard (multi-instancia)...")
    for inst in INSTANCES:
        print(f"  - {inst['id']}: {inst['url']}")
    app.run(host='0.0.0.0', port=PORT, debug=False)