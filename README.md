# Clanker - POE2 Assistant

Clanker es un asistente local para Path of Exile 2. Lee currencies con OCR, lee items desde el texto exacto que POE2 copia al portapapeles con `Ctrl+C`, muestra un overlay transparente y ofrece un chat de solo lectura sobre el estado local.

Clanker no juega por ti: no hace clics, no compra, no vende, no craftea y no toma decisiones dentro del juego.

## Instalación

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si ya tienes `.venv`:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Comandos principales

Iniciar Clanker con overlay, chat, currencies y lectura de item por `F11`:

```powershell
python main.py clanker --mock-ai
```

Leer currencies en vivo sin overlay:

```powershell
python main.py currencies --monitor 1
```

Leer currencies desde una imagen:

```powershell
python main.py currencies-image data/inventario.png
```

Leer el item que ya has copiado con `Ctrl+C`:

```powershell
python main.py item --output item_report.json --raw-output copied_item.txt
```

Copiar un item en hover tras una cuenta atrás:

```powershell
python main.py item-hover --delay 3 --output item_report.json --raw-output copied_item.txt
```

Diagnóstico rápido:

```powershell
python main.py diagnose
```

## Clanker

Comando recomendado:

```powershell
python main.py clanker --mock-ai --debug
```

Si no pasas `--monitor` ni `--region`, Clanker intenta detectar la ventana de Path of Exile 2 y usar el monitor correcto. Si falla, usa el monitor guardado en `data/clanker_settings.json`.

Opciones útiles:

```powershell
python main.py clanker --monitor 1
python main.py clanker --region 0,0,1920,1080
python main.py clanker --no-overlay
python main.py clanker --mock-ai
```

Sin `OPENAI_API_KEY`, el chat usa modo mock. El overlay sigue arrancando y los sensores siguen funcionando.

## Atajos

- `Shift + Espacio`: mostrar u ocultar completamente el overlay.
- `F8`: bloquear o desbloquear la interacción.
- `F10`: mostrar u ocultar el chat.
- `F11`: leer el item actual desde el portapapeles.
- `Ctrl + Shift + F12`: alternar modo privado/retransmisión.
- `ESC`: cerrar el panel interactivo.

Cuando el overlay está bloqueado es click-through: los clics atraviesan la ventana y llegan al juego. Cuando está desbloqueado puedes moverlo desde la barra superior:

```text
CLANKER - arrastrar para mover
```

El botón `CLOSE CLANKER` cierra de forma limpia: guarda settings, detiene workers, libera hotkeys y desactiva la afinidad de captura si estaba activa.

## Modo privado y retransmisión

Por defecto Clanker usa modo privado:

```text
Capturas: Modo privado
```

En Windows intenta aplicar `SetWindowDisplayAffinity` con `WDA_EXCLUDEFROMCAPTURE` para que el overlay no salga en capturas compatibles ni contamine el OCR.

Con `Ctrl + Shift + F12` puedes pasar a:

```text
Capturas: Modo retransmisión
```

En ese modo Clanker llama a `WDA_NONE`, por lo que el overlay será visible en herramientas como Discord u OBS si esas herramientas capturan la ventana/pantalla.

El ajuste se guarda en:

```text
data/clanker_settings.json
```

Si el modo privado falla y el overlay se solapa con zonas de OCR, Clanker avisa. No modifica el lector, no inventa cantidades y no convierte claves ausentes en cero.

## Currencies

Flujo de calibración:

```powershell
python main.py screenshot --monitor 1 --output data/inventario_currency.png
python main.py calibrate --image data/inventario_currency.png --config data/config_zonas.json
python main.py calibrate-context --image data/inventario_currency.png --config data/context_zones.json
python main.py build-context-templates --image data/inventario_currency.png --config data/context_zones.json --output-dir data/context_templates
python main.py merge-zones --output data/zones.json --currency-config data/config_zonas.json --context-config data/context_zones.json --item-zones data/item_zones.json
```

