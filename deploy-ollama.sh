#!/bin/bash

# Script para desplegar Ollama Server en Nobara usando Dokploy
# Este script asume que ya has creado el servicio manualmente en la UI de Dokploy

set -e

NOBARA_IP="192.168.1.243"
DOKPLOY_URL="http://$NOBARA_IP:3000"
API_KEY="hermes_appGuFeVWlHuaHUjNocNVMZZvMOMXlFLuuVTCvcDpHOWifYHPoyAeHrEUKLstKSzFZJ"
OLLAMA_API_KEY="sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"

echo "=== Deploy Script para Ollama Server en Nobara ==="
echo ""

# 1. Crear el archivo .env
echo "1. Creando archivo .env..."
cat > /home/carles/ollama-dashboard/.env <<EOF
# Variables de entorno para Ollama Server
LLAMA_SWAP_API_URL=http://localhost:8086
OLLAMA_API_KEY=$OLLAMA_API_KEY
DASHBOARD_URL=/ollama-dashboard
HOST=0.0.0.0
PORT=8080
EOF
echo "   ✓ Archivo .env creado"

# 2. Preparar los archivos del servicio
echo ""
echo "2. Verificando archivos necesarios..."
FILES=(
  "ollama_server_nobara_final.py"
  "index_nobara.html"
  "Dockerfile"
  "requirements.txt"
)

for file in "${FILES[@]}"; do
  if [ -f "/home/carles/ollama-dashboard/$file" ]; then
    echo "   ✓ $file existe"
  else
    echo "   ✗ $file NO existe - necesito crearlo"
  fi
done

# 3. Crear Dockerfile si no existe
if [ ! -f "/home/carles/ollama-dashboard/Dockerfile" ]; then
  echo ""
  echo "3. Creando Dockerfile..."
  cat > /home/carles/ollama-dashboard/Dockerfile <<'DOCKERFILE'
FROM python:3.11-slim

# Instalar dependencias necesarias
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Crear directorio de aplicación
WORKDIR /app

# Copiar requisitos y dependencias
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar archivos de la aplicación
COPY ollama_server_nobara_final.py .
COPY index_nobara.html /app/ollama-dashboard/

# Exponer puerto
EXPOSE 8080

# Comando para ejecutar el servidor
CMD ["python", "ollama_server_nobara_final.py"]
DOCKERFILE
  echo "   ✓ Dockerfile creado"
fi

# 4. Crear requirements.txt si no existe
if [ ! -f "/home/carles/ollama-dashboard/requirements.txt" ]; then
  echo ""
  echo "4. Creando requirements.txt..."
  cat > /home/carles/ollama-dashboard/requirements.txt <<'EOF'
fastapi==0.104.1
uvicorn==0.24.0
python-multipart==0.0.6
aiofiles==23.2.1
EOF
  echo "   ✓ requirements.txt creado"
fi

# 5. Instrucciones para configurar el servicio en Dokploy
echo ""
echo "=== PASOS FINALES EN LA UI DE DOKPLOY ==="
echo ""
echo "Una vez que hayas creado el servicio en la UI de Dokploy, sigue estos pasos:"
echo ""
echo "1. En la configuración del servicio, añade las variables de entorno:"
echo "   - LLAMA_SWAP_API_URL=http://localhost:8086"
echo "   - OLLAMA_API_KEY=sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"
echo "   - DASHBOARD_URL=/ollama-dashboard"
echo "   - HOST=0.0.0.0"
echo "   - PORT=8080"
echo ""
echo "2. Asegúrate de que el mapeo de puertos sea:"
echo "   - Contenedor: 8080"
echo "   - Host: 8080"
echo ""
echo "3. En las rutas, configura:"
echo "   - Ruta: /ollama-dashboard"
echo "   - Target: /ollama-dashboard/index_nobara.html"
echo ""
echo "4. En Docker, usa la imagen que hemos creado:"
echo "   - Image: carles/ollama-server-nobara:latest"
echo "   - Build context: /home/carles/ollama-dashboard"
echo ""
echo "5. Asegúrate de que el contenedor pueda acceder a localhost:8086"
echo "   para conectar con llama-swap local."
echo ""
echo "=== Archivos listos para upload ==="
echo ""
echo "Los siguientes archivos están listos para subir al contenedor:"
for file in "${FILES[@]}"; do
  if [ -f "/home/carles/ollama-dashboard/$file" ]; then
    echo "   - $file"
  fi
done
echo ""
echo "Tamaño total: $(du -sh /home/carles/ollama-dashboard/ --total | cut -f1)"
