#!/bin/bash
# Instala el Dashboard como servicio systemd
# Ejecutar UNA SOLA VEZ: bash ~/ollama-dashboard/install.sh

set -e

echo "=== Ollama Dashboard — Instalación ==="

# Copiar ficheros si no existen
if [ ! -f ~/ollama-dashboard/ollama_server.py ]; then
    echo "ERROR: Ejecuta desde ~/ollama-dashboard/"
    exit 1
fi

# Crear servicio systemd
sudo tee /etc/systemd/system/ollama-dashboard.service > /dev/null <<EOF
[Unit]
Description=Ollama Dashboard
After=network.target ollama.service

[Service]
Type=simple
User=carles
ExecStart=/usr/bin/python3 /home/carles/ollama-dashboard/ollama_server.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable ollama-dashboard
sudo systemctl start ollama-dashboard

echo ""
echo "✅ Dashboard instalado como servicio systemd"
echo "   http://192.168.1.244:8090"
echo ""
echo "Comandos útiles:"
echo "  sudo systemctl status ollama-dashboard"
echo "  sudo systemctl restart ollama-dashboard"
echo "  sudo systemctl stop ollama-dashboard"
