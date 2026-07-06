# POE2 Assistant

Lee currencies de Path of Exile 2 desde pantalla usando OCR. Antes de leer currencies en vivo, valida visualmente que la pestana de currency esta abierta usando una zona grande: `currency_tab_full`.

Para items, la via recomendada es el texto exacto que POE2 copia al portapapeles con `Ctrl+C` mientras haces hover sobre un item. Ese texto trae item level, requisitos, defensas, sockets, modifiers, tiers y rangos sin usar OCR.

## 1. Preparar Entorno

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si no existe `.venv`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. Capturar Pantalla Base

Abre Path of Exile 2 con la pestana de currency visible.

```powershell
python main.py monitors
python main.py screenshot --monitor 1 --output data/inventario_currency.png
```

Usa otro `--monitor` o `--region x,y,w,h` si lo necesitas.

## 3. Calibrar Currencies

```powershell
python main.py calibrate --image data/inventario_currency.png --config data/config_zonas.json
```

Controles:

- Arrastrar raton: seleccionar zona.
- `ENTER`: guardar y avanzar.
- `SPACE`: saltar.
- `BACKSPACE`: volver atras.
- `D` o `R`: borrar/recalibrar zona.
- `ESC`: salir.

## 4. Calibrar Contexto

Marca una zona grande llamada `currency_tab_full`. Debe cubrir el panel completo de currency del stash: tabs superiores, grid de currency y fondo del panel. No marques una zona pequena de un numero o de un icono.

```powershell
python main.py calibrate-context --image data/inventario_currency.png --config data/context_zones.json
```

Genera la plantilla visual desde esa misma captura:

```powershell
python main.py build-context-templates --image data/inventario_currency.png --config data/context_zones.json --output-dir data/context_templates
```

Esto crea:

```text
data/context_zones.json
data/context_templates/currency_tab_full.png
```

## 4.1. Unificar Zonas

Para trabajar con un solo fichero de zonas, junta currencies, contexto e items en:

```text
data/zones.json
```

Comando:

```powershell
python main.py merge-zones --output data/zones.json --currency-config data/config_zonas.json --context-config data/context_zones.json --item-zones data/item_zones.json
```

Estructura:

```json
{
  "currency": {},
  "context": {},
  "items": {}
}
```

`assistant-live` usa `data/zones.json` automaticamente si existe. Los ficheros antiguos siguen funcionando para compatibilidad.

