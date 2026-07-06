# POE2 Assistant

Asistente Python para leer cantidades de currency de Path of Exile 2 desde una imagen fija. El flujo actual es deliberadamente simple:

```text
imagen fija -> ROIs calibradas -> OCR -> inventory_report.json
```

No hay overlay, captura en tiempo real ni GUI de resultados todavía.

## Instalacion en Windows

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si usas GPU, instala la variante de Paddle que corresponda a tu CUDA siguiendo la documentacion oficial de PaddlePaddle. Con CPU, `paddlepaddle` es suficiente.

## Calibrar zonas

```powershell
python main.py calibrate --image data/inventario.png --config data/config_zonas.json
```

Controles del calibrador:

- Arrastra con el raton para seleccionar la ROI de la currency actual.
- `ENTER`: guardar y avanzar.
- `SPACE` o flecha derecha: saltar.
- `BACKSPACE`, `P` o flecha izquierda: volver atras.
- `D` o `R`: borrar la ROI actual para recalibrarla.
- `ESC` o `Q`: salir.

La configuracion se guarda automaticamente tras cada seleccion o borrado.

## Escanear inventario

```powershell
python main.py scan --image data/inventario.png --config data/config_zonas.json --output inventory_report.json
```

Tambien puedes usar la API desde Python:

```python
from poe2_assistant import leer_inventario

resultado = leer_inventario(
    image_path="data/inventario.png",
    config_path="data/config_zonas.json",
    output_path="inventory_report.json",
    debug=True,
)
```

## Debug OCR

Activa debug con:

```powershell
python main.py scan --image data/inventario.png --config data/config_zonas.json --output inventory_report.json --debug
```

Se guarda:

- `debug/debug_report.json`: resumen por currency con resultado final, metodo ganador, texto bruto, confianza y todos los intentos.
- `debug/<currency>/roi_original.png`: ROI completa calibrada.
- `debug/<currency>/amount_region.png`: recorte superior donde se espera el numero.
- `debug/<currency>/preprocessed_<metodo>.png`: cada variante probada.

## Interpretar `inventory_report.json`

El JSON final contiene un entero por currency calibrada:

```json
{
    "exalted_orb": 575,
    "chaos_orb": 142
}
```

Si una currency falla, revisa en `debug/debug_report.json` que metodo gano, que texto bruto devolvio PaddleOCR y compara las imagenes preprocesadas. Normalmente conviene:

- Recalibrar la ROI si el numero queda cortado.
- Asegurarse de que el recorte incluye la parte superior del icono donde aparece la cantidad.
- Probar una captura con mejor nitidez o sin escalado raro del sistema.
- Mirar si hay ruido pequeno pegado al numero; las variantes `*_aggressive` intentan eliminarlo sin deformar digitos.

## Scripts compatibles

Los scripts antiguos siguen disponibles:

```powershell
python scanner.py
python calibrador.py
```

La entrada recomendada para nuevos usos es `main.py`.
