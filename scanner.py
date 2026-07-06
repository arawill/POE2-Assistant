import cv2
import json
import os
import re
import numpy as np

from paddleocr import PaddleOCR

CONFIG_PATH = "data/config_zonas.json"
DEBUG_DIR = "debug"

OCR_HEIGHT = 28
THRESHOLD_VALUE = 238
UPSCALE_FACTOR = 6
MIN_COMPONENT_AREA = 20


class PoE2Scanner:

    def __init__(self):

        print("================================")
        print("Inicializando PaddleOCR...")
        print("================================")

        self.reader = PaddleOCR(
            use_angle_cls=False,
            lang="en",
            use_gpu=False,
            show_log=False
        )

        print("Cargando configuración...")

        with open(
            CONFIG_PATH,
            "r",
            encoding="utf-8"
        ) as f:
            self.zonas = json.load(f)

        os.makedirs(
            DEBUG_DIR,
            exist_ok=True
        )

    def preprocess_ocr(self, roi):

        gray = cv2.cvtColor(
            roi,
            cv2.COLOR_BGR2GRAY
        )

        gray = cv2.resize(
            gray,
            None,
            fx=UPSCALE_FACTOR,
            fy=UPSCALE_FACTOR,
            interpolation=cv2.INTER_CUBIC
        )

        _, thresh = cv2.threshold(
            gray,
            THRESHOLD_VALUE,
            255,
            cv2.THRESH_BINARY
        )

        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
            thresh,
            connectivity=8
        )

        clean = np.zeros_like(thresh)

        for i in range(1, num_labels):

            area = stats[
                i,
                cv2.CC_STAT_AREA
            ]

            if area >= MIN_COMPONENT_AREA:
                clean[
                    labels == i
                ] = 255

        return clean

    def read_amount(
        self,
        roi,
        currency
    ):

        processed = self.preprocess_ocr(
            roi
        )

        cv2.imwrite(
            os.path.join(
                DEBUG_DIR,
                f"{currency}_ocr.png"
            ),
            processed
        )

        try:

            result = self.reader.ocr(
                processed,
                cls=False
            )

        except Exception as e:

            print(
                f"{currency:<35}"
                f" ERROR OCR: {e}"
            )

            return 0

        if (
            result is None
            or len(result) == 0
            or result[0] is None
        ):
            return 0

        text = ""

        try:

            for line in result[0]:

                detected_text = line[1][0]

                text += detected_text

        except Exception:
            return 0

        numbers = re.findall(
            r"\d+",
            text
        )

        if not numbers:
            return 0

        return int(
            numbers[0]
        )

    def scan_inventory(
        self,
        screenshot_path
    ):

        image = cv2.imread(
            screenshot_path
        )

        if image is None:
            print(
                "No se pudo abrir la captura."
            )
            return {}

        results = {}

        print()
        print("================================")
        print("ESCANEANDO INVENTARIO")
        print("================================")
        print()

        for currency, coords in self.zonas.items():

            x1, y1, x2, y2 = coords

            roi = image[
                y1:y2,
                x1:x2
            ]

            if roi.size == 0:

                results[currency] = 0
                continue

            cv2.imwrite(
                os.path.join(
                    DEBUG_DIR,
                    f"{currency}_roi.png"
                ),
                roi
            )

            text_roi = roi[
                0:min(
                    OCR_HEIGHT,
                    roi.shape[0]
                ),
                :
            ]

            amount = self.read_amount(
                text_roi,
                currency
            )

            results[currency] = amount

            print(
                f"{currency:<35}: {amount}"
            )

        return results


if __name__ == "__main__":

    scanner = PoE2Scanner()

    report = scanner.scan_inventory(
        "data/inventario.png"
    )

    print()
    print("==============================")
    print("REPORTE FINAL")
    print("==============================")

    for currency, amount in report.items():

        print(
            f"{currency:<35}: {amount}"
        )

    with open(
        "inventory_report.json",
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            indent=4,
            ensure_ascii=False
        )

    print()
    print(
        "Reporte guardado en inventory_report.json"
    )
    print("pancho panchet")