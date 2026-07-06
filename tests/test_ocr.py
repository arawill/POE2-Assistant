import unittest

from poe2_assistant.ocr import OCRAttempt, parse_amount, select_best_attempt


class ParseAmountTests(unittest.TestCase):
    def test_empty_text_returns_zero(self):
        self.assertEqual(parse_amount(""), 0)
        self.assertEqual(parse_amount(None), 0)

    def test_extracts_digits(self):
        self.assertEqual(parse_amount("575"), 575)
        self.assertEqual(parse_amount("S75"), 75)
        self.assertEqual(parse_amount("1 234"), 1234)
        self.assertEqual(parse_amount("x-12."), 12)

    def test_rejects_unreasonable_digit_count(self):
        self.assertEqual(parse_amount("1234567"), 0)


class SelectBestAttemptTests(unittest.TestCase):
    def test_prefers_clean_digits_over_noisy_text(self):
        attempts = [
            OCRAttempt(method="fixed", raw_text="S75", parsed=75, confidence=0.99),
            OCRAttempt(method="otsu", raw_text="575", parsed=575, confidence=0.84),
        ]

        best = select_best_attempt(attempts)

        self.assertEqual(best.method, "otsu")
        self.assertEqual(best.parsed, 575)

    def test_consensus_can_break_close_scores(self):
        attempts = [
            OCRAttempt(method="a", raw_text="18", parsed=18, confidence=0.80),
            OCRAttempt(method="b", raw_text="18", parsed=18, confidence=0.79),
            OCRAttempt(method="c", raw_text="118", parsed=118, confidence=0.82),
        ]

        best = select_best_attempt(attempts)

        self.assertEqual(best.parsed, 18)


if __name__ == "__main__":
    unittest.main()
