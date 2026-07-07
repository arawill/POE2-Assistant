from __future__ import annotations

from poe2_assistant.runtime_flags import configure_runtime_flags

configure_runtime_flags()

import argparse
import json
import time

from poe2_assistant.assistant_live import AssistantLive
from poe2_assistant.calibrator import (
    run_calibrator,
    run_context_calibrator,
    run_item_zones_calibrator,
)
from poe2_assistant.context_validator import build_context_templates
from poe2_assistant.inventory_reader import InventoryReader, leer_inventario
from poe2_assistant.item_clipboard_parser import debug_parse_clipboard_item
from poe2_assistant.item_clipboard_reader import (
    copy_hovered_item,
    read_current_clipboard,
    require_valid_clipboard_item,
)
from poe2_assistant.item_report_printer import print_clipboard_item_report
from poe2_assistant.item_scanner import ItemScanner
from poe2_assistant.item_summary import format_item_summary
from poe2_assistant.live_scanner import LiveInventoryScanner
from poe2_assistant.screen_capture import ScreenCapture, list_monitors, parse_region
from poe2_assistant.zones_config import merge_zone_files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="POE2 Assistant")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan = subparsers.add_parser("scan", help="Escanear una imagen fija de inventario")
    scan.add_argument("--image", default="data/inventario.png", help="Ruta de la imagen")
    scan.add_argument("--config", default="data/config_zonas.json", help="Ruta de ROIs")
    scan.add_argument("--output", default="inventory_report.json", help="JSON de salida")
    scan.add_argument("--debug", action="store_true", help="Guardar imagenes e informe debug")
    scan.add_argument("--debug-dir", default="debug", help="Directorio de debug")
    scan.add_argument("--gpu", action="store_true", help="Usar GPU si PaddleOCR/Paddle lo soportan")
    scan.add_argument(
        "--profile",
        choices=["fast", "balanced", "accurate"],
        default="accurate",
        help="Cantidad de variantes OCR a probar",
    )

    calibrate = subparsers.add_parser("calibrate", help="Calibrar zonas de currencies")
    calibrate.add_argument("--image", default="data/inventario.png", help="Ruta de la imagen")
    calibrate.add_argument("--config", default="data/config_zonas.json", help="Ruta de ROIs")
    calibrate.add_argument(
        "--windowed",
        action="store_true",
        help="Abrir el calibrador en ventana en vez de pantalla completa",
    )

    calibrate_context = subparsers.add_parser(
        "calibrate-context",
        help="Calibrar la zona visual currency_tab_full",
    )
    calibrate_context.add_argument(
        "--image",
        default="data/inventario.png",
        help="Captura valida con la pestaña de currency abierta",
    )
    calibrate_context.add_argument(
        "--config",
        default="data/context_zones.json",
        help="Ruta de zonas de contexto",
    )
    calibrate_context.add_argument(
        "--windowed",
        action="store_true",
        help="Abrir el calibrador en ventana en vez de pantalla completa",
    )

    calibrate_item_zones = subparsers.add_parser(
        "calibrate-item-zones",
        help="Calibrar zonas permitidas para items en hover",
    )
    calibrate_item_zones.add_argument(
        "--image",
        default="data/screen_items.png",
        help="Captura donde se vean equipo, inventario o stash",
    )
    calibrate_item_zones.add_argument(
        "--config",
        default="data/item_zones.json",
        help="Ruta de zonas de items",
    )
    calibrate_item_zones.add_argument(
        "--windowed",
        action="store_true",
        help="Abrir el calibrador en ventana en vez de pantalla completa",
    )

    build_context = subparsers.add_parser(
        "build-context-templates",
        help="Guardar la plantilla visual currency_tab_full",
    )
    build_context.add_argument(
        "--image",
        default="data/inventario.png",
        help="Captura valida con la pestaña de currency abierta",
    )
    build_context.add_argument(
        "--config",
        default="data/context_zones.json",
        help="Ruta de zonas de contexto",
    )
    build_context.add_argument(
        "--output-dir",
        default="data/context_templates",
        help="Directorio donde guardar plantillas",
    )

    merge_zones = subparsers.add_parser(
        "merge-zones",
        help="Juntar zonas de currency, contexto e items en data/zones.json",
    )
    merge_zones.add_argument("--output", default="data/zones.json", help="JSON unificado de salida")
    merge_zones.add_argument("--currency-config", default="data/config_zonas.json")
    merge_zones.add_argument("--context-config", default="data/context_zones.json")
    merge_zones.add_argument("--item-zones", default="data/item_zones.json")

    subparsers.add_parser("monitors", help="Listar monitores detectados por MSS")

    currencies = subparsers.add_parser(
        "currencies",
        help="Principal: leer currencies en vivo sin overlay",
    )
    currencies.add_argument("--config", default="data/zones.json", help="Ruta de ROIs o zonas unificadas")
    currencies.add_argument("--output", default="inventory_report.json", help="JSON de salida")
    currencies.add_argument("--monitor", type=int, default=1, help="Monitor MSS: 1 es el primero")
    currencies.add_argument("--region", help="Region x,y,w,h relativa al escritorio")
    currencies.add_argument("--interval", type=float, default=0.75, help="Segundos entre capturas")
    currencies.add_argument("--change-threshold", type=float, default=2.5)
    currencies.add_argument("--profile", choices=["fast", "balanced", "accurate"], default="fast")
    currencies.add_argument("--gpu", action="store_true")
    currencies.add_argument("--disable-context-validation", action="store_true")

    currencies_image = subparsers.add_parser(
        "currencies-image",
        help="Principal: leer currencies desde una imagen fija",
    )
    currencies_image.add_argument("image", nargs="?", default="data/inventario.png")
    currencies_image.add_argument("--config", default="data/zones.json", help="Ruta de ROIs o zonas unificadas")
    currencies_image.add_argument("--output", default="inventory_report.json", help="JSON de salida")
    currencies_image.add_argument("--debug", action="store_true")
    currencies_image.add_argument("--debug-dir", default="debug")
    currencies_image.add_argument("--profile", choices=["fast", "balanced", "accurate"], default="accurate")
    currencies_image.add_argument("--gpu", action="store_true")

    item = subparsers.add_parser(
        "item",
        help="Principal: leer el item ya copiado con Ctrl+C",
    )
    item.add_argument("--output", default="item_report.json")
    item.add_argument("--raw-output", default="copied_item.txt")
    item.add_argument("--mods-dir", default="data/mods")
    item.add_argument("--base-types", default="data/items/base_types.json")
    item.add_argument("--quiet", action="store_true")
    item.add_argument("--print-raw", action="store_true")

    item_hover = subparsers.add_parser(
        "item-hover",
        help="Principal: esperar, copiar el item en hover y parsearlo",
    )
    item_hover.add_argument("--delay", type=float, default=3.0)
    item_hover.add_argument("--restore-clipboard", action="store_true")
    item_hover.add_argument("--copy-timeout", type=float, default=1.0)
    item_hover.add_argument("--output", default="item_report.json")
    item_hover.add_argument("--raw-output", default="copied_item.txt")
    item_hover.add_argument("--mods-dir", default="data/mods")
    item_hover.add_argument("--base-types", default="data/items/base_types.json")
    item_hover.add_argument("--quiet", action="store_true")
    item_hover.add_argument("--print-raw", action="store_true")

    diagnose = subparsers.add_parser("diagnose", help="Principal: diagnostico rapido de Clanker")
    diagnose.add_argument("--monitor", type=int, default=None)

    screenshot = subparsers.add_parser("screenshot", help="Guardar captura de pantalla")
    screenshot.add_argument("--output", default="data/inventario.png", help="PNG de salida")
    screenshot.add_argument("--monitor", type=int, default=1, help="Monitor MSS: 1 es el primero")
    screenshot.add_argument("--region", help="Region x,y,w,h relativa al escritorio")

    scan_screen = subparsers.add_parser("scan-screen", help="Escanear una captura actual de pantalla")
    scan_screen.add_argument("--config", default="data/config_zonas.json", help="Ruta de ROIs")
    scan_screen.add_argument("--output", default="inventory_report.json", help="JSON de salida")
    scan_screen.add_argument("--monitor", type=int, default=1, help="Monitor MSS: 1 es el primero")
    scan_screen.add_argument("--region", help="Region x,y,w,h relativa al escritorio")
    scan_screen.add_argument("--debug", action="store_true", help="Guardar imagenes e informe debug")
    scan_screen.add_argument("--debug-dir", default="debug", help="Directorio de debug")
    scan_screen.add_argument("--gpu", action="store_true", help="Usar GPU si PaddleOCR/Paddle lo soportan")
    scan_screen.add_argument(
        "--profile",
        choices=["fast", "balanced", "accurate"],
        default="fast",
        help="Cantidad de variantes OCR a probar",
    )

    scan_item = subparsers.add_parser("scan-item", help="LEGACY OCR: escanear tooltip de item desde una imagen")
    scan_item.add_argument("--image", default="data/item_tooltip.png", help="Imagen con tooltip visible")
    scan_item.add_argument("--output", default="item_report.json", help="JSON de salida")
    scan_item.add_argument("--debug", action="store_true", help="Guardar debug del tooltip")
    scan_item.add_argument("--debug-dir", default="debug/item_tooltip", help="Directorio de debug")
    scan_item.add_argument("--gpu", action="store_true", help="Usar GPU si PaddleOCR/Paddle lo soportan")
    scan_item.add_argument(
        "--profile",
        choices=["fast", "balanced", "accurate"],
        default="balanced",
        help="Reservado para perfiles OCR futuros",
    )
    scan_item.add_argument("--mods-dir", default="data/mods", help="Directorio de base local de mods")
    scan_item.add_argument(
        "--base-types",
        default="data/items/base_types.json",
        help="JSON local de base types",
    )
    scan_item.add_argument(
        "--tooltip-region",
        help="ROI manual del tooltip en formato x,y,w,h si la deteccion falla",
    )

    scan_hover_item = subparsers.add_parser(
        "scan-hover-item",
        help="LEGACY OCR: capturar pantalla y escanear el item bajo hover",
    )
    scan_hover_item.add_argument("--monitor", type=int, default=1, help="Monitor MSS: 1 es el primero")
    scan_hover_item.add_argument("--region", help="Region de captura x,y,w,h relativa al escritorio")
    scan_hover_item.add_argument("--output", default="item_report.json", help="JSON de salida")
    scan_hover_item.add_argument("--debug", action="store_true", help="Guardar debug del tooltip")
    scan_hover_item.add_argument("--debug-dir", default="debug/item_tooltip", help="Directorio de debug")
    scan_hover_item.add_argument("--gpu", action="store_true", help="Usar GPU si PaddleOCR/Paddle lo soportan")
    scan_hover_item.add_argument(
        "--profile",
        choices=["fast", "balanced", "accurate"],
        default="balanced",
        help="Reservado para perfiles OCR futuros",
    )
    scan_hover_item.add_argument("--mods-dir", default="data/mods", help="Directorio de base local de mods")
    scan_hover_item.add_argument(
        "--base-types",
        default="data/items/base_types.json",
        help="JSON local de base types",
    )
    scan_hover_item.add_argument(
        "--tooltip-region",
        help="ROI manual del tooltip en formato x,y,w,h si la deteccion falla",
    )

    scan_copied_item = subparsers.add_parser(
        "scan-copied-item",
        help="Leer y parsear un item ya copiado con Ctrl+C en POE2",
    )
    scan_copied_item.add_argument("--output", default="item_report.json", help="JSON de salida")
    scan_copied_item.add_argument(
        "--raw-output",
        default="copied_item.txt",
        help="TXT donde guardar el texto exacto del portapapeles",
    )
    scan_copied_item.add_argument("--mods-dir", default="data/mods", help="Directorio de base local de mods")
    scan_copied_item.add_argument(
        "--base-types",
        default="data/items/base_types.json",
        help="JSON local de base types",
    )
    scan_copied_item.add_argument("--quiet", action="store_true", help="No imprimir resumen bonito")
    scan_copied_item.add_argument("--print-raw", action="store_true", help="Imprimir tambien el texto raw")

    copy_hover_item = subparsers.add_parser(
        "copy-hover-item",
        help="Esperar, enviar Ctrl+C al item en hover y parsear el clipboard",
    )
    copy_hover_item.add_argument("--delay", type=float, default=3.0, help="Segundos antes de enviar Ctrl+C")
    copy_hover_item.add_argument(
        "--restore-clipboard",
        action="store_true",
        help="Restaurar el portapapeles anterior tras leer el item",
    )
    copy_hover_item.add_argument(
        "--copy-timeout",
        type=float,
        default=1.0,
        help="Segundos maximos esperando a que cambie el clipboard",
    )
    copy_hover_item.add_argument("--output", default="item_report.json", help="JSON de salida")
    copy_hover_item.add_argument(
        "--raw-output",
        default="copied_item.txt",
        help="TXT donde guardar el texto exacto del portapapeles",
    )
    copy_hover_item.add_argument("--mods-dir", default="data/mods", help="Directorio de base local de mods")
    copy_hover_item.add_argument(
        "--base-types",
        default="data/items/base_types.json",
        help="JSON local de base types",
    )
    copy_hover_item.add_argument("--quiet", action="store_true", help="No imprimir resumen bonito")
    copy_hover_item.add_argument("--print-raw", action="store_true", help="Imprimir tambien el texto raw")

    debug_copied_item = subparsers.add_parser(
        "debug-copied-item",
        help="Guardar diagnostico detallado del item copiado en el portapapeles",
    )
    debug_copied_item.add_argument(
        "--output",
        default="debug/copied_item_parse.json",
        help="JSON de diagnostico de parser",
    )
    debug_copied_item.add_argument("--mods-dir", default="data/mods", help="Directorio de base local de mods")
    debug_copied_item.add_argument(
        "--base-types",
        default="data/items/base_types.json",
        help="JSON local de base types",
    )

    live = subparsers.add_parser("live", help="Leer pantalla en bucle sin overlay")
    live.add_argument("--config", default="data/config_zonas.json", help="Ruta de ROIs")
    live.add_argument("--output", default="inventory_report.json", help="JSON de salida")
    live.add_argument("--monitor", type=int, default=1, help="Monitor MSS: 1 es el primero")
    live.add_argument("--region", help="Region x,y,w,h relativa al escritorio")
    live.add_argument("--interval", type=float, default=0.75, help="Segundos entre capturas")
    live.add_argument(
        "--change-threshold",
        type=float,
        default=2.5,
        help="Diferencia media de pixeles para releer una ROI",
    )
    live.add_argument("--gpu", action="store_true", help="Usar GPU si PaddleOCR/Paddle lo soportan")
    live.add_argument(
        "--context-config",
        default="data/context_zones.json",
        help="Ruta de zonas visuales de contexto",
    )
    live.add_argument(
        "--context-template-dir",
        default="data/context_templates",
        help="Directorio de plantillas visuales de contexto",
    )
    live.add_argument(
        "--context-threshold",
        type=float,
        default=0.80,
        help="Score minimo para validar currency_tab_full",
    )
    live.add_argument(
        "--disable-context-validation",
        action="store_true",
        help="Ejecutar live sin proteger contra pestaña incorrecta",
    )
    live.add_argument(
        "--context-debug",
        action="store_true",
        help="Guardar recorte y diff de contexto en debug/context",
    )
    live.add_argument(
        "--profile",
        choices=["fast", "balanced", "accurate"],
        default="fast",
        help="Cantidad de variantes OCR a probar cuando una ROI cambia",
    )

    assistant_live = subparsers.add_parser(
        "assistant-live",
        help="Modo vivo general: currencies + items en hover con ALT",
    )
    assistant_live.add_argument("--monitor", type=int, default=1, help="Monitor MSS: 1 es el primero")
    assistant_live.add_argument("--region", help="Region de captura x,y,w,h relativa al escritorio")
    assistant_live.add_argument("--interval", type=float, default=0.20, help="Segundos entre ticks")
    assistant_live.add_argument(
        "--zones",
        default="data/zones.json",
        help="JSON unificado con secciones currency/context/items",
    )
    assistant_live.add_argument(
        "--currency-scan-interval",
        type=float,
        default=1.5,
        help="Segundos minimos entre lecturas de currencies",
    )
    assistant_live.add_argument(
        "--currency-config",
        default="data/config_zonas.json",
        help="Ruta de ROIs de currencies",
    )
    assistant_live.add_argument(
        "--context-config",
        default="data/context_zones.json",
        help="Ruta de zona currency_tab_full",
    )
    assistant_live.add_argument(
        "--context-template-dir",
        default="data/context_templates",
        help="Directorio de plantilla currency_tab_full",
    )
    assistant_live.add_argument(
        "--context-threshold",
        type=float,
        default=0.80,
        help="Score minimo para validar currency_tab_full",
    )
    assistant_live.add_argument(
        "--disable-context-validation",
        action="store_true",
        help="Ejecutar currencies sin validar currency_tab_full",
    )
    assistant_live.add_argument(
        "--inventory-output",
        default="inventory_report.json",
        help="JSON de salida de currencies",
    )
    assistant_live.add_argument(
        "--item-zones",
        default="data/item_zones.json",
        help="Ruta de zonas permitidas para items",
    )
    assistant_live.add_argument(
        "--item-sources",
        default="equipped",
        help="Fuentes permitidas: equipped, inventory, stash, all, none",
    )
    assistant_live.add_argument(
        "--item-output",
        default="item_report.json",
        help="JSON de salida de item",
    )
    assistant_live.add_argument(
        "--item-summary-output",
        default="item_summary.txt",
        help="TXT con el ultimo resumen bonito de item",
    )
    assistant_live.add_argument(
        "--item-history-output",
        default="item_history.jsonl",
        help="Historial JSONL de items detectados",
    )
    assistant_live.add_argument("--mods-dir", default="data/mods", help="Directorio de base local de mods")
    assistant_live.add_argument(
        "--base-types",
        default="data/items/base_types.json",
        help="JSON local de base types",
    )
    assistant_live.add_argument(
        "--item-scan-cooldown",
        type=float,
        default=1.0,
        help="Segundos minimos entre escaneos de item",
    )
    assistant_live.add_argument(
        "--tooltip-region",
        help="ROI manual del tooltip en formato x,y,w,h si la deteccion falla",
    )
    assistant_live.add_argument(
        "--change-threshold",
        type=float,
        default=8.0,
        help="Diferencia media para releer una ROI de currency",
    )
    assistant_live.add_argument(
        "--disable-currency-watch",
        action="store_true",
        help="Desactivar lectura de currencies",
    )
    assistant_live.add_argument(
        "--disable-item-watch",
        action="store_true",
        help="Desactivar lectura de items con ALT",
    )
    assistant_live.add_argument("--debug", action="store_true", help="Guardar debug de contexto/item")
    assistant_live.add_argument("--debug-dir", default="debug/assistant_live", help="Directorio de debug")
    assistant_live.add_argument("--gpu", action="store_true", help="Usar GPU si PaddleOCR/Paddle lo soportan")
    assistant_live.add_argument(
        "--profile",
        choices=["fast", "balanced", "accurate"],
        default="fast",
        help="Perfil OCR para currencies",
    )

    clanker = subparsers.add_parser("clanker", help="Iniciar Clanker con sensores, overlay y chat")
    clanker.add_argument("--overlay", dest="overlay", action="store_true", default=True)
    clanker.add_argument("--no-overlay", dest="overlay", action="store_false")
    clanker.add_argument("--voice", dest="voice", action="store_true", default=None)
    clanker.add_argument("--no-voice", dest="voice", action="store_false")
    clanker.add_argument("--mock-ai", action="store_true", help="Usar proveedor IA mock aunque haya API key")
    clanker.add_argument("--monitor", type=int, default=None, help="Monitor MSS: 1 es el primero; si se omite, se intenta detectar POE2")
    clanker.add_argument("--region", help="Region de captura x,y,w,h relativa al escritorio")
    clanker.add_argument("--debug", action="store_true", help="Activar logs/debug")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        if args.command == "scan":
            result = leer_inventario(
                image_path=args.image,
                config_path=args.config,
                output_path=args.output,
                debug=args.debug,
                debug_dir=args.debug_dir,
                use_gpu=args.gpu,
                ocr_profile=args.profile,
            )
            print()
            print("==============================")
            print("REPORTE FINAL")
            print("==============================")
            print(json.dumps(result, indent=4, ensure_ascii=False))
            print()
            print(f"Reporte guardado en {args.output}")
            if args.debug:
                print(f"Debug guardado en {args.debug_dir}")
        elif args.command == "calibrate":
            run_calibrator(
                image_path=args.image,
                config_path=args.config,
                fullscreen=not args.windowed,
            )
        elif args.command == "calibrate-context":
            run_context_calibrator(
                image_path=args.image,
                config_path=args.config,
                fullscreen=not args.windowed,
            )
        elif args.command == "calibrate-item-zones":
            run_item_zones_calibrator(
                image_path=args.image,
                config_path=args.config,
                fullscreen=not args.windowed,
            )
        elif args.command == "build-context-templates":
            saved = build_context_templates(
                image_path=args.image,
                config_path=args.config,
                output_dir=args.output_dir,
            )
            print("Plantillas de contexto guardadas:")
            for name, path in saved.items():
                print(f"{name}: {path}")
        elif args.command == "merge-zones":
            payload = merge_zone_files(
                output_path=args.output,
                currency_config=args.currency_config,
                context_config=args.context_config,
                item_zones=args.item_zones,
            )
            print(f"Zonas unificadas guardadas en {args.output}")
            print(
                "Secciones: "
                f"currency={len(payload['currency'])}, "
                f"context={len(payload['context'])}, "
                f"items={len(payload['items'])}"
            )
        elif args.command == "monitors":
            for index, monitor in enumerate(list_monitors()):
                name = monitor.get("name", "")
                print(
                    f"{index}: left={monitor['left']} top={monitor['top']} "
                    f"width={monitor['width']} height={monitor['height']} {name}"
                )
        elif args.command == "screenshot":
            capture = ScreenCapture(
                monitor=args.monitor,
                region=parse_region(args.region),
            )
            path = capture.save(args.output)
            print(f"Captura guardada en {path}")
        elif args.command == "scan-screen":
            capture = ScreenCapture(
                monitor=args.monitor,
                region=parse_region(args.region),
            )
            reader = InventoryReader(
                config_path=args.config,
                debug=args.debug,
                debug_dir=args.debug_dir,
                use_gpu=args.gpu,
                ocr_profile=args.profile,
            )
            result = reader.scan_image(
                image=capture.grab(),
                output_path=args.output,
                verbose=True,
            )
            print()
            print("==============================")
            print("REPORTE FINAL")
            print("==============================")
            print(json.dumps(result, indent=4, ensure_ascii=False))
            print()
            print(f"Reporte guardado en {args.output}")
        elif args.command == "currencies":
            scanner = LiveInventoryScanner(
                config_path=args.config,
                output_path=args.output,
                monitor=args.monitor,
                region=parse_region(args.region),
                interval=args.interval,
                change_threshold=args.change_threshold,
                ocr_profile=args.profile,
                use_gpu=args.gpu,
                disable_context_validation=args.disable_context_validation,
            )
            scanner.run()
        elif args.command == "currencies-image":
            result = leer_inventario(
                image_path=args.image,
                config_path=args.config,
                output_path=args.output,
                debug=args.debug,
                debug_dir=args.debug_dir,
                use_gpu=args.gpu,
                ocr_profile=args.profile,
            )
            print(json.dumps(result, indent=4, ensure_ascii=False))
            print(f"Reporte guardado en {args.output}")
        elif args.command == "item":
            clipboard_item = require_valid_clipboard_item(read_current_clipboard())
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
            )
            result = scanner.scan_clipboard_text(
                clipboard_item=clipboard_item,
                output_path=args.output,
                raw_output_path=args.raw_output,
            )
            if not args.quiet:
                print_clipboard_item_report(
                    result,
                    output_path=args.output,
                    raw_output_path=args.raw_output,
                    include_raw=args.print_raw,
                )
        elif args.command == "item-hover":
            _print_copy_countdown(args.delay)
            clipboard_item = require_valid_clipboard_item(
                copy_hovered_item(
                    delay=0,
                    restore_clipboard=args.restore_clipboard,
                    copy_timeout=args.copy_timeout,
                )
            )
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
            )
            result = scanner.scan_clipboard_text(
                clipboard_item=clipboard_item,
                output_path=args.output,
                raw_output_path=args.raw_output,
            )
            if not args.quiet:
                print_clipboard_item_report(
                    result,
                    output_path=args.output,
                    raw_output_path=args.raw_output,
                    include_raw=args.print_raw,
                )
        elif args.command == "diagnose":
            _run_diagnose(args.monitor)
        elif args.command == "scan-item":
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
                use_gpu=args.gpu,
            )
            result = scanner.scan_image_path(
                image_path=args.image,
                output_path=args.output,
                tooltip_region=parse_region(args.tooltip_region),
                debug=args.debug,
                debug_dir=args.debug_dir,
                source_mode="image",
            )
            print(format_item_summary(result, output_path=args.output))
        elif args.command == "scan-hover-item":
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
                use_gpu=args.gpu,
            )
            result = scanner.scan_hover(
                monitor=args.monitor,
                region=parse_region(args.region),
                output_path=args.output,
                tooltip_region=parse_region(args.tooltip_region),
                debug=args.debug,
                debug_dir=args.debug_dir,
            )
            print(format_item_summary(result, output_path=args.output))
        elif args.command == "scan-copied-item":
            clipboard_item = require_valid_clipboard_item(read_current_clipboard())
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
            )
            result = scanner.scan_clipboard_text(
                clipboard_item=clipboard_item,
                output_path=args.output,
                raw_output_path=args.raw_output,
            )
            if not args.quiet:
                print_clipboard_item_report(
                    result,
                    output_path=args.output,
                    raw_output_path=args.raw_output,
                    include_raw=args.print_raw,
                )
        elif args.command == "copy-hover-item":
            _print_copy_countdown(args.delay)
            clipboard_item = require_valid_clipboard_item(
                copy_hovered_item(
                    delay=0,
                    restore_clipboard=args.restore_clipboard,
                    copy_timeout=args.copy_timeout,
                )
            )
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
            )
            result = scanner.scan_clipboard_text(
                clipboard_item=clipboard_item,
                output_path=args.output,
                raw_output_path=args.raw_output,
            )
            if not args.quiet:
                print_clipboard_item_report(
                    result,
                    output_path=args.output,
                    raw_output_path=args.raw_output,
                    include_raw=args.print_raw,
                )
        elif args.command == "debug-copied-item":
            clipboard_item = read_current_clipboard()
            scanner = ItemScanner(
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
            )
            diagnostic = debug_parse_clipboard_item(
                clipboard_item.raw_text,
                mod_database=scanner.mod_database,
            )
            output_path = _write_json_file(args.output, diagnostic)
            print(f"Diagnostico guardado en {output_path}")
            if not clipboard_item.valid:
                print(f"Aviso: {clipboard_item.reason}")
        elif args.command == "live":
            scanner = LiveInventoryScanner(
                config_path=args.config,
                output_path=args.output,
                monitor=args.monitor,
                region=parse_region(args.region),
                interval=args.interval,
                change_threshold=args.change_threshold,
                ocr_profile=args.profile,
                use_gpu=args.gpu,
                context_config=args.context_config,
                context_template_dir=args.context_template_dir,
                context_threshold=args.context_threshold,
                disable_context_validation=args.disable_context_validation,
                context_debug=args.context_debug,
            )
            scanner.run()
        elif args.command == "assistant-live":
            assistant = AssistantLive(
                monitor=args.monitor,
                region=parse_region(args.region),
                interval=args.interval,
                currency_scan_interval=args.currency_scan_interval,
                currency_config=args.currency_config,
                inventory_output=args.inventory_output,
                context_config=args.context_config,
                context_template_dir=args.context_template_dir,
                context_threshold=args.context_threshold,
                disable_context_validation=args.disable_context_validation,
                item_zones=args.item_zones,
                item_sources=args.item_sources,
                item_output=args.item_output,
                item_summary_output=args.item_summary_output,
                item_history_output=args.item_history_output,
                zones_config=args.zones,
                mods_dir=args.mods_dir,
                base_types_path=args.base_types,
                item_scan_cooldown=args.item_scan_cooldown,
                disable_currency_watch=args.disable_currency_watch,
                disable_item_watch=args.disable_item_watch,
                tooltip_region=parse_region(args.tooltip_region),
                change_threshold=args.change_threshold,
                ocr_profile=args.profile,
                use_gpu=args.gpu,
                debug=args.debug,
                debug_dir=args.debug_dir,
            )
            assistant.run()
        elif args.command == "clanker":
            from poe2_assistant.clanker_app import run_clanker

            raise SystemExit(
                run_clanker(
                    overlay=args.overlay,
                    voice=args.voice,
                    mock_ai=args.mock_ai,
                    monitor=args.monitor,
                    region=parse_region(args.region),
                    debug=args.debug,
                )
            )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


