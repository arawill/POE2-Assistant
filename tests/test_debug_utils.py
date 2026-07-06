import unittest

from poe2_assistant.debug_utils import attempt_to_dict, safe_name
from poe2_assistant.ocr import OCRAttempt


class DebugUtilsTests(unittest.TestCase):
    def test_safe_name_removes_unsafe_characters(self):
        self.assertEqual(safe_name("exalted orb/*"), "exalted_orb")

    def test_attempt_to_dict_contains_report_fields(self):
        attempt = OCRAttempt(
            method="otsu",
            raw_text="575",
            parsed=575,
            confidence=0.94,
            score=6.12345,
            image_path="debug/exalted/preprocessed.png",
        )

        data = attempt_to_dict(attempt)

        self.assertEqual(data["method"], "otsu")
        self.assertEqual(data["parsed"], 575)
        self.assertEqual(data["score"], 6.1235)
        self.assertIn("image", data)


if __name__ == "__main__":
    unittest.main()
