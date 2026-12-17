#!/bin/bash

# Script rápido para configurar el servicio de Ollama en Dokploy
# Este script te guiará paso a paso en la interfaz web de Dokploy

set -e

NOBARA_IP="192.168.1.243"
DOKPLOY_URL="http://$NOBARA_IP:3000"

EMAIL="carlessanchez.vae@gmail.com"
PASSWORD="udyryduna_02"

OLLAMA_API_KEY="sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR"

echo "================================================"
echo "  Configuración Rápida de Ollama en Dokploy"
echo "================================================"
echo ""
echo "Este script te guiará paso a paso para configurar el servicio."
echo ""

# Paso 1
echo "📋 PASO 1: Crear el servicio en Dokploy"
echo ""
echo "1. Abre tu navegador y ve a: http://llm.csanchezm.es"
echo "2. Inicia sesión con tus credenciales"
echo "3. Ve a la sección 'Applications'"
echo "4. Haz clic en 'Create Application'"
echo ""
echo "   Configuración recomendada:"
echo "   - Name: ollama-server-nobara"
echo "   - Domain: llm.csanchezm.es"
echo "   - Server: Elige el servidor adecuado"
echo ""
echo "   ← Haz clic para continuar cuando hayas creado el servicio"
read -p "   ¿Has creado el servicio? (s/n) " -n 1 -r
echo ""

# Paso 2
echo "🔧 PASO 2: Configurar variables de entorno"
echo ""
echo "2. En el servicio que acabas de crear, ve a la pestaña 'Environment'"
echo "3. Añade las siguientes variables:"
echo ""
echo "   LLAMA_SWAP_API_URL=http://localhost:8086"
echo "   OLLAMA_API_KEY=$OLLAMA_API_KEY"
echo "   HOST=0.0.0.0"
echo "   PORT=8080"
echo "   DASHBOARD_URL=/ollama-dashboard"
echo ""
echo "   ← Haz clic para continuar cuando hayas configurado las variables"
read -p "   ¿Has configurado las variables? (s/n) " -n 1 -r
echo ""

# Paso 3
echo "🐳 PASO 3: Configurar Docker"
echo ""
echo "3. Ve a la pestaña 'Docker'"
echo ""
echo "   Opción A: Usar imagen pre-construida"
echo "   - Image: carles/ollama-server-nobara:latest"
echo "   - Build Context: /home/carles/ollama-dashboard"
echo ""
echo "   Opción B: Construir la imagen localmente primero"
echo "   "
echo "   Para construir la imagen, ejecuta:"
echo "   cd /home/carles/ollama-dashboard"
echo "   docker build -t carles/ollama-server-nobara:latest ."
echo "   docker push carles/ollama-server-nobara:latest"
echo ""
echo "   ← Haz clic para continuar"
read -p "   ¿Has configurado Docker? (s/n) " -n 1 -r
echo ""

# Paso 4
echo "🌐 PASO 4: Configurar rutas"
echo ""
echo "4. Ve a la pestaña 'Routes'"
echo "5. Configura:"
echo "   - Path: /ollama-dashboard"
echo "   - Target: /ollama-dashboard/index_nobara.html"
echo ""
echo "   ← Haz clic para continuar"
read -p "   ¿Has configurado las rutas? (s/n) " -n 1 -r
echo ""

# Paso 5
echo "🔌 PASO 5: Configurar puertos"
echo ""
echo "5. Ve a la pestaña 'Ports'"
echo "6. Configura:"
echo "   - Container Port: 8080"
echo "   - Host Port: 8080"
echo ""
echo "   ← Haz clic para continuar"
read -p "   ¿Has configurado los puertos? (s/n) " -n 1 -r
echo ""

# Paso 6
echo "▶️  PASO 6: Iniciar el servicio"
echo ""
echo "6. Ve a la pestaña 'Overview'"
echo "7. Haz clic en 'Start' para iniciar el servicio"
echo ""
echo "   ← Haz clic para continuar cuando hayas iniciado el servicio"
read -p "   ¿Has iniciado el servicio? (s/n) " -n 1 -r
echo ""

# Paso 7
echo "✅ PASO 7: Verificar el despliegue"
echo ""
echo "7. Espera unos minutos para que el contenedor se inicialice"
echo "8. Accede a: http://llm.csanchezm.es:8080/ollama-dashboard"
echo ""
echo "   ← Haz clic para continuar"
read -p "   ¿Has verificado el despliegue? (s/n) " -n 1 -r
echo ""

echo "================================================"
echo "  ¡Configuración completada!"
echo "================================================"
echo ""
echo "Tu servicio de Ollama ahora está disponible en:"
echo "   http://llm.csanchezm.es:8080/ollama-dashboard"
echo ""
echo "Para ver el estado del servicio, ejecuta:"
echo "   ./ollama-dashboard/verify-deployment.sh"
echo ""
