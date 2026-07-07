# Clanker - POE2 Assistant

Clanker es un asistente local para Path of Exile 2. Combina lectura de currencies por OCR, lectura exacta de items desde el portapapeles de POE2, overlay transparente, chat de Clanker y una arquitectura preparada para voz, memoria y herramientas locales.

Clanker no juega por ti. No pulsa botones del juego, no compra, no vende, no craftea y no toma decisiones. Observa, resume, recomienda y deja la decision final al jugador.

## Requisitos

Windows recomendado.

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

## Configuracion

El fichero principal es:

```text
data/clanker_settings.json
```

Para usar IA real:

```powershell
copy .env.example .env
```

Edita `.env` y define:

```text
OPENAI_API_KEY=tu_clave
```

Sin API key, Clanker arranca con proveedor mock y muestra `IA no configurada`.

## Iniciar Clanker

Modo recomendado de prueba:

```powershell
python main.py clanker --mock-ai
```

Opciones:

```powershell
python main.py clanker --overlay
python main.py clanker --no-overlay
python main.py clanker --voice
python main.py clanker --no-voice
python main.py clanker --mock-ai
python main.py clanker --monitor 1
python main.py clanker --debug
```

Atajos iniciales:

- `Shift + Espacio`: mostrar u ocultar completamente el overlay.
- `F8`: bloquear/desbloquear interaccion con el overlay.
- `F9`: reservado para voz; no cambia estados mientras la voz no este activa.
- `F10`: mostrar/ocultar solo el chat.
- `F11`: analizar el item actualmente copiado en el portapapeles.
- `ESC`: cerrar panel interactivo.

## Currencies

Calibrar:

```powershell
python main.py screenshot --monitor 1 --output data/inventario_currency.png
python main.py calibrate --image data/inventario_currency.png --config data/config_zonas.json
python main.py calibrate-context --image data/inventario_currency.png --config data/context_zones.json
python main.py build-context-templates --image data/inventario_currency.png --config data/context_zones.json --output-dir data/context_templates
python main.py merge-zones --output data/zones.json --currency-config data/config_zonas.json --context-config data/context_zones.json --item-zones data/item_zones.json
```

Leer en vivo:

```powershell
python main.py live --monitor 1 --config data/config_zonas.json --context-config data/context_zones.json --context-template-dir data/context_templates --output inventory_report.json --profile fast
```

Clanker tambien inicia un sensor de currencies si `python main.py clanker` puede acceder a pantalla y contexto.

## Items Desde Clipboard

La via principal de items no usa OCR. En POE2, haz hover sobre un item y pulsa `Ctrl+C`. El juego copia texto exacto con item class, rareza, item level, requisitos, defensas, sockets, modifiers, tiers y rangos.

Leer item ya copiado:

```powershell
python main.py scan-copied-item --output item_report.json --raw-output copied_item.txt
```

Copiar automaticamente tras cuenta atras:

```powershell
python main.py copy-hover-item --delay 3 --output item_report.json --raw-output copied_item.txt
```

Diagnosticar parser:

```powershell
python main.py debug-copied-item --output debug/copied_item_parse.json
```

El parser conserva modifiers desconocidos, multilínea y desecrated aunque no existan en la base local. Cuando un dato no se puede determinar queda como `null`, `unknown` o advertencia.

## Overlay

El overlay es transparente, sin bordes y always-on-top. Usa hotkeys globales de Windows, por lo que `Shift + Espacio`, `F8`, `F10` y `F11` funcionan aunque Path of Exile 2 tenga el foco.

Estados:

- Visible + bloqueado: el overlay es click-through y no bloquea el juego.
- Visible + desbloqueado: se puede hacer clic, escribir en el chat y moverlo desde la barra superior.
- Oculto: la ventana desaparece completamente, pero `Shift + Espacio` sigue funcionando para mostrarla otra vez.

Al desbloquearlo aparece una barra superior:

```text
CLANKER - arrastrar para mover
```

La posicion, tamano, visibilidad y bloqueo se guardan en `data/clanker_settings.json`.

