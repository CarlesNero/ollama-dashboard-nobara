#!/bin/bash
# Script de despliegue para Ollama Dashboard v2
# Funcionalidades:
#   - Activación/desactivación exclusiva de modelos
#   - Matado de procesos al desactivar
#   - Chat integrado con estética mejorada

set -e

DASHBOARD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="/var/www/ollama-dashboard"
PORT=${OLLAMA_DASHBOARD_PORT:-8090}

echo "================================================"
echo "  Ollama Dashboard v2 - Despliegue"
echo "================================================"
echo ""

# Verificar permisos
if [[ $EUID -ne 0 ]]; then
    echo "⚠️  Se recomienda ejecutar con sudo"
    echo "   Pero el script intentará continuar sin él..."
fi

# Crear directorio si no existe
echo "📁 Creando directorio..."
mkdir -p "$TARGET_DIR"

# Copiar archivos
echo "📦 Copiando archivos..."
cp "$DASHBOARD_DIR/index_v2.html" "$TARGET_DIR/"
cp "$DASHBOARD_DIR/ollama_server_v2.py" "$TARGET_DIR/"

# Crear venv si no existe
echo "🐍 Configurando entorno Python..."
VENV_DIR="$TARGET_DIR/venv"
if [[ ! -d "$VENV_DIR" ]]; then
    python3 -m venv "$VENV_DIR"
fi

# Activar venv e instalar dependencias
echo "📦 Instalando dependencias..."
source "$VENV_DIR/bin/activate"
pip install --quiet flask flask-cors requests

# Crear service file
echo "📝 Configurando servicio systemd..."
SERVICE_FILE="/etc/systemd/system/ollama-dashboard.service"

cat > "$SERVICE_FILE" << 'EOF'
[Unit]
Description=Ollama Dashboard v2
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/var/www/ollama-dashboard
Environment="PATH=/var/www/ollama-dashboard/venv/bin"
ExecStart=/var/www/ollama-dashboard/venv/bin/python /var/www/ollama-dashboard/ollama_server_v2.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Reiniciar servicio
echo "🔄 Reiniciando servicio..."
systemctl daemon-reload
systemctl restart ollama-dashboard
systemctl enable ollama-dashboard

# Verificar estado
echo "📊 Estado del servicio:"
systemctl status ollama-dashboard --no-pager

echo ""
echo "================================================"
echo "  ✓ Despliegue completado!"
echo "================================================"
echo ""
echo "URL: http://localhost:$PORT"
echo "URL: http://192.168.1.244:$PORT"
echo ""
echo "Funcionalidades disponibles:"
echo "  ✓ Activación/desactivación exclusiva de modelos"
echo "  ✓ Matado automático de procesos"
echo "  ✓ Chat integrado"
echo "  ✓ Diseño responsive y moderno"
echo "================================================"
