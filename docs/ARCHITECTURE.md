# Arquitectura de Clanker

Clanker separa sensores, estado, interfaz, IA, voz y persistencia.

## Capas

- `poe2_assistant.inventory_reader`: OCR de currencies.
- `poe2_assistant.item_clipboard_*`: lectura y parseo de items desde Ctrl+C.
- `poe2_assistant.core`: `GameStateStore`, `EventBus`, settings, memoria y logs.
- `poe2_assistant.assistant_live`: servicio vivo reusable para consola u overlay.
- `poe2_assistant.overlay`: UI PySide6, hotkeys globales, exclusion de captura y guardias anti-solape.
- `poe2_assistant.ai`: proveedor mock/OpenAI, prompt, herramientas y conversacion.
- `poe2_assistant.voice`: frontera para voz y push-to-talk.

## Flujo

1. Sensores leen pantalla/clipboard.
2. Actualizan `GameStateStore`.
3. Publican eventos en `EventBus`.
4. Overlay refresca snapshot y muestra notificaciones.
5. Chat consulta herramientas locales cuando necesita contexto.

Los JSON (`inventory_report.json`, `item_report.json`) se siguen escribiendo por compatibilidad, pero no son el canal interno principal.

## Overlay y OCR

El overlay mantiene separados tres estados:

- `visible`
- `locked`
- `interactive`

Cuando esta bloqueado usa click-through. Cuando esta desbloqueado recibe raton y teclado y se puede mover desde la barra superior. Los hotkeys globales se registran mediante WinAPI (`RegisterHotKey`) y emiten senales hacia el hilo principal de Qt.

En Windows se intenta aplicar `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` para que el overlay no contamine las capturas de pantalla. Si la exclusion falla y la ventana se solapa con zonas de currency/contexto, `AssistantLive` pausa la lectura de currencies y conserva el ultimo resultado valido.

## Seguridad

Las herramientas son read-only. No hay herramientas para pulsar teclas del juego, hacer clic, usar currencies, comprar, vender, enviar chat ni automatizar combate/crafting.