En Windows, Clanker intenta aplicar `SetWindowDisplayAffinity` con `WDA_EXCLUDEFROMCAPTURE` para que el overlay no aparezca dentro de las capturas usadas por el OCR. Si la exclusion falla y el overlay se solapa con las zonas de currency/contexto de `data/zones.json`, Clanker pausa la lectura de currencies, conserva la ultima lectura valida y no sobrescribe `inventory_report.json`.

Muestra:

- estado de Clanker,
- currencies principales,
- ultimo item copiado,
- modifiers y tiers,
- desecrated destacados,
- chat,
- notificaciones.

## IA y Herramientas

Clanker usa una capa desacoplada:

- proveedor mock sin API key,
- proveedor OpenAI si existe `OPENAI_API_KEY`,
- herramientas locales read-only.

Herramientas iniciales:

- currencies actuales,
- ultimo item,
- items recientes,
- estado completo,
- busqueda local en mods,
- ajustes de Clanker,
- notificaciones de overlay.

Las herramientas no automatizan POE2.

## Voz

La primera capa de voz existe como controlador seguro y configurable. Por defecto esta desactivada:

```json
"voice": {
  "enabled": false,
  "mode": "push_to_talk",
  "voice": "cedar"
}
```

No se guarda audio por defecto. La integracion de audio real queda aislada en `poe2_assistant/voice/`.

## Privacidad

Procesamiento local:

- OCR de currencies.
- Clipboard de items validos.
- Estado local.
- Memoria SQLite local.

Se envia al proveedor de IA solo el contexto resumido que el chat necesita. No se envian capturas completas ni audio por defecto. No guardes claves reales en el repositorio.

## Comandos Legacy

Siguen existiendo por compatibilidad:

```powershell
python main.py scan
python main.py scan-screen
python main.py live
python main.py calibrate
python main.py calibrate-context
python main.py build-context-templates
python main.py scan-item
python main.py scan-hover-item
python main.py assistant-live
```

`scan-item`, `scan-hover-item` y la parte de items de `assistant-live` son legacy OCR. Para items usa clipboard.

## Datos Locales POE2DB

Actualizar datos:

```powershell
python tools/update_poe2_data.py --output data/game_data --cache data/cache/poe2db
```

El importador usa cache local y no inventa datos. Si algo no se parsea, queda en `null` o se registra warning.

## Tests

```powershell
python -m pytest -v
python -m compileall main.py poe2_assistant
python main.py --help
python main.py clanker --help
```

Las pruebas de audio, pantalla y red deben usar mocks.

## Validacion Manual Del Overlay

1. Abre Path of Exile 2.
2. Abre la pestana de currency.
3. Ejecuta:

```powershell
python main.py clanker --mock-ai --monitor 1 --debug
```

4. Comprueba que las currencies coinciden con el juego.
5. Pulsa `Shift + Espacio` con POE2 enfocado y confirma que el overlay desaparece.
6. Pulsa otra vez `Shift + Espacio` y confirma que reaparece en la misma posicion.
7. Pulsa `F8`, muevelo desde la barra superior y escribe en el chat.
8. Pulsa `F8` otra vez y confirma que los clics atraviesan la ventana.
9. Reinicia Clanker y confirma que recuerda posicion, tamano, visibilidad y bloqueo.
10. Coloca el overlay sobre la zona de currency. Si Windows permite excluirlo de captura, no debe alterar los valores. Si no lo permite, Clanker debe pausar el OCR y conservar la ultima lectura valida.
11. Ocultalo con `Shift + Espacio` y confirma que la lectura vuelve a continuar correctamente.

## Documentacion

- [Arquitectura](docs/ARCHITECTURE.md)
- [Voz](docs/VOICE.md)
- [Parser de items](docs/ITEM_PARSER.md)
- [Privacidad](docs/PRIVACY.md)

## Limitaciones Actuales

- El proveedor mock no consulta precios reales.
- La voz real esta preparada por interfaces, pero el modo estable inicial es control de estado/push-to-talk.
- No hay consulta directa a POE2 Trade todavia.
- No se automatiza ninguna accion dentro del juego.
