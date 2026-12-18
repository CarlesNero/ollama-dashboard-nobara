# Ollama Dashboard v2 - llama-swap

## 🎯 Características Principales

### Activación/Desactivación Exclusiva de Modelos
- **Solo un modelo activo a la vez**: Al activar un modelo, se desactivan automáticamente los demás
- **Matado de procesos**: Al desactivar un modelo, se terminan todos los procesos relacionados
- **Soporte multi-instancia**: Funciona con Nobara (local) y CachyOS (remoto)

### Interfaz Mejorada
- Diseño moderno y responsive
- Visualización clara del estado de cada modelo
- Panel de chat integrado
- Indicadores visuales de actividad

## 📋 Requisitos

- Python 3.8+
- llama-swap instalado
- Al menos una instancia de llama-swap ejecutándose

## 🚀 Despliegue Rápido

```bash
# 1. Copiar archivos al servidor
cp ollama-dashboard/* /var/www/ollama-dashboard/

# 2. Instalar dependencias
cd /var/www/ollama-dashboard
python3 -m venv venv
source venv/bin/activate
pip install flask flask-cors requests

# 3. Configurar servicio systemd
sudo cp ollama-dashboard/deploy_v2.sh /tmp/
sudo /tmp/deploy_v2.sh

# 4. Opcional: acceder al dashboard
http://192.168.1.244:8090/
```

## 🎮 Uso

### Activar un modelo
1. Haz clic en cualquier tarjeta de modelo
2. El modelo se cargará automáticamente
3. Los otros modelos se desactivarán

### Desactivar un modelo
1. Haz clic en el modelo activo (con el icono ⚡)
2. El modelo se descargará de memoria
3. Todos los procesos relacionados se terminarán

### Chat
1. Selecciona un modelo del desplegable
2. Escribe tu mensaje
3. Presiona "Enviar" o Enter

## 🎨 Personalización

### Cambiar el IP de CachyOS
Edita `ollama_server_v2.py` y busca:
```python
"url": os.environ.get("OLLAMA_REMOTE_URL", "http://192.168.1.244:8086"),
```

### Cambiar las claves API
```bash
export OLLAMA_REMOTE_API_KEY="tu-nueva-clave"
export OLLAMA_REMOTE_URL="http://nuevo-ip:8086"
```

## 📊 Estructura de Archivos

```
ollama-dashboard/
├── index_v2.html          # Interfaz de usuario
├── ollama_server_v2.py    # Servidor Flask
├── deploy_v2.sh           # Script de despliegue
├── README_V2.md           # Esta documentación
└── requirements.txt       # Dependencias
```

## 🔧 API Endpoints

### `/api/stats`
Obtiene el estado de todas las instancias.

### `/api/load`
Carga un modelo (activa/desactiva exclusivo).

```json
POST /api/load
{
  "model": "qwen3.5-9b",
  "instance": "nobara"
}
```

### `/api/unload`
Descarga un modelo de memoria.

```json
POST /api/unload
{
  "model": "qwen3.5-9b",
  "instance": "nobara"
}
```

### `/api/chat`
Envía un prompt al modelo seleccionado.

```json
POST /api/chat
{
  "model": "qwen3.5-9b",
  "prompt": "Hola",
  "instance": "nobara"
}
```

## 🐛 Solución de Problemas

### Modelo no se carga
- Verifica que llama-swap esté ejecutándose
- Revisa los logs de Flask: `journalctl -u ollama-dashboard`

### Procesos no se matan al desactivar
- Verifica que llama-swap soporte el endpoint `/api/models/unload/{model}`
- Actualiza llama-swap a la última versión

### Error de conexión
- Verifica la URL de la instancia
- Comprueba las claves API

## 📝 Notas

- El dashboard se actualiza cada 10 segundos automáticamente
- Usa almacenamiento en caché del navegador para mejorar la experiencia
- Soporta hasta 3 modelos por instancia

## 🔄 Actualización

```bash
# Parar servicio
sudo systemctl stop ollama-dashboard

# Copiar nuevos archivos
cp /ruta/nueva/index_v2.html /var/www/ollama-dashboard/
cp /ruta/nueva/ollama_server_v2.py /var/www/ollama-dashboard/

# Reiniciar
sudo systemctl restart ollama-dashboard
```

## 📞 Soporte

Para reportar problemas o solicitar características:
- Abre un issue en el repositorio
- Envía un email al desarrollador

---

**Versión**: 2.1.0  
**Última actualización**: December 2026
