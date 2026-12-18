---
version: 1
slug: "index-v2-html"
primary_target: "index_v2.html"
related_targets: []
---

# Surface brief: Dashboard v2 (Operate)

## THESIS
El dashboard es el panel de mando de la granja de LLMs de Carles: dos máquinas
(nobara, cachy) con modelos que se encienden y apagan como si fueran luces.
La superficie debe hacer visible el estado en un vistazo y permitir operarlo
sin fricción: encender, apagar, hablar.

## OWN-WORLD
Mundo visual actual evolucionado, no reemplazado:
- Oscuro profundo (#0f0f23 → #1a1a2e) con gradiente radial teal.
- Teal (#4ecdc4) como acento primario: activo, foco, acción.
- Coral (#ff6b6b) como color de estado: apagado, peligro, stop.
- Estética widget/plasmoid: tarjetas con borde suave, glow sutil,
  monospace para datos técnicos, chips de estado.
Evolución: bento grid para las instancias, jerarquía tipográfica más clara,
micro-interacciones en toggles (transición de estado), estados de carga
legibles, y exclusividad por instancia visible como concepto de primera clase.

## STORY
1. Carles abre el dashboard → ve ambas instancias con sus modelos y cuál está
   activo en cada una (primera vista: estado de la granja).
2. Enciende un modelo en cachy → el toggle se ilumina teal, el anterior de esa
   instancia se apaga (exclusividad por instancia), notificación confirma.
3. Apaga un modelo → proceso muerto, chip pasa a coral "apagado".
4. Chatea con el modelo activo → respuesta en el panel de chat.
5. Monitor de sistema (CPU/mem/GPU) siempre presente, telemetry en vivo.

## FIRST VIEWPORT
Header con título + estado global. Debajo: grid de instancias (bento) con sus
tarjetas de modelo (toggle, chip de estado, mode gpu/hybrid/cpu, métricas de
proceso). Panel de chat y telemetría de sistema visibles sin scroll en desktop.

## FORM
- Bento grid responsive: 1 columna móvil, 2 columnas desktop.
- Tarjetas de modelo: toggle switch grande (teal=on, coral=off), nombre,
  chip de estado, mode badge, PID/RAM cuando está vivo.
- Chat: burbujas, input fijo abajo, indicador "escribiendo".
- Telemetría: barras de progreso con color por umbral (teal→coral).
- Motion: transiciones 150-250ms en toggles y chips; sin motion decorativo.

## FINISH
- Accesibilidad pragmática: foco visible, aria-pressed en toggles, contraste
  AA en texto principal, teclado completo.
- Copy en español, tono directo de operador.
- Detect + first-viewport + finish reviewer antes de commit.
