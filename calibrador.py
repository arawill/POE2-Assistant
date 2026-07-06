from poe2_assistant.calibrator import run_calibrator


if __name__ == "__main__":
    run_calibrator(
        image_path="data/inventario.png",
        config_path="data/config_zonas.json",
    )
