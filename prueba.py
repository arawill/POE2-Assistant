import sys
import cv2
import numpy as np
import paddle

print("========================================")
print("PYTHON")
print("========================================")
print(sys.executable)

print("\n========================================")
print("OPENCV")
print("========================================")
print(cv2.__version__)
print(cv2.__file__)

print("\n========================================")
print("NUMPY")
print("========================================")
print(np.__version__)
print(np.__file__)

print("\n========================================")
print("PADDLE")
print("========================================")
print("Version:", paddle.__version__)
print("CUDA compilado:", paddle.is_compiled_with_cuda())
print("Dispositivo:", paddle.device.get_device())

print("\n========================================")
print("IMPORTANDO PADDLEOCR")
print("========================================")

from paddleocr import PaddleOCR

print("PaddleOCR importado correctamente")

print("\n========================================")
print("CREANDO OCR")
print("========================================")

ocr = PaddleOCR(
    use_angle_cls=False,
    lang="en",
    use_gpu=True,
    show_log=False
)

print("\n========================================")
print("TODO CORRECTO")
print("========================================")
print("PaddleOCR funcionando en GPU")