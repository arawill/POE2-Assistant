import json
import tempfile
import unittest
from pathlib import Path

from poe2_assistant.config import ConfigError, load_zones, save_zones, validate_roi


class ConfigTests(unittest.TestCase):
    def test_validate_roi_accepts_valid_coordinates(self):
        self.assertEqual(validate_roi([1, 2, 10, 20], image_shape=(30, 30, 3)), (1, 2, 10, 20))

    def test_validate_roi_rejects_invalid_coordinates(self):
        with self.assertRaises(ConfigError):
            validate_roi([10, 2, 1, 20])

        with self.assertRaises(ConfigError):
            validate_roi([1, 2, 40, 20], image_shape=(30, 30, 3))

    def test_load_and_save_zones(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            zones = {"exalted_orb": (1, 2, 10, 20)}

            save_zones(path, zones)
            loaded = load_zones(path)

            self.assertEqual(loaded, zones)

    def test_load_zones_skips_invalid_when_not_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                json.dumps({"ok": [0, 0, 10, 10], "bad": [0, 0, 0, 10]}),
                encoding="utf-8",
            )

            loaded = load_zones(path, strict=False)

            self.assertEqual(loaded, {"ok": (0, 0, 10, 10)})


if __name__ == "__main__":
    unittest.main()
