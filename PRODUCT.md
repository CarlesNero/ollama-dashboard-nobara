# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Carles (uso personal). Dueño de un home lab con dos instancias LLM — Nobara (192.168.1.243, 1 modelo) y CachyOS (192.168.1.244, 3 modelos) — que las opera desde el navegador. Su trabajo: ver qué está corriendo, encender/apagar modelos por instancia, matar procesos atascados y chatear con el modelo activo sin salir de la página.

## Product Purpose

Un único dashboard web para las instancias llama-swap/ollama del home lab: monitorizar telemetría (CPU, RAM, GPU), activar/desactivar modelos de forma exclusiva por instancia, matar procesos de modelo y chatear con el modelo activo. Éxito = el dashboard es el único lugar necesario para operar los LLM del lab, con la misma claridad que el widget de escritorio.

## Positioning

Exclusividad por instancia: cada máquina mantiene su propio modelo activo (el de Nobara y el de Cachy pueden estar encendidos a la vez), a diferencia de un dashboard de modelo único global. La UI web replica el contrato del plasmoid de KDE, de modo que escritorio y web quedan sincronizados.

## Operating Context

- Desplegado vía Dokploy (push a git → autoDeploy) en https://ollama.csanchezm.es/
- Backend: Flask (`ollama_server_v2.py`) que hace de proxy a dos instancias llama-swap
- Compañero de escritorio: plasmoid KDE "Local LLM & System Monitor" en .244, habla con 127.0.0.1:8090
- Instancias: nobara (192.168.1.243:8086, Qwen3.5-4B) y cachy (192.168.1.244:8086, qwen3-14b, qwen3.5-9b, qwen4-35b-a3b)
- Flujo de trabajo: editar → commit → push → Dokploy despliega; verificación en vivo del dominio

## Capabilities and Constraints

- `GET /api/stats` sirve dos contratos a la vez: el del dashboard y el del plasmoid (cpu/mem/gpu/system/models/active_model)
- `POST /api/model/<id>/<action>` (start|stop|restart|enable|disable) → `{ok, msg}`
- `/api/pull` y `/api/delete` son aliases de load/unload
- El `mode` de un modelo se deriva del `cmd` en config.yaml (`-cmoe` → hybrid, `-ngl` → gpu, resto → cpu)
- `enable`/`disable` escriben/borran el bloque preload en config.yaml (funciona en el host; degrada dentro del contenedor)
- Flask + un único HTML, sin build step; se despliega como contenedor Docker
- Terminología: *instancia* = máquina que corre llama-swap; *modelo* = modelo GGUF servido por una instancia

## Brand Commitments

- Estética de widget: refleja el plasmoid KDE "Local LLM & System Monitor" (oscuro, compacto, telemetría primero)
- Tema oscuro con teal como acento primario y coral como acento de estado (establecido en v2; el usuario pidió evolucionarlo, no reemplazarlo)
- Copy de la UI en español

## Evidence on Hand

- Despliegue vivo: https://ollama.csanchezm.es/ (app Dokploy `ollama-server-nobara`)
- Contrato del plasmoid: `/home/carles/ollama-dashboard/plasmoid/contents/ui/main.qml`
- Backend v2: `/home/carles/ollama-dashboard/ollama_server_v2.py`; frontend: `index_v2.html`
- No hay testimonios, prensa ni benchmarks: es una herramienta privada

## Product Principles

1. **Cada instancia es soberana:** su modelo activo le pertenece; cambiarlo nunca toca las otras instancias.
2. **Telemetría primero:** la salud del sistema es siempre visible, como en el widget de escritorio.
3. **Una página, todo el lab:** monitorizar, encender, matar y chatear sin navegar.
4. **Degrada con honestidad:** los estados degradados (contenedor, config ausente) muestran mensajes honestos, no crashes.
5. **Herramienta privada, cara pública:** home lab privado, pero lo bastante pulido para enseñarse.

## Accessibility & Inclusion

Herramienta de uso personal: importan más los controles operables con teclado y los estados muy legibles que la certificación WCAG formal. *(Inferido de la respuesta "solo yo" del probe.)*