## 5. Ejecutar Currencies En Vivo

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --context-config data/context_zones.json --context-template-dir data/context_templates --output inventory_report.json --profile fast
```

Si cierras el inventario o cambias a otra pestana, el programa mostrara:

```text
esperando pestana de currency
```

Mientras espera, no ejecuta OCR y no modifica `inventory_report.json`. El ultimo resultado valido queda intacto.

## Escanear Item Desde Clipboard

Esta es la via principal para items. En POE2, haz hover sobre un item y pulsa `Ctrl+C`: el juego copia el item completo como texto.

Ese texto incluye:

- item class,
- rarity,
- item level,
- requisitos,
- defensas,
- sockets,
- modifiers,
- tiers,
- rangos de rolls.

### Uso Manual

1. Haz hover sobre el item en POE2.
2. Pulsa `Ctrl+C`.
3. Ejecuta:

```powershell
python main.py scan-copied-item --output item_report.json --raw-output copied_item.txt
```

Esto guarda:

- `copied_item.txt`: texto exacto copiado por POE2.
- `item_report.json`: JSON estructurado para futura busqueda en trade.

Tambien imprime una ficha legible en terminal con nombre, base, defensas, requisitos, sockets, modifiers, tiers y rangos.

Opciones utiles:

```powershell
python main.py scan-copied-item --print-raw
python main.py scan-copied-item --quiet
```

### Uso Automatico

Este comando espera unos segundos, envia `Ctrl+C` y parsea el item copiado:

```powershell
python main.py copy-hover-item --delay 3 --output item_report.json --raw-output copied_item.txt
```

Flujo:

1. Ejecuta el comando.
2. Cambia a POE2.
3. Pon el raton encima del item antes de que termine la cuenta atras.
4. El programa envia `Ctrl+C`, lee el clipboard y genera los ficheros.

Si quieres restaurar el portapapeles anterior despues de leer:

```powershell
python main.py copy-hover-item --delay 3 --restore-clipboard
```

Importante: estos comandos no usan OCR ni fallback visual para items.

## Items Por OCR (Legacy)

Estos comandos antiguos siguen existiendo para compatibilidad, pero no son la via recomendada para items. La lectura buena de items es por clipboard con `scan-copied-item` o `copy-hover-item`.

### Desde Imagen Fija

Coloca el raton encima del item, captura la pantalla y guarda la imagen:

```powershell
python main.py screenshot --monitor 1 --output data/item_tooltip.png
```

Luego escanea el tooltip:

```powershell
python main.py scan-item --image data/item_tooltip.png --output item_report.json --debug
```

Si la deteccion automatica del tooltip falla, puedes pasar una region manual:

```powershell
python main.py scan-item --image data/item_tooltip.png --tooltip-region 900,250,520,700 --output item_report.json --debug
```

### Directo Desde Pantalla

Coloca el raton encima del item para que el tooltip este visible y ejecuta:

```powershell
python main.py scan-hover-item --monitor 1 --output item_report.json --debug
```

Tambien acepta region manual de tooltip:

```powershell
python main.py scan-hover-item --monitor 1 --tooltip-region 900,250,520,700 --output item_report.json --debug
```

### Salida

El JSON contiene:

- `source`: origen, bbox del tooltip y confianza OCR.
- `item`: nombre, base type, rareza, requisitos, defensas, corrupted y modifiers.
- `trade_search_candidate`: borrador de filtros para futura busqueda en POE2 Trade.
- `raw`: texto OCR bruto y lineas limpias.

Los modifiers identificados tienen `stat_id` interno. Si aun no existe `trade_stat_id`, queda como `null`. Los modifiers no identificados van a `unmatched_modifiers`.

Con `--debug` se guarda:

```text
debug/item_tooltip/original_screen.png
debug/item_tooltip/screen_with_bbox.png
debug/item_tooltip/detected_tooltip.png
debug/item_tooltip/preprocessed.png
debug/item_tooltip/ocr_raw.txt
debug/item_tooltip/ocr_lines.txt
debug/item_tooltip/parse_debug.json
debug/item_tooltip/item_report.json
```

## Assistant Live: Currencies + Items Con ALT

`assistant-live` mantiene activo el lector de currencies y, ademas, permite leer items cuando mantienes `ALT` encima de un item dentro de una zona permitida.

Nota: la parte de items de `assistant-live` pertenece al flujo legacy por tooltip/OCR. Para items, usa preferiblemente `scan-copied-item` o `copy-hover-item`, que leen el texto exacto del portapapeles.

Primero captura una pantalla donde se vean las zonas que quieres permitir:

```powershell
python main.py screenshot --monitor 1 --output data/screen_items.png
```

Luego calibra las zonas de items:

```powershell
python main.py calibrate-item-zones --image data/screen_items.png --config data/item_zones.json
```

Zonas disponibles:

- `equipped_items_area`: zona donde estan los items equipados.
- `inventory_items_area`: inventario del personaje.
- `stash_items_area`: stash.

Cada zona es opcional. Puedes saltar una zona con `SPACE`. Estas zonas se guardan en `data/item_zones.json` y no se mezclan con `data/config_zonas.json` ni con `data/context_zones.json`.

Ejecutar el asistente general:

```powershell
python main.py assistant-live --monitor 1 --zones data/zones.json --context-template-dir data/context_templates --item-sources equipped --inventory-output inventory_report.json --item-output item_report.json --item-summary-output item_summary.txt --item-history-output item_history.jsonl --profile fast
```

Comportamiento:

- Las currencies se leen solo si `currency_tab_full` valida la pestana de currency.
- Si cierras el stash o cambias de pestana, no se actualiza `inventory_report.json`.
- Los items se leen solo cuando `ALT` esta pulsado.
- El raton debe estar dentro de una zona calibrada y permitida.
- Por defecto solo se leen items equipados: `--item-sources equipped`.
- Para permitir equipo, inventario y stash:

```powershell
python main.py assistant-live --monitor 1 --item-zones data/item_zones.json --item-sources equipped,inventory,stash
```

Tambien puedes usar:

```powershell
python main.py assistant-live --item-sources all
python main.py assistant-live --item-sources none
```

El JSON de item incluye metadata de origen:

```json
{
  "source": {
    "mode": "hover",
    "item_source": "equipped",
    "owned": true,
    "mouse_position": [1450, 320],
    "tooltip_bbox": [900, 250, 1420, 950],
    "ocr_confidence": 0.87
  }
}
```

Cada item detectado actualiza tres ficheros:

- `item_report.json`: ultimo item completo en JSON.
- `item_summary.txt`: ultimo item en formato legible.
- `item_history.jsonl`: historial de items detectados, una linea JSON por item.

Por defecto se guardan en la raiz del proyecto:

```text
C:\Users\felix\Documents\POE2 Assistant\item_report.json
C:\Users\felix\Documents\POE2 Assistant\item_summary.txt
C:\Users\felix\Documents\POE2 Assistant\item_history.jsonl
```

Si no aparece `item_report.json`, significa que todavia no se ha llegado a escanear ningun item. Mira la consola: si pulsas `ALT` fuera de zona o no se detecta tooltip, `assistant-live` ahora lo avisa.

Cuando detecta un item, la consola muestra una ficha resumida:

```text
================================================================
[12:34:10] ITEM EQUIPADO
----------------------------------------------------------------
Spirit Glance
Ancestral Tiara
rare | quality 20% | corrupted
Defensas: ES 401
Requisitos: Lvl 80, Int 115
----------------------------------------------------------------
Mods identificados:
  - T2 +120 to maximum Energy Shield [prefix, maximum_energy_shield, 84%]
  - T? +18% to Fire Resistance [suffix, fire_resistance, 84%]
