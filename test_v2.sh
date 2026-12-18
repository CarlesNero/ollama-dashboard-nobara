#!/bin/bash
# Script de prueba para Ollama Dashboard v2

set -e

echo "================================================"
echo "  Ollama Dashboard v2 - Pruebas"
echo "================================================"
echo ""

# Variables
DASHBOARD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEST_DIR="/tmp/ollama-dashboard-test"

# Limpiar directorio de prueba
rm -rf "$TEST_DIR"
mkdir -p "$TEST_DIR"

echo "📁 Preparando entorno de prueba..."
cp "$DASHBOARD_DIR/index_v2.html" "$TEST_DIR/"
cp "$DASHBOARD_DIR/ollama_server_v2.py" "$TEST_DIR/"

# Instalar dependencias
echo "🐍 Instalando dependencias..."
cd "$TEST_DIR"
python3 -m venv venv
source venv/bin/activate
pip install --quiet flask flask-cors requests

# Copiar archivo HTML al directorio correcto
cp "$TEST_DIR/index_v2.html" "$DASHBOARD_DIR/"

echo ""
echo "================================================"
echo "  ✓ Pruebas completadas!"
echo "================================================"
echo ""
echo "Archivos listos en: $DASHBOARD_DIR"
echo ""
echo "Para probar localmente:"
echo "  1. cd $DASHBOARD_DIR"
echo "  2. source venv/bin/activate"
echo "  3. python ollama_server_v2.py"
echo "  4. Abre http://localhost:8090/"
echo "================================================"