def _print_copy_countdown(delay: float) -> None:
    if delay <= 0:
        print("Enviando Ctrl+C ahora...")
        return
    print("Cambia a POE2, pon el raton encima del item y no lo muevas.")
    remaining = int(delay)
    while remaining > 0:
        print(f"Copiando en {remaining}...")
        time.sleep(1)
        remaining -= 1
    fractional = delay - int(delay)
    if fractional > 0:
        time.sleep(fractional)
    print("Enviando Ctrl+C...")


def _write_json_file(path: str, payload: object) -> str:
    from pathlib import Path

    output_path = Path(path)
    if output_path.parent != Path("."):
        output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2, ensure_ascii=False)
        file.write("\n")
    return str(output_path)


def _run_diagnose(monitor: int | None) -> None:
    from pathlib import Path

    from poe2_assistant.core.settings import SettingsStore
    from poe2_assistant.game_window import detect_game_monitor

    settings = SettingsStore().load()
    monitors = list_monitors()
    detection = detect_game_monitor(
        monitor_override=monitor,
        settings=settings,
        monitors=monitors,
    )
    checks = {
        "monitor_selected": detection.monitor,
        "game_detection_reason": detection.reason,
        "game_window_title": detection.window.title if detection.window else None,
        "zones": Path("data/zones.json").exists(),
        "currency_zones": Path("data/config_zonas.json").exists(),
        "context_zones": Path("data/context_zones.json").exists(),
        "context_template": Path("data/context_templates/currency_tab_full.png").exists(),
        "item_report": Path("item_report.json").exists(),
        "inventory_report": Path("inventory_report.json").exists(),
        "openai_api_key": bool(__import__("os").getenv("OPENAI_API_KEY")),
        "capture_mode": (
            "privado"
            if settings.get("overlay", {}).get("exclude_from_capture", True)
            else "retransmision"
        ),
    }
    print(json.dumps(checks, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
