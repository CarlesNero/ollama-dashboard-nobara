#!/bin/bash
# Setup del dashboard rediseñado — ejecutar en 192.168.1.244
set -e

echo "=== 1. Añadiendo NOPASSWD ==="
echo "carles ALL=(ALL) NOPASSWD: /usr/bin/systemctl *" | sudo tee /etc/sudoers.d/ollama-dashboard > /dev/null
sudo chmod 440 /etc/sudoers.d/ollama-dashboard
echo "✅ NOPASSWD configurado"

echo ""
echo "=== 2. Reiniciando dashboard ==="
sudo systemctl restart ollama-dashboard
sleep 1
systemctl is-active ollama-dashboard && echo "✅ Dashboard activo"

echo ""
echo "=== 3. Test de botones ==="
sudo -n systemctl is-active ollama && echo "✅ sudo -n funciona sin contraseña"
