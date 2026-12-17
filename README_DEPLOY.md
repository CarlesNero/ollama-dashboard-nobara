# Despliegue en Dokploy

## Resumen

Este dashboard gestiona modelos de llama-swap en Nobara y se publica en `llm.csanchezm.es`.

## Archivos

- `ollama_server_final.py` - Servidor Flask que gestiona llama-swap de Nobara
- `index_nobara.html` - Dashboard HTML moderno
- `deploy.sh` - Script de ayuda para el despliegue

## Pasos para desplegar en Dokploy

### 1. Preparar archivos

```bash
# En Nobara (192.168.1.243)
cd /home/carles/ollama-dashboard

# Preparar estructura Docker
mkdir -p /tmp/ollama-dashboard
cp ollama_server_final.py /tmp/ollama-dashboard/
cp index_nobara.html /tmp/ollama-dashboard/
cp deploy.sh /tmp/ollama-dashboard/

# Crear Dockerfile
cat > /tmp/ollama-dashboard/Dockerfile << 'EOF'
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8090

CMD ["python", "ollama_server_final.py"]
EOF

# Crear requirements.txt
cat > /tmp/ollama-dashboard/requirements.txt << 'EOF'
flask
flask-cors
requests
EOF
```

### 2. Acceder a Dokploy

```bash
# Acceder a la consola de Dokploy en Nobara
# https://dokploy.example.com/consola (o IP de Dokploy)
```

### 3. Crear nueva aplicación

1. Ir a **Apps > Add New App**
2. Seleccionar **Docker App**
3. **Configuración:**
   - Name: `ollama-dashboard`
   - Namespace: `carles` (o tu namespace)
   - Docker Image: Subir los archivos de `/tmp/ollama-dashboard/`
   - Dockerfile: Seleccionar el Dockerfile creado

### 4. Variables de entorno

Configurar en Dokploy:
- `API_KEY=sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR`
- `LLAMA_SWAP_URL=http://127.0.0.1:8086` (opcional)

### 5. Dominios

Configurar dominios:
- `llm.csanchezm.es`

### 6. Iniciar

Una vez configurado, Dokploy compilará la imagen y la ejecutará automáticamente.

## Pruebas locales (antes de desplegar)

```bash
# En Nobara
cd /home/carles/ollama-dashboard
source venv/bin/activate
python ollama_server_final.py

# Deberías poder acceder en http://127.0.0.1:8090
```

## Estructura de la API

El dashboard expone los siguientes endpoints:

- `GET /api/stats` - Estadísticas y lista de modelos
- `GET /api/models` - Lista de modelos
- `POST /api/pull` - Pulsar modelo
- `POST /api/delete` - Eliminar modelo
- `POST /api/chat` - Generar chat
- `GET /api/info` - Información del servidor

## Notas importantes

- El servidor se ejecuta en el puerto **8090** de Nobara
- Conecta a llama-swap en el puerto **8086** de Nobara
- Usa autenticación con API key
- El dashboard usa HTML/JS puro, sin backend adicional
