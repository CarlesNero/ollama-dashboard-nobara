#!/bin/bash

# Script para verificar el estado del despliegue

NOBARA_IP="192.168.1.243"
DOKPLOY_URL="http://$NOBARA_IP:3000"

echo "================================================"
echo "  Verificación de Despliegue de Ollama Server"
echo "================================================"
echo ""

# 1. Verificar llama-swap en Nobara
echo "1. Verificando llama-swap en Nobara..."
LLAMA_SWAP=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "ps aux | grep -E 'llama-swap|4054519' | grep -v grep | head -1" || echo "NOT FOUND")

if [ -n "$LLAMA_SWAP" ]; then
  echo "   ✓ llama-swap está corriendo"
  echo "   $LLAMA_SWAP"
else
  echo "   ✗ llama-swap NO está corriendo"
fi
echo ""

# 2. Verificar puerto 8086
echo "2. Verificando puerto 8086..."
PORT_8086=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "netstat -tlnp 2>/dev/null | grep ':8086' || ss -tlnp 2>/dev/null | grep ':8086'" || echo "NOT FOUND")

if [ -n "$PORT_8086" ]; then
  echo "   ✓ Puerto 8086 está escuchando"
  echo "   $PORT_8086"
else
  echo "   ✗ Puerto 8086 NO está escuchando"
fi
echo ""

# 3. Verificar archivos necesarios
echo "3. Verificando archivos necesarios..."
FILES=(
  "ollama_server_nobara_final.py"
  "index_nobara.html"
  "Dockerfile"
  "requirements.txt"
)

for file in "${FILES[@]}"; do
  if [ -f "/home/carles/ollama-dashboard/$file" ]; then
    echo "   ✓ $file"
  else
    echo "   ✗ $file NO existe"
  fi
done
echo ""

# 4. Verificar contenedores Docker
echo "4. Verificando contenedores Docker en Nobara..."
CONTAINERS=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "docker ps -a --format '{{.Names}}' 2>/dev/null | grep -i ollama || echo 'none'" || echo "none")

if [ "$CONTAINERS" != "none" ] && [ -n "$CONTAINERS" ]; then
  echo "   ✓ Contenedores Docker encontrados:"
  echo "   $CONTAINERS"
else
  echo "   ℹ No se encontraron contenedores de Ollama"
fi
echo ""

# 5. Verificar acceso a llama-swap
echo "5. Probando conexión a llama-swap..."
# Esto requiere una API key válida, así que no podemos probarlo fácilmente
echo "   ℹ Para probar la conexión, necesitas una API key de llama-swap"
echo "   Ejemplo: curl -H 'Authorization: Bearer YOUR_API_KEY' http://localhost:8086/api/tags"
echo ""

# 6. Resumen de archivos disponibles
echo "================================================"
echo "  Archivos disponibles para el despliegue:"
echo "================================================"
echo ""
ls -lh /home/carles/ollama-dashboard/*.py /home/carles/ollama-dashboard/*.html /home/carles/ollama-dashboard/Dockerfile /home/carles/ollama-dashboard/requirements.txt 2>/dev/null | awk '{print "   - " $9 " (" $5 ")"}'
echo ""

# 7. Scripts disponibles
echo "================================================"
echo "  Scripts disponibles:"
echo "================================================"
echo ""
echo "   quick-setup.sh       - Guía paso a paso para configurar el servicio"
echo "   configure-dokploy.sh  - Script de configuración automática"
echo "   verify-deployment.sh  - Verificar despliegue"
echo "   check-deployment.sh   - Este script (verificación completa)"
echo ""

echo "================================================"
echo "  Siguientes pasos:"
echo "================================================"
echo ""
echo "1. Si aún no has creado el servicio en Dokploy:"
echo "   ./ollama-dashboard/quick-setup.sh"
echo ""
echo "2. Si ya creaste el servicio, configura las variables de entorno:"
echo "   - LLAMA_SWAP_API_URL=http://localhost:8086"
echo "   - OLLAMA_API_KEY=sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"
echo "   - HOST=0.0.0.0"
echo "   - PORT=8080"
echo ""
echo "3. Construye y empuja la imagen Docker:"
echo "   cd /home/carles/ollama-dashboard"
echo "   docker build -t carles/ollama-server-nobara:latest ."
echo "   docker push carles/ollama-server-nobara:latest"
echo ""
echo "4. Configura el servicio en Dokploy con los parámetros anteriores"
echo ""
echo "5. Accede a: http://llm.csanchezm.es:8080/ollama-dashboard"
echo ""
