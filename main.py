from __future__ import annotations

import argparse
import json

from poe2_assistant.calibrator import run_calibrator
from poe2_assistant.inventory_reader import leer_inventario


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

    calibrate = subparsers.add_parser("calibrate", help="Calibrar zonas manualmente")
    calibrate.add_argument("--image", default="data/inventario.png", help="Ruta de la imagen")
    calibrate.add_argument("--config", default="data/config_zonas.json", help="Ruta de ROIs")
    calibrate.add_argument(
        "--windowed",
        action="store_true",
        help="Abrir el calibrador en ventana en vez de pantalla completa",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "scan":
        result = leer_inventario(
            image_path=args.image,
            config_path=args.config,
            output_path=args.output,
            debug=args.debug,
            debug_dir=args.debug_dir,
            use_gpu=args.gpu,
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


if __name__ == "__main__":
    main()
