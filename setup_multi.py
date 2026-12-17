#!/usr/bin/env python3
"""Script para configurar el dashboard multi-instancia."""

import os
import subprocess
import sys

API_KEY = "sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"
MULTI_SERVER = "/home/carles/ollama-dashboard/ollama_server_multi.py"
MULTI_DASHBOARD = "/home/carles/ollama-dashboard/ollama_dashboard_multi.html"
PORT = 8091

def check_permissions():
    """Verifica permisos para ejecutar el servidor."""
    print("Verificando permisos...")
    
    # Verificar si podemos ejecutar el script
    if not os.path.exists(MULTI_SERVER):
        print(f"❌ Error: No se encuentra el servidor multi-instancia en {MULTI_SERVER}")
        return False
    
    if not os.path.exists(MULTI_DASHBOARD):
        print(f"❌ Error: No se encuentra el dashboard en {MULTI_DASHBOARD}")
        return False
    
    print("✅ Archivos encontrados")
    return True

def check_services():
    """Verifica si los servicios están disponibles."""
    print("\nVerificando servicios...")
    
    # Verificar llama-swap local
    result = subprocess.run(
        ["systemctl", "--user", "is-active", "llama-swap.service"],
        capture_output=True, text=True, timeout=5
    )
    llama_swap_status = result.stdout.strip().lower() if result.returncode == 0 else "unknown"
    print(f"  - llama-swap.local: {llama_swap_status}")
    
    # Verificar llama-server en Nobara
    result = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://192.168.1.243:18100"],
        capture_output=True, text=True, timeout=5
    )
    if result.returncode == 0:
        nobara_status = "active" if result.stdout.strip() == "200" else "unknown"
    else:
        nobara_status = "unknown"
    print(f"  - llama-server.nobara: {nobara_status}")
    
    return True

def setup_api_key():
    """Configura o verifica la API key."""
    print("\nConfigurando API Key...")
    
    key_file = os.path.expanduser("~/.config/llama-swap/api-key")
    
    if os.path.exists(key_file):
        with open(key_file, 'r') as f:
            existing_key = f.read().strip()
        print(f"  ✅ API Key encontrada: {existing_key[:10]}...")
        return existing_key
    else:
        print(f"  ⚠️  API Key no encontrada en {key_file}")
        print(f"  Creando nueva API Key...")
        new_key = API_KEY
        with open(key_file, 'w') as f:
            f.write(new_key)
        os.chmod(key_file, 0o600)
        print(f"  ✅ Nueva API Key creada: {new_key[:10]}...")
        return new_key

def start_server():
    """Inicia el servidor multi-instancia."""
    print(f"\n🚀 Iniciando servidor multi-instancia en el puerto {PORT}...")
    
    # Intentar iniciar el servidor
    try:
        # Primero verificamos si ya hay un proceso en el puerto
        result = subprocess.run(
            ["ss", "-tlnp", f":{PORT}"],
            capture_output=True, text=True, timeout=3
        )
        
        if result.returncode == 0 and "LISTEN" in result.stdout:
            print(f"  ⚠️  El puerto {PORT} ya está en uso")
            print(f"  Procesos usando el puerto:")
            print(result.stdout)
            return False
        
        # Iniciar el servidor en segundo plano
        print(f"  Iniciando: python3 {MULTI_SERVER}")
        result = subprocess.run(
            ["python3", MULTI_SERVER],
            capture_output=True, text=True, timeout=30
        )
        
        if result.returncode == 0:
            print(f"  ✅ Servidor iniciado correctamente")
            print(f"  🌐 Dashboard: http://localhost:{PORT}")
            print(f"  🌐 Dashboard (DNS): http://llm.csanchezm.es:{PORT}")
            return True
        else:
            print(f"  ❌ Error al iniciar: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"  ❌ Error: {str(e)}")
        return False

def main():
    """Main setup function."""
    print("=" * 60)
    print("  Multi-instance LLM Dashboard Setup")
    print("=" * 60)
    
    if not check_permissions():
        print("\n❌ Configuración fallida. Verifica los archivos.")
        return 1
    
    setup_api_key()
    check_services()
    
    if start_server():
        print("\n" + "=" * 60)
        print("  ✅ Configuración completada!")
        print("=" * 60)
        print("\nAccede al dashboard:")
        print(f"  - Local: http://localhost:{PORT}")
        print(f"  - DNS: http://llm.csanchezm.es:{PORT}")
        print("\nInstancias disponibles:")
        print("  - Local (192.168.1.244): RX 6700 XT 12GB")
        print("  - Nobara (192.168.1.243): RTX 2060 Mobile 6GB")
        return 0
    else:
        print("\n❌ Falló al iniciar el servidor.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
