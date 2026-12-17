#!/bin/bash

# Script para verificar y configurar el despliegue de Ollama Server en Dokploy

NOBARA_IP="192.168.1.243"
DOKPLOY_URL="http://$NOBARA_IP:3000"
API_KEY="hermes_appGuFeVWlHuaHUjNocNVMZZvMOMXlFLuuVTCvcDpHOWifYHPoyAeHrEUKLstKSzFZJ"

echo "=== Verificando despliegue de Ollama Server en Dokploy ==="
echo ""

# Intentar obtener lista de aplicaciones
echo "Intentando listar aplicaciones..."
RESPONSE=$(ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@$NOBARA_IP \
  "curl -s -H 'x-api-key: $API_KEY' $DOKPLOY_URL/api/application.all 2>&1" | head -20)

if [ $? -eq 0 ]; then
  echo "Aplicaciones encontradas:"
  echo "$RESPONSE" | grep -o '"name":"[^"]*"' | sed 's/"name":"//g' | sed 's/"//g'
else
  echo "No se pudo listar aplicaciones. Verifica las credenciales."
fi

echo ""
echo "=== Variables de entorno necesarias para el contenedor ==="
echo "LLAMA_SWAP_API_URL=http://localhost:8086"
echo "OLLAMA_API_KEY=sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"
echo "DASHBOARD_URL=/ollama-dashboard"
echo ""
echo "=== Archivos necesarios ==="
echo "1. ollama_server_nobara_final.py - Servidor principal"
echo "2. index_nobara.html - Dashboard HTML"
echo "3. Dockerfile - Configuración del contenedor"
echo "4. requirements.txt - Dependencias Python"
echo "5. .env - Variables de entorno"
echo ""

# Verificar si los archivos existen
FILES=(
  "ollama_server_nobara_final.py"
  "index_nobara.html"
  "Dockerfile"
  "requirements.txt"
  ".env"
)

for file in "${FILES[@]}"; do
  if [ -f "$file" ]; then
    echo "✓ $file existe"
  else
    echo "✗ $file NO existe"
  fi
done
