import numpy as np
import pytest

from poe2_assistant.ocr import PaddleOCREngine, extract_text_and_confidence


def test_extract_text_and_confidence_from_paddleocr_v3_text_recognition_result():
    result = [
        {
            "rec_text": "1457",
            "rec_score": 0.981,
            "input_img": np.zeros((10, 20, 3), dtype=np.uint8),
        }
    ]

    assert extract_text_and_confidence(result) == ("1457", 0.981)


def test_extract_text_and_confidence_from_paddleocr_v3_pipeline_result():
    result = [
        {
            "rec_texts": ["14", "57"],
            "rec_scores": [0.9, 0.8],
        }
    ]

    text, confidence = extract_text_and_confidence(result)
    assert text == "1457"
    assert confidence == pytest.approx(0.85)


def test_paddle_ocr_engine_uses_predict_when_ocr_kwargs_are_not_supported():
    class Reader:
        def ocr(self, *_args, **_kwargs):
            raise TypeError("unexpected keyword argument")

        def predict(self, _image):
            return [{"rec_text": "1457", "rec_score": 0.99}]

    engine = PaddleOCREngine.__new__(PaddleOCREngine)
    engine.reader = Reader()

    assert engine.recognize(np.zeros((10, 20), dtype=np.uint8)) == ("1457", 0.99)
