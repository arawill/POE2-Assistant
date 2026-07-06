# POE2 Assistant

Lee cantidades de currency de Path of Exile 2 usando ROIs calibradas y OCR.

## 1. Preparar entorno

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si no tienes el entorno virtual creado:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. Calibrar

Primero crea una captura base de tu pantalla:

```powershell
python main.py monitors
python main.py screenshot --monitor 1 --output data/inventario.png
```

Despues abre el calibrador:

```powershell
python main.py calibrate --image data/inventario.png --config data/config_zonas.json
```

Controles:

- Arrastrar raton: seleccionar zona.
- `ENTER`: guardar y avanzar.
- `SPACE`: saltar.
- `BACKSPACE`: volver atras.
- `D` o `R`: borrar/recalibrar zona.
- `ESC`: salir.

## 3. Ejecutar

Lectura en tiempo real, sin overlay:

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --output inventory_report.json --profile fast
```

Leer pantalla una sola vez:

```powershell
python main.py scan-screen --monitor 1 --config data/config_zonas.json --output inventory_report.json --profile fast
```

Leer una imagen fija:

```powershell
python main.py scan --image data/inventario.png --config data/config_zonas.json --output inventory_report.json --profile accurate --debug
```

El resultado se guarda en `inventory_report.json`.

## Nota Sobre Regiones

Si usas `--region`, usa exactamente la misma region al capturar, calibrar y ejecutar:

```powershell
python main.py screenshot --region 0,0,1920,1080 --output data/inventario.png
python main.py live --region 0,0,1920,1080 --config data/config_zonas.json --output inventory_report.json --profile fast
```

`--profile fast` es el recomendado para tiempo real. Usa `--profile accurate --debug` solo para revisar fallos de OCR.
