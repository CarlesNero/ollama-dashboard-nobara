#!/bin/bash

# Script para configurar el servicio de Ollama en Dokploy después de crear el contenedor
# Este script asume que ya has creado el servicio manualmente en la UI de Dokploy

set -e

NOBARA_IP="192.168.1.243"
DOKPLOY_URL="http://$NOBARA_IP:3000"

# Credenciales (DEBES INTRODUCIRLAS AQUÍ)
EMAIL="carlessanchez.vae@gmail.com"
PASSWORD="udyryduna_02"

OLLAMA_API_KEY="sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"

echo "============================================"
echo "Configuración de Servicio Ollama en Dokploy"
echo "============================================"
echo ""

# Paso 1: Obtener token de sesión
echo "1. Obteniendo token de sesión..."
SESSION_TOKEN=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "curl -s -X POST -H 'Content-Type: application/json' \
    -d \"{\\\"email\\\":\\\"$EMAIL\\\",\\\"password\\\":\\\"$PASSWORD\\\"}\" \
    $DOKPLOY_URL/api/auth/login" | python3 -c "import sys, json; print(json.load(sys.stdin).get('access_token', ''))")

if [ -z "$SESSION_TOKEN" ]; then
  echo "❌ Error: No se pudo obtener el token de sesión"
  echo "   Verifica tus credenciales"
  exit 1
fi

echo "   ✓ Token de sesión obtenido"
echo ""

# Paso 2: Listar aplicaciones existentes
echo "2. Listando aplicaciones existentes..."
APPS=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "curl -s -H 'Authorization: Bearer $SESSION_TOKEN' $DOKPLOY_URL/api/application.all" | \
  python3 -c "import sys, json; apps = json.load(sys.stdin); print('\n'.join([a.get('name', '') for a in apps]))" 2>/dev/null || echo "(none)")

echo "   Aplicaciones encontradas: $APPS"
echo ""

# Paso 3: Identificar el servicio de Ollama
echo "3. Identificando el servicio de Ollama..."
OLLAMA_APP=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "curl -s -H 'Authorization: Bearer $SESSION_TOKEN' $DOKPLOY_URL/api/application.all" | \
  python3 -c "import sys, json; apps = json.load(sys.stdin); ollama_apps = [a for a in apps if 'ollama' in a.get('name', '').lower()]; print(ollama_apps[0].get('name', ''))" 2>/dev/null || echo "unknown")

echo "   Nombre del servicio: $OLLAMA_APP"
echo ""

# Paso 4: Obtener ID del servidor
echo "4. Obteniendo ID del servidor..."
SERVER_ID=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "curl -s -H 'Authorization: Bearer $SESSION_TOKEN' $DOKPLOY_URL/api/server.all" | \
  python3 -c "import sys, json; servers = json.load(sys.stdin); print(servers[0].get('id', ''))" 2>/dev/null || echo "unknown")

echo "   ID del servidor: $SERVER_ID"
echo ""

# Paso 5: Mostrar configuración recomendada
echo "============================================"
echo "CONFIGURACIÓN RECOMENDADA"
echo "============================================"
echo ""
echo "Una vez creado el servicio en la UI de Dokploy, debes configurar:"
echo ""
echo "📋 Variables de Entorno:"
echo "   - LLAMA_SWAP_API_URL=http://localhost:8086"
echo "   - OLLAMA_API_KEY=$OLLAMA_API_KEY"
echo "   - HOST=0.0.0.0"
echo "   - PORT=8080"
echo ""
echo "🔌 Mapeo de Puertos:"
echo "   - Contenedor: 8080"
echo "   - Host: 8080"
echo ""
echo "🌐 Rutas:"
echo "   - Ruta: /ollama-dashboard"
echo "   - Target: /ollama-dashboard/index_nobara.html"
echo ""
echo "🐳 Docker:"
echo "   - Image: carles/ollama-server-nobara:latest"
echo "   - Build context: /home/carles/ollama-dashboard"
echo ""

# Paso 6: Crear archivo .env
echo "============================================"
echo "5. Creando archivo .env..."
cat > /home/carles/ollama-dashboard/.env <<EOF
# Variables de entorno para Ollama Server en Nobara
LLAMA_SWAP_API_URL=http://localhost:8086
OLLAMA_API_KEY=$OLLAMA_API_KEY
HOST=0.0.0.0
PORT=8080
DASHBOARD_URL=/ollama-dashboard
EOF

echo "   ✓ Archivo .env creado"
echo ""

# Paso 7: Verificar archivos necesarios
echo "6. Verificando archivos necesarios..."
FILES=(
  "ollama_server_nobara_final.py"
  "index_nobara.html"
  "Dockerfile"
  "requirements.txt"
)

all_ok=true
for file in "${FILES[@]}"; do
  if [ -f "/home/carles/ollama-dashboard/$file" ]; then
    echo "   ✓ $file"
  else
    echo "   ✗ $file NO existe"
    all_ok=false
  fi
done

echo ""

if [ "$all_ok" = true ]; then
  echo "============================================"
  echo "✅ ¡Todo listo!"
  echo "============================================"
  echo ""
  echo "Sigue estos pasos en la UI de Dokploy:"
  echo ""
  echo "1. Ve a la sección 'Applications'"
  echo "2. Haz clic en 'Create Application'"
  echo "3. Configura el servicio con los parámetros anteriores"
  echo "4. Una vez creado, configura las variables de entorno"
  echo "5. Sube los archivos necesarios al contenedor"
  echo "6. Inicia el servicio"
  echo ""
  echo "Después de configurar, podrás acceder desde:"
  echo "   http://llm.csanchezm.es:8080/ollama-dashboard"
  echo ""
else
  echo "❌ Algunos archivos faltan. Por favor, verifica los archivos necesarios."
fi
