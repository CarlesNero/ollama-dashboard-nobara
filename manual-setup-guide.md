# Guía de Configuración Manual en Dokploy

## Paso 1: Crear el Servicio

1. Inicia sesión en `http://llm.csanchezm.es` (o `http://192.168.1.243:3000` desde Nobara)
2. Ve a la sección **Applications**
3. Haz clic en **Create Application**
4. Configura los siguientes parámetros:

### Configuración del Servicio

| Campo | Valor |
|-------|-------|
| **Name** | `ollama-server-nobara` |
| **Domain** | `llm.csanchezm.es` |
| **Server** | Selecciona el servidor adecuado (puede ser el ID del servidor) |
| **Environment ID** | Selecciona el entorno adecuado |

---

## Paso 2: Configurar Variables de Entorno

Una vez creado el servicio, ve a la pestaña **Environment** y añade las siguientes variables:

| Variable | Valor |
|----------|-------|
| `LLAMA_SWAP_API_URL` | `http://localhost:8086` |
| `OLLAMA_API_KEY` | `sk-vAWjpLCAwz19qhzj1tuOav8Rle1fyskxkHi4n4NTLpPRxR` |
| `HOST` | `0.0.0.0` |
| `PORT` | `8080` |
| `DASHBOARD_URL` | `/ollama-dashboard` |

---

## Paso 3: Configurar Docker

Ve a la pestaña **Docker** y configura:

| Campo | Valor |
|-------|-------|
| **Image** | `carles/ollama-server-nobara:latest` |
| **Build Context** | `/home/carles/ollama-dashboard` |
| **Port** | `8080` |

> **Nota**: Si no tienes la imagen Docker publicada, primero debes construir y empujarla:
> ```bash
> cd /home/carles/ollama-dashboard
> docker build -t carles/ollama-server-nobara:latest .
> docker push carles/ollama-server-nobara:latest
> ```

---

## Paso 4: Configurar Rutas

Ve a la pestaña **Routes** y configura:

| Campo | Valor |
|-------|-------|
| **Path** | `/ollama-dashboard` |
| **Target** | `/ollama-dashboard/index_nobara.html` |

---

## Paso 5: Mapeo de Puertos

Ve a la pestaña **Ports** y configura:

| Campo | Valor |
|-------|-------|
| **Container Port** | `8080` |
| **Host Port** | `8080` |

---

## Paso 6: Iniciar el Servicio

1. Ve a la pestaña **Overview**
2. Haz clic en **Start** para iniciar el servicio
3. Espera a que el contenedor se inicie correctamente

---

## Paso 7: Verificar el Despliegue

Una vez iniciado, verifica que todo funcione:

1. Accede a: `http://llm.csanchezm.es:8080/ollama-dashboard`
2. Deberías ver el dashboard de Ollama
3. Verifica que llama-swap está respondiendo correctamente

---

## Solución de Problemas

### Si llama-swap no responde:

1. Verifica que llama-swap está corriendo en Nobara:
   ```bash
   ps aux | grep llama-swap
   ```

2. Verifica que está escuchando en el puerto correcto:
   ```bash
   netstat -tlnp | grep 8086
   ```

3. Prueba a conectar localmente:
   ```bash
   curl http://localhost:8086/api/tags
   ```

### Si no puedes acceder al dashboard:

1. Verifica que el contenedor está en estado "Running"
2. Revisa los logs del contenedor:
   ```bash
   ssh carles@192.168.1.243 "docker logs <CONTAINER_ID>"
   ```

3. Verifica que las variables de entorno están configuradas correctamente

---

## Comandos Útiles

### Ver estado del servicio:
```bash
ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@192.168.1.243 \
  "curl -s http://localhost:8080/ollama-dashboard/api/stats"
```

### Ver logs del contenedor:
```bash
ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@192.168.1.243 \
  "docker logs <CONTAINER_ID>"
```

### Reiniciar el servicio:
```bash
ssh -o StrictHostKeyChecking=no -o BatchMode=yes carles@192.168.1.243 \
  "docker restart <CONTAINER_ID>"
```

---

## Notas Importantes

- El servicio debe poder acceder a `localhost:8086` desde el contenedor para conectar con llama-swap
- Asegúrate de que el firewall de Nobara permita el tráfico en el puerto 8080
- La API key de Ollama es opcional, pero recomendada para seguridad
