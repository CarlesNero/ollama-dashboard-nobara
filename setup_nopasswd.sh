#!/bin/bash
# Añade NOPASSWD para systemctl ollama y reinicia el servicio del dashboard
set -e

echo "=== Configurando NOPASSWD para ollama ==="

SUDOERS_FILE="/etc/sudoers.d/ollama-dashboard"

sudo tee "$SUDOERS_FILE" > /dev/null <<EOF
# Permite al dashboard gestionar el servicio ollama sin contraseña
carles ALL=(ALL) NOPASSWD: /usr/bin/systemctl start ollama
carles ALL=(ALL) NOPASSWD: /usr/bin/systemctl stop ollama
carles ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart ollama
carles ALL=(ALL) NOPASSWD: /usr/bin/systemctl is-active ollama
EOF

sudo chmod 440 "$SUDOERS_FILE"
echo "✅ NOPASSWD configurado en $SUDOERS_FILE"

echo ""
echo "=== Copiando ficheros actualizados del dashboard ==="

# Copiar servidor y HTML actualizados
cp /home/carles/.hermes/profiles/local/cache/scratch/ollama_server.py /home/carles/ollama-dashboard/ollama_server.py
cp /home/carles/.hermes/profiles/local/cache/scratch/ollama_dashboard.html /home/carles/ollama-dashboard/ollama_dashboard.html
echo "✅ Ficheros copiados"

echo ""
echo "=== Reiniciando dashboard ==="
sudo systemctl restart ollama-dashboard
sleep 1
systemctl is-active ollama-dashboard
echo "✅ Dashboard reiniciado"

echo ""
echo "=== Test: sudo -n systemctl ==="
sudo -n systemctl is-active ollama && echo "✅ NOPASSWD funciona"