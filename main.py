from __future__ import annotations

import argparse
import json

from poe2_assistant.calibrator import run_calibrator, run_context_calibrator
from poe2_assistant.context_validator import build_context_templates
from poe2_assistant.inventory_reader import InventoryReader, leer_inventario
from poe2_assistant.item_scanner import ItemScanner
from poe2_assistant.live_scanner import LiveInventoryScanner
from poe2_assistant.screen_capture import ScreenCapture, list_monitors, parse_region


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

    subparsers.add_parser("monitors", help="Listar monitores detectados por MSS")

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

    scan_item = subparsers.add_parser("scan-item", help="Escanear tooltip de item desde una imagen")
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
        help="Capturar pantalla y escanear el item bajo hover",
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
        elif args.command == "build-context-templates":
            saved = build_context_templates(
                image_path=args.image,
                config_path=args.config,
                output_dir=args.output_dir,
            )
            print("Plantillas de contexto guardadas:")
            for name, path in saved.items():
                print(f"{name}: {path}")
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
            print(json.dumps(result, indent=2, ensure_ascii=False))
            print(f"Reporte guardado en {args.output}")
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
            print(json.dumps(result, indent=2, ensure_ascii=False))
            print(f"Reporte guardado en {args.output}")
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
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
