"""Image preprocessing variants for small currency amount OCR."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .config import ROI


DEFAULT_UPSCALE_FACTOR = 6
OCR_PROFILES = {"fast", "balanced", "accurate"}

PROFILE_METHODS: dict[str, set[str] | None] = {
    "fast": {
        "fixed_238_clean",
        "fixed_238_clean_inverted",
        "fixed_238_aggressive",
        "bright_mask_clean",
        "bright_mask_clean_inverted",
    },
    "balanced": {
        "fixed_238_clean",
        "fixed_238_clean_inverted",
        "fixed_238_aggressive",
        "fixed_225_clean",
        "fixed_225_clean_inverted",
        "otsu_clean",
        "otsu_clean_inverted",
        "otsu_aggressive",
        "clahe_otsu_clean",
        "clahe_otsu_clean_inverted",
        "tophat_otsu_clean",
        "tophat_otsu_clean_inverted",
        "bright_mask_clean",
        "bright_mask_clean_inverted",
        "bright_mask_aggressive",
    },
    "accurate": None,
}


@dataclass(frozen=True)
class PreprocessedVariant:
    method: str
    image: np.ndarray


def crop_roi(image: np.ndarray, roi: ROI) -> np.ndarray:
    x1, y1, x2, y2 = roi
    return image[y1:y2, x1:x2]


def extract_amount_region(
    roi: np.ndarray,
    top_ratio: float = 0.43,
    min_height: int = 28,
    max_height: int = 42,
) -> np.ndarray:
    """Crop the upper part of an item slot where POE2 draws stack counts."""

    if roi.size == 0:
        return roi

    height = roi.shape[0]
    amount_height = int(round(height * top_ratio))
    amount_height = max(min_height, amount_height)
    amount_height = min(max_height, amount_height, height)

    return roi[:amount_height, :]


def _to_gray(image: np.ndarray) -> np.ndarray:
    if len(image.shape) == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _upscale(gray: np.ndarray, factor: int = DEFAULT_UPSCALE_FACTOR) -> np.ndarray:
    return cv2.resize(
        gray,
        None,
        fx=factor,
        fy=factor,
        interpolation=cv2.INTER_CUBIC,
    )


def _clahe(gray: np.ndarray) -> np.ndarray:
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))
    return clahe.apply(gray)


def _odd_at_least(value: int, minimum: int = 15) -> int:
    value = max(value, minimum)
    if value % 2 == 0:
        value += 1
    return value


def _threshold_variants(gray: np.ndarray) -> list[tuple[str, np.ndarray]]:
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    contrast = _clahe(gray)

    _, fixed_238 = cv2.threshold(gray, 238, 255, cv2.THRESH_BINARY)
    _, fixed_225 = cv2.threshold(gray, 225, 255, cv2.THRESH_BINARY)
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    _, otsu_blur = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    _, clahe_otsu = cv2.threshold(
        contrast,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )

    block_size = _odd_at_least(min(gray.shape[:2]) // 2)
    adaptive_gaussian = cv2.adaptiveThreshold(
        contrast,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block_size,
        8,
    )

    kernel_size = max(9, (min(gray.shape[:2]) // 10) | 1)
    top_hat_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT,
        (kernel_size, kernel_size),
    )
    top_hat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, top_hat_kernel)
    _, top_hat_otsu = cv2.threshold(
        top_hat,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )

    bright_mask = cv2.inRange(gray, 215, 255)

    return [
        ("fixed_238", fixed_238),
        ("fixed_225", fixed_225),
        ("otsu", otsu),
        ("otsu_blur", otsu_blur),
        ("clahe_otsu", clahe_otsu),
        ("adaptive_gaussian", adaptive_gaussian),
        ("tophat_otsu", top_hat_otsu),
        ("bright_mask", bright_mask),
    ]


def clean_connected_components(
    binary: np.ndarray,
    aggressive: bool = False,
) -> np.ndarray:
    """Remove tiny OCR-noise components while keeping digit strokes."""

    if binary.size == 0:
        return binary

    work = binary.copy()
    if aggressive:
        open_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
        work = cv2.morphologyEx(work, cv2.MORPH_OPEN, open_kernel)

    height, width = work.shape[:2]
    min_area = max(16, int(height * width * (0.00035 if aggressive else 0.00022)))
    min_height = max(7, int(height * 0.045))
    max_area = int(height * width * 0.35)

    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
        work,
        connectivity=8,
    )
    clean = np.zeros_like(work)

    for index in range(1, num_labels):
        x, y, component_width, component_height, area = stats[index]
        center_y = centroids[index][1]

        if area < min_area:
            continue
        if component_height < min_height and area < min_area * 3:
            continue
        if component_width <= 1:
            continue
        if area > max_area:
            continue
        if component_height > height * 0.95 and component_width > width * 0.25:
            continue
        if center_y > height * 0.9:
            continue

        clean[labels == index] = 255

    if aggressive:
        close_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 1))
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, close_kernel)

    return clean


def crop_to_foreground(binary: np.ndarray, margin: int = 10) -> np.ndarray:
    coords = cv2.findNonZero(binary)
    if coords is None:
        return binary

    x, y, width, height = cv2.boundingRect(coords)
    x1 = max(0, x - margin)
    y1 = max(0, y - margin)
    x2 = min(binary.shape[1], x + width + margin)
    y2 = min(binary.shape[0], y + height + margin)
    return binary[y1:y2, x1:x2]


def pad_for_ocr(
    image: np.ndarray,
    padding: int = 16,
    min_width: int = 96,
    min_height: int = 48,
    background: int = 0,
) -> np.ndarray:
    padded = cv2.copyMakeBorder(
        image,
        padding,
        padding,
        padding,
        padding,
        cv2.BORDER_CONSTANT,
        value=background,
    )

    extra_width = max(0, min_width - padded.shape[1])
    extra_height = max(0, min_height - padded.shape[0])
    if extra_width or extra_height:
        left = extra_width // 2
        right = extra_width - left
        top = extra_height // 2
        bottom = extra_height - top
        padded = cv2.copyMakeBorder(
            padded,
            top,
            bottom,
            left,
            right,
            cv2.BORDER_CONSTANT,
            value=background,
        )

    return padded


def _prepare_binary(
    binary: np.ndarray,
    method: str,
    aggressive: bool = False,
    inverted_output: bool = False,
) -> PreprocessedVariant:
    clean = clean_connected_components(binary, aggressive=aggressive)
    cropped = crop_to_foreground(clean)

    if inverted_output:
        cropped = cv2.bitwise_not(cropped)
        background = 255
        suffix = "_inverted"
    else:
        background = 0
        suffix = ""

    padded = pad_for_ocr(cropped, background=background)
    level = "_aggressive" if aggressive else "_clean"
    return PreprocessedVariant(f"{method}{level}{suffix}", padded)


def generate_preprocessing_variants(
    amount_region: np.ndarray,
    upscale_factor: int = DEFAULT_UPSCALE_FACTOR,
    profile: str = "accurate",
) -> list[PreprocessedVariant]:
    """Build OCR attempts with complementary threshold and cleanup strategies."""

    if amount_region.size == 0:
        return []
    if profile not in OCR_PROFILES:
        raise ValueError(f"Perfil OCR desconocido: {profile}")

    gray = _upscale(_to_gray(amount_region), factor=upscale_factor)
    variants: list[PreprocessedVariant] = []
    seen: set[bytes] = set()

    for method, binary in _threshold_variants(gray):
        candidates = [
            _prepare_binary(binary, method),
            _prepare_binary(binary, method, inverted_output=True),
        ]
        if method in {"fixed_238", "otsu", "bright_mask"}:
            candidates.append(_prepare_binary(binary, method, aggressive=True))

        for candidate in candidates:
            signature = candidate.image.tobytes()
            if signature in seen:
                continue
            variants.append(candidate)
            seen.add(signature)

    allowed_methods = PROFILE_METHODS[profile]
    if allowed_methods is not None:
        variants = [variant for variant in variants if variant.method in allowed_methods]

    return variants


def image_changed(
    previous: np.ndarray | None,
    current: np.ndarray,
    threshold: float = 2.5,
) -> bool:
    """Return True when two amount regions differ enough to justify OCR again."""

    if previous is None:
        return True
    if previous.shape != current.shape:
        return True
    if previous.size == 0 or current.size == 0:
        return previous.size != current.size

    prev_gray = _to_gray(previous)
    current_gray = _to_gray(current)
    diff = cv2.absdiff(prev_gray, current_gray)
    return float(diff.mean()) > threshold
