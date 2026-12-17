#!/usr/bin/env python3
"""
Dashboard unificado para múltiples instancias de modelos.
- Gestiona modelos locales de Nobara (llama-server 18100)
- Gestiona modelos remotos de llama-swap local (192.168.1.244:8086)
- Se ejecuta en Nobara y se publica en Dokploy
"""

import json
import subprocess
import threading
import time
import requests
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder='.')
CORS(app)

# Configuración
LOCAL_LLAMA_SERVER = "http://127.0.0.1:18100"  # Nobara local
REMOTE_LLAMA_SWAP = "http://192.168.1.244:8086"  # Local llama-swap
API_KEY = "sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"

# Estado de las instancias
local_llama_status = None
remote_llama_status = None

# Función para obtener estado de llama-server local (Nobara)
def get_local_llama_status():
    try:
        response = requests.get(f"{LOCAL_LLAMA_SERVER}/api/tags", timeout=5)
        if response.status_code == 200:
            return response.json()
    except:
        pass
    return None

# Función para obtener estado de llama-swap remoto (Nobara)
def get_remote_llama_status():
    try:
        # llama-swap requiere autenticación
        headers = {"Authorization": f"Bearer {API_KEY}"}
        # Probar varios endpoints posibles
        for endpoint in ["/api/tags", "/api/models", "/list", "/v1/list", "/models"]:
            response = requests.get(f"{REMOTE_LLAMA_SWAP}{endpoint}", headers=headers, timeout=5)
            if response.status_code == 200:
                return response.json()
    except:
        pass
    return None

# Función para monitorear estado
def status_monitor():
    global local_llama_status, remote_llama_status
    while True:
        local_llama_status = get_local_llama_status()
        remote_llama_status = get_remote_llama_status()
        time.sleep(5)

# Iniciar monitoreo en hilo
monitor_thread = threading.Thread(target=status_monitor, daemon=True)
monitor_thread.start()

# Lista de instancias
INSTANCES = [
    {
        "name": "Nobara Local",
        "type": "llama-server",
        "url": LOCAL_LLAMA_SERVER,
        "port": 18100,
        "ip": "127.0.0.1"
    },
    {
        "name": "Local Llama-swap",
        "type": "llama-swap",
        "url": REMOTE_LLAMA_SWAP,
        "port": 8086,
        "ip": "192.168.1.244"
    }
]

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/<path:path>')
def static_files(path):
    return send_from_directory('.', path)

@app.route('/api/stats')
def stats():
    """Obtener estadísticas de todas las instancias"""
    stats_data = []
    
    # Estadísticas de Nobara local
    if local_llama_status:
        stats_data.append({
            "instance": "Nobara Local",
            "models": local_llama_status.get("models", [])
        })
    
    # Estadísticas de Local llama-swap
    if remote_llama_status:
        stats_data.append({
            "instance": "Local Llama-swap",
            "models": remote_llama_status.get("models", [])
        })
    
    return jsonify({
        "status": "ok",
        "instances": stats_data,
        "timestamp": time.time()
    })

@app.route('/api/models')
def models():
    """Obtener lista de todos los modelos"""
    all_models = []
    
    for instance in INSTANCES:
        try:
            response = requests.get(f"{instance['url']}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get("models", [])
                for model in models:
                    model["instance"] = instance["name"]
                    model["instance_type"] = instance["type"]
                    model["instance_ip"] = instance["ip"]
                all_models.extend(models)
        except Exception as e:
            print(f"Error obteniendo modelos de {instance['name']}: {e}")
    
    return jsonify({
        "models": all_models,
        "timestamp": time.time()
    })

@app.route('/api/pull', methods=['POST'])
def pull_model():
    """Pulsar modelo desde instancia específica"""
    data = request.json
    model_name = data.get('model')
    instance_name = data.get('instance', 'Nobara Local')
    
    # Buscar instancia
    instance = None
    for inst in INSTANCES:
        if inst["name"] == instance_name:
            instance = inst
            break
    
    if not instance:
        return jsonify({"error": "Instancia no encontrada"}), 404
    
    try:
        # Verificar autenticación
        headers = {}
        if instance["type"] == "llama-swap":
            headers["Authorization"] = f"Bearer {API_KEY}"
        
        # Probar varios endpoints posibles
        for endpoint in ["/api/pull", "/pull", "/v1/pull"]:
            response = requests.post(f"{instance['url']}{endpoint}", 
                                    json={"name": model_name},
                                    headers=headers,
                                    timeout=30)
            
            if response.status_code in [200, 202]:
                return jsonify({
                    "status": "started",
                    "message": f"Pulsando {model_name} en {instance['name']}",
                    "instance": instance["name"]
                })
        
        return jsonify({"error": "No endpoint válido"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/delete', methods=['POST'])
def delete_model():
    """Eliminar modelo de instancia específica"""
    data = request.json
    model_name = data.get('model')
    instance_name = data.get('instance', 'Nobara Local')
    
    instance = None
    for inst in INSTANCES:
        if inst["name"] == instance_name:
            instance = inst
            break
    
    if not instance:
        return jsonify({"error": "Instancia no encontrada"}), 404
    
    try:
        headers = {}
        if instance["type"] == "llama-swap":
            headers["Authorization"] = f"Bearer {API_KEY}"
        
        # Probar varios endpoints posibles
        for endpoint in ["/api/delete", "/delete", "/v1/delete"]:
            response = requests.delete(f"{instance['url']}{endpoint}",
                                      json={"name": model_name},
                                      headers=headers,
                                      timeout=30)
            
            if response.status_code in [200, 204]:
                return jsonify({
                    "status": "deleted",
                    "message": f"Eliminado {model_name} de {instance['name']}",
                    "instance": instance["name"]
                })
        
        return jsonify({"error": "No endpoint válido"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    """Generar chat con modelo específico"""
    data = request.json
    model_name = data.get('model')
    instance_name = data.get('instance', 'Nobara Local')
    prompt = data.get('prompt', '')
    stream = data.get('stream', False)
    
    instance = None
    for inst in INSTANCES:
        if inst["name"] == instance_name:
            instance = inst
            break
    
    if not instance:
        return jsonify({"error": "Instancia no encontrada"}), 404
    
    try:
        headers = {}
        if instance["type"] == "llama-swap":
            headers["Authorization"] = f"Bearer {API_KEY}"
        
        # Probar varios endpoints posibles
        for endpoint in ["/api/generate", "/generate", "/v1/chat/completions"]:
            response = requests.post(f"{instance['url']}{endpoint}",
                                    json={
                                        "model": model_name,
                                        "prompt": prompt,
                                        "stream": stream
                                    },
                                    headers=headers,
                                    timeout=60)
            
            if response.status_code == 200:
                return response
        
        return jsonify({"error": "No endpoint válido"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/info')
def info():
    """Información del servidor"""
    return jsonify({
        "server": "Ollama Unified Dashboard",
        "version": "1.0.0",
        "instances": [
            {
                "name": inst["name"],
                "type": inst["type"],
                "url": inst["url"],
                "ip": inst["ip"],
                "port": inst["port"],
                "status": "online"
            }
            for inst in INSTANCES
        ],
        "api_key_configured": True
    })

if __name__ == '__main__':
    print(f"Starting Unified Ollama Dashboard...")
    print(f"Local Nobara: {LOCAL_LLAMA_SERVER}")
    print(f"Remote Llama-swap: {REMOTE_LLAMA_SWAP}")
    print("Press Ctrl+C to stop")
    app.run(host='0.0.0.0', port=8090, debug=False)