Mods sin identificar:
  - 10% increased Rarity of Items found
----------------------------------------------------------------
OCR 87% | guardado en item_report.json
================================================================
```

Para evitar lecturas repetidas, `assistant-live` usa cooldown y hash del tooltip:

```powershell
python main.py assistant-live --item-scan-cooldown 1.0
```

Para aligerar currencies, `assistant-live` no ejecuta OCR de currencies en cada tick. Puedes ajustar:

```powershell
python main.py assistant-live --currency-scan-interval 1.5 --change-threshold 8 --profile fast
```

- `--currency-scan-interval`: cada cuantos segundos intenta leer currencies.
- `--change-threshold`: cuanto debe cambiar visualmente una ROI para releerla con OCR.
- `--profile fast`: usa menos variantes OCR y es el modo recomendado en vivo.

## Actualizar Datos Locales De POE2DB

El proyecto puede generar una base local en `data/game_data/` con bases de items y modifiers/tiers extraidos de PoE2DB. Estos datos se usaran en fases posteriores para mejorar `scan-item` y preparar busquedas de trade sin consultar webs durante cada escaneo.

```powershell
python tools/update_poe2_data.py --output data/game_data --cache data/cache/poe2db
```

El importador usa cache local. Si quieres forzar una descarga nueva:

```powershell
python tools/update_poe2_data.py --output data/game_data --cache data/cache/poe2db --refresh
```

Archivos generados:

- `data/game_data/bases/*.json`: bases por categoria.
- `data/game_data/mods/*.json`: modifiers y tiers parseados cuando PoE2DB los expone de forma fiable.
- `data/game_data/trade/stat_ids.json`: placeholder para ids reales de POE2 Trade.
- `data/game_data/sources.json`: paginas usadas y estado de cache/descarga.
- `data/game_data/index.json`: fecha, version del importador, conteos y warnings.

Si una tabla cambia o un dato no se puede leer con confianza, el script deja campos en `null` y anade un warning en `index.json` en vez de inventar valores.

## Comandos Utiles

Leer pantalla una sola vez:

```powershell
python main.py scan-screen --monitor 1 --config data/config_zonas.json --output inventory_report.json --profile fast
```

Leer imagen fija con debug OCR:

```powershell
python main.py scan --image data/inventario_currency.png --config data/config_zonas.json --output inventory_report.json --profile accurate --debug
```

Debug de contexto en live:

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --context-config data/context_zones.json --context-template-dir data/context_templates --context-debug --profile fast
```

Desactivar validacion de contexto:

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --disable-context-validation --profile fast
```

Usa esto solo para pruebas, porque sin validacion el programa puede leer zonas incorrectas si no estas en la pestana de currency.
