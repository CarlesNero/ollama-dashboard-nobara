#!/bin/bash

# Script para desplegar el dashboard en Dokploy

set -e

echo "================================================"
echo "  Ollama Dashboard - Despliegue en Dokploy"
echo "================================================"
echo ""

# Verificar si se proporcionaron credenciales
API_TOKEN="${1:-}"
NAMESPACE="${2:-carles}"

if [ -z "$API_TOKEN" ]; then
    echo "Error: Se requiere el token de autenticación de Dokploy"
    echo ""
    echo "Uso: $0 <API_TOKEN> [NAMESPACE]"
    echo ""
    echo "Ejemplo:"
    echo "  $0 sk-your-api-token-here carles"
    echo ""
    echo "Para obtener el token:"
    echo "  1. Accede a la consola de Dokploy en Nobara"
    echo "  2. Ve a Settings > API Keys"
    echo "  3. Crea una nueva API key o usa la existente"
    echo "  4. Copia el token"
    exit 1
fi

echo "Namespace: $NAMESPACE"
echo "API Token: ${API_TOKEN:0:10}..."
echo ""

# Crear Dockerfile para el servicio
cat > /tmp/Dockerfile << 'DOCKERFILE'
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8090

CMD ["python", "ollama_server_nobara.py"]
DOCKERFILE

echo "✓ Dockerfile creado"

# Crear requirements.txt
cat > /tmp/requirements.txt << 'REQS'
flask
flask-cors
requests
REQS

echo "✓ requirements.txt creado"

# Crear estructura de directorios
mkdir -p /tmp/ollama-dashboard
cp /home/carles/ollama-dashboard/ollama_server_nobara.py /tmp/ollama-dashboard/
cp /home/carles/ollama-dashboard/index_nobara.html /tmp/ollama-dashboard/
cp /tmp/Dockerfile /tmp/ollama-dashboard/
cp /tmp/requirements.txt /tmp/ollama-dashboard/

echo "✓ Archivos preparados"
echo ""
echo "================================================"
echo "  Próximos pasos:"
echo "================================================"
echo ""
echo "1. Acceder a la consola de Dokploy en Nobara"
echo "2. Ir a: Apps > Add New App"
echo "3. Configurar como Docker App"
echo "4. Subir los archivos de /tmp/ollama-dashboard/"
echo "5. Configurar variables de entorno:"
echo "   - API_KEY=sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"
echo ""
echo "6. Configurar dominios:"
echo "   - llm.csanchezm.es"
echo ""
echo "7. Iniciar la aplicación"
echo ""
