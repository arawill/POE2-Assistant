from poe2_assistant.inventory_reader import InventoryReader, leer_inventario


CONFIG_PATH = "data/config_zonas.json"
DEBUG_DIR = "debug"


class PoE2Scanner:
    def __init__(self, config_path=CONFIG_PATH, debug=True, debug_dir=DEBUG_DIR):
        self.reader = InventoryReader(
            config_path=config_path,
            debug=debug,
            debug_dir=debug_dir,
        )

    def scan_inventory(self, screenshot_path):
        return self.reader.scan_inventory(screenshot_path)


if __name__ == "__main__":
    scanner = PoE2Scanner()
    report = scanner.scan_inventory("data/inventario.png")

    print()
    print("==============================")
    print("REPORTE FINAL")
    print("==============================")

    for currency, amount in report.items():
        print(f"{currency:<35}: {amount}")

    scanner.reader.write_inventory_report(report, "inventory_report.json")
    print()
    print("Reporte guardado en inventory_report.json")
