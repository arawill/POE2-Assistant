# POE2 Assistant

Lee currencies de Path of Exile 2 desde pantalla usando OCR. Antes de leer, valida visualmente que la pestaña de currency esta abierta usando una unica zona grande: `currency_tab_full`.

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

Abre Path of Exile 2 con la pestaña de currency visible.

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

Marca una zona grande llamada `currency_tab_full`. Debe cubrir el panel completo de currency del stash: tabs superiores, grid de currency y fondo del panel. No marques una zona pequeña de un numero o de un icono.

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

## 5. Ejecutar En Vivo

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --context-config data/context_zones.json --context-template-dir data/context_templates --output inventory_report.json --profile fast
```

Si cierras el inventario o cambias a otra pestaña, el programa mostrara:

```text
esperando pestaña de currency
```

Mientras espera, no ejecuta OCR y no modifica `inventory_report.json`. El ultimo resultado valido queda intacto.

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

Usa esto solo para pruebas, porque sin validacion el programa puede leer zonas incorrectas si no estas en la pestaña de currency.
