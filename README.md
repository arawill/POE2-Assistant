# POE2 Assistant

Lee currencies de Path of Exile 2 desde pantalla usando OCR. Antes de leer currencies en vivo, valida visualmente que la pestana de currency esta abierta usando una zona grande: `currency_tab_full`.

Tambien puede escanear el tooltip de un item en hover y generar un JSON preparado para una futura busqueda en POE2 Trade.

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

## 5. Ejecutar Currencies En Vivo

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --context-config data/context_zones.json --context-template-dir data/context_templates --output inventory_report.json --profile fast
```

Si cierras el inventario o cambias a otra pestana, el programa mostrara:

```text
esperando pestana de currency
```

Mientras espera, no ejecuta OCR y no modifica `inventory_report.json`. El ultimo resultado valido queda intacto.

## Escanear Item En Hover

Esta funcion es independiente del lector de currencies. No consulta POE2 Trade todavia: solo identifica el tooltip y genera `item_report.json` preparado para una futura busqueda.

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