Lectura en vivo clásica:

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --context-config data/context_zones.json --context-template-dir data/context_templates --output inventory_report.json --profile fast
```

Lectura simple:

```powershell
python main.py currencies --monitor 1
```

`inventory_report.json` sigue siendo un diccionario simple de currencies.

## Items desde clipboard

Para items no se usa OCR en el flujo recomendado. En POE2:

1. Haz hover sobre un item.
2. Pulsa `Ctrl+C`.
3. Ejecuta:

```powershell
python main.py item --output item_report.json --raw-output copied_item.txt
```

El texto copiado por POE2 incluye class, rareza, item level, requisitos, defensas, sockets, modifiers, tiers y rangos. Clanker conserva el texto raw en `copied_item.txt` y genera `item_report.json`.

Dentro del overlay:

1. Copia el item con `Ctrl+C`.
2. Pulsa `F11`.
3. La tarjeta de item se actualiza.

La tarjeta muestra cabecera, propiedades, prefijos, sufijos, sockets, runas, desecrated y avisos. No reparsea el informe: solo representa el JSON generado por el servicio de items.

## Desecrated modifiers

El parser conserva:

- desecrated revelados,
- `Unrevealed Desecrated Modifier`,
- desecrated sin tier,
- encabezados desconocidos,
- modifiers multilínea,
- stats sin coincidencia en la base local.

Si un dato no puede determinarse, queda como `null`, `unknown` o warning. No se inventan tiers ni trade ids.

Diagnóstico:

```powershell
python main.py debug-copied-item --output debug/copied_item_parse.json
```

## IA

El chat consulta `AppState` mediante herramientas read-only:

- currencies actuales,
- último item,
- historial reciente,
- estado de la app,
- base local de mods.

La IA no captura pantalla, no ejecuta OCR por su cuenta, no lee JSON como fuente principal y no automatiza acciones del juego.

Para IA real, crea `.env` a partir de `.env.example` y define:

```text
OPENAI_API_KEY=tu_clave
```

## Comandos legacy

Siguen disponibles:

```powershell
python main.py scan
python main.py scan-screen
python main.py live
python main.py screenshot
python main.py calibrate
python main.py calibrate-context
python main.py build-context-templates
python main.py merge-zones
python main.py scan-copied-item
python main.py copy-hover-item
python main.py debug-copied-item
python main.py assistant-live
python main.py scan-item
python main.py scan-hover-item
```

`scan-item` y `scan-hover-item` son legacy OCR para tooltips. Para items, usa clipboard.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m compileall main.py poe2_assistant
python main.py clanker --help
```

Las pruebas de pantalla, red y sistema operativo usan mocks cuando corresponde.

## Validación manual

1. Abre Path of Exile 2.
2. Abre la pestaña de currency.
3. Ejecuta `python main.py scan-screen --monitor 1 --config data/zones.json --output debug/baseline_currencies.json --debug --debug-dir debug/baseline_currencies`.
4. Anota Exalted, Chaos, Divine y Mirror.
5. Ejecuta `python main.py clanker --mock-ai --monitor 1 --debug`.
6. Confirma que el overlay muestra los mismos valores.
7. Pulsa `Shift + Espacio` y confirma que desaparece.
8. Pulsa `Shift + Espacio` otra vez y confirma que reaparece.
9. Pulsa `F8`, mueve el overlay y escribe en el chat.
10. Pulsa `F8` otra vez y confirma click-through.
11. Pulsa `Ctrl + Shift + F12` y alterna entre modo privado y retransmisión.
12. Copia un item con `Ctrl+C` y pulsa `F11`.
13. Confirma que aparece el mismo item que generaría `python main.py item`.
14. Reinicia Clanker y confirma que recuerda posición, tamaño, visibilidad, bloqueo y modo de capturas.

## Limitaciones actuales

- No hay price check real todavía.
- No hay consulta a POE2 Trade todavía.
- Voz queda reservada, no implementada en runtime estable.
- El modo mock no usa IA online.
- El overlay depende de soporte de Windows para excluirse de capturas; si no funciona, se avisa.
