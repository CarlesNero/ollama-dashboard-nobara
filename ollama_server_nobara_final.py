#!/usr/bin/env python3
"""
Dashboard para Nobara - gestiona llama-swap local de Nobara.
Se ejecuta en Nobara y se publica en Dokploy.
"""

import os
import json
import time
import requests
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder='.')
CORS(app)

# Configuración de Nobara (lee de variables de entorno para funcionar en contenedor)
LLAMA_SWAP_URL = os.environ.get("OLLAMA_BASE_URL") or os.environ.get("LLAMA_SWAP_URL") or "http://127.0.0.1:8086"
API_KEY = os.environ.get("LLAMA_SWAP_API_KEY", "e3e3235f12fe72706ef73445a1effeb5c266257bf2f982bf6a94d75f7c7a66f4")
PORT = int(os.environ.get("PORT", "8090"))

# Estado
llama_swap_status = None

# Función para obtener estado de llama-swap
def get_llama_swap_status():
    """Obtener estado de llama-swap con múltiples endpoints"""
    try:
        headers = {"Authorization": f"Bearer {API_KEY}"}
        # Probar varios endpoints posibles
        for endpoint in ["/api/tags", "/api/models", "/list", "/v1/list", "/models"]:
            try:
                response = requests.get(f"{LLAMA_SWAP_URL}{endpoint}", headers=headers, timeout=10)
                if response.status_code == 200:
                    data = response.json()
                    # Normalizar formato OpenAI ({"data": [...]}) a {"models": [...]}
                    if isinstance(data, dict) and "data" in data and "models" not in data:
                        data["models"] = data["data"]
                    # Filtrar alias: mostrar solo modelos reales, no sus alias
                    if isinstance(data, dict) and isinstance(data.get("models"), list):
                        data["models"] = [
                            m for m in data["models"]
                            if not (isinstance(m.get("meta"), dict)
                                    and isinstance(m["meta"].get("llamaswap"), dict)
                                    and m["meta"]["llamaswap"].get("type") == "alias")
                        ]
                    return data
            except:
                continue
    except Exception as e:
        print(f"Error obteniendo estado: {e}")
    return None

# Monitoreo
def status_monitor():
    global llama_swap_status
    while True:
        llama_swap_status = get_llama_swap_status()
        time.sleep(5)

monitor_thread = __import__('threading').Thread(target=status_monitor, daemon=True)
monitor_thread.start()

# Rutas API (deben ir antes que las rutas estáticas)
@app.route('/api/stats')
def stats():
    """Obtener estadísticas de llama-swap"""
    if llama_swap_status:
        return jsonify({
            "status": "ok",
            "instance": "Nobara Llama-swap",
            "models": llama_swap_status.get("models", []),
            "timestamp": time.time()
        })
    return jsonify({
        "status": "error",
        "message": "No se pudo conectar con llama-swap",
        "timestamp": time.time()
    })

@app.route('/api/models')
def models():
    """Obtener lista de modelos"""
    if llama_swap_status:
        models_list = llama_swap_status.get("models", [])
        for model in models_list:
            model["instance"] = "Nobara"
        return jsonify({"models": models_list, "timestamp": time.time()})
    return jsonify({"models": [], "timestamp": time.time()})

@app.route('/api/pull', methods=['POST'])
def pull_model():
    """Pulsar modelo"""
    data = request.json
    model_name = data.get('model')
    
    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    
    try:
        headers = {"Authorization": f"Bearer {API_KEY}"}
        
        for endpoint in ["/api/pull", "/pull", "/v1/pull"]:
            response = requests.post(f"{LLAMA_SWAP_URL}{endpoint}",
                                    json={"name": model_name},
                                    headers=headers,
                                    timeout=30)
            
            if response.status_code in [200, 202]:
                return jsonify({
                    "status": "started",
                    "message": f"Pulsando {model_name}",
                    "instance": "Nobara"
                })
        
        return jsonify({"error": "Endpoint no válido"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/delete', methods=['POST'])
def delete_model():
    """Eliminar modelo"""
    data = request.json
    model_name = data.get('model')
    
    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    
    try:
        headers = {"Authorization": f"Bearer {API_KEY}"}
        
        for endpoint in ["/api/delete", "/delete", "/v1/delete"]:
            response = requests.delete(f"{LLAMA_SWAP_URL}{endpoint}",
                                      json={"name": model_name},
                                      headers=headers,
                                      timeout=30)
            
            if response.status_code in [200, 204]:
                return jsonify({
                    "status": "deleted",
                    "message": f"Eliminado {model_name}",
                    "instance": "Nobara"
                })
        
        return jsonify({"error": "Endpoint no válido"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    """Generar chat"""
    data = request.json
    model_name = data.get('model')
    prompt = data.get('prompt', '')
    stream = data.get('stream', False)
    
    if not model_name:
        return jsonify({"error": "Modelo no especificado"}), 400
    
    try:
        headers = {"Authorization": f"Bearer {API_KEY}"}
        
        for endpoint in ["/api/generate", "/generate", "/v1/chat/completions"]:
            response = requests.post(f"{LLAMA_SWAP_URL}{endpoint}",
                                    json={
                                        "model": model_name,
                                        "prompt": prompt,
                                        "stream": stream
                                    },
                                    headers=headers,
                                    timeout=60)
            
            if response.status_code == 200:
                return response
        
        return jsonify({"error": "Endpoint no válido"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/info')
def info_api():
    """Información del servidor"""
    return jsonify({
        "server": "Nobara Ollama Dashboard",
        "version": "1.0.0",
        "instance": "llama-swap",
        "url": LLAMA_SWAP_URL,
        "status": "online"
    })

# Rutas estáticas (después de las rutas API)
@app.route('/')
def index():
    return send_from_directory('.', 'index_nobara.html')

@app.route('/<path:path>')
def static_files(path):
    if path.startswith('api/'):
        return jsonify({"error": "API routes handled separately"}), 404
    return send_from_directory('.', path)

if __name__ == '__main__':
    print(f"Starting Nobara Ollama Dashboard...")
    print(f"Connecting to: {LLAMA_SWAP_URL}")
    print("Press Ctrl+C to stop")
    app.run(host='0.0.0.0', port=PORT, debug=False)
