"""Tìm vùng biển số trong ảnh.

- PLATE_DETECTOR=roi (mặc định): cắt cố định vùng ROI theo tỉ lệ 0-1.
- PLATE_DETECTOR=yolo: YOLOv8 qua ultralytics, trọng số ở YOLO_WEIGHTS (để sẵn, chưa dùng).
- PLATE_DETECTOR=yolo_onnx: YOLOv8n ONNX (xem detector_onnx.py), tự quay lại ROI khi không
  thấy biển hoặc khi không nạp được model.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .config import ConfigError, Settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Region:
    """Một vùng nghi là biển số, toạ độ tính trên ảnh gốc."""

    image: np.ndarray
    box: tuple[int, int, int, int]  # x1, y1, x2, y2
    source: str  # "roi" | "yolo"


class Detector(Protocol):
    name: str

    def detect(self, image: np.ndarray) -> list[Region]: ...


class RoiDetector:
    """Cắt vùng ROI cố định; không khai báo ROI thì lấy toàn bộ ảnh."""

    name = "roi"

    def __init__(self, roi: tuple[float, float, float, float] | None = None) -> None:
        self._roi = roi

    def detect(self, image: np.ndarray) -> list[Region]:
        height, width = image.shape[:2]
        if self._roi is None:
            x1, y1, x2, y2 = 0, 0, width, height
        else:
            fx1, fy1, fx2, fy2 = self._roi
            x1, y1 = int(fx1 * width), int(fy1 * height)
            x2, y2 = int(round(fx2 * width)), int(round(fy2 * height))

        x1 = max(0, min(x1, width - 1))
        y1 = max(0, min(y1, height - 1))
        x2 = max(x1 + 1, min(x2, width))
        y2 = max(y1 + 1, min(y2, height))

        crop = image[y1:y2, x1:x2]
        if crop.size == 0:
            return []
        return [Region(image=crop.copy(), box=(x1, y1, x2, y2), source=self.name)]

    def find(self, image: np.ndarray) -> list[np.ndarray]:
        """Interface của FallbackDetector (detector_onnx): chỉ trả ảnh đã cắt."""
        return [region.image for region in self.detect(image)]


class YoloDetector:
    """YOLOv8 - chỉ để sẵn cho giai đoạn sau.

    Cần: pip install ultralytics và một file trọng số đã huấn luyện vùng biển số
    (YOLO_WEIGHTS). Chưa có trọng số thì lớp này báo lỗi rõ ràng ngay khi khởi động,
    không âm thầm trả kết quả rỗng.
    """

    name = "yolo"

    def __init__(self, weights: str, conf: float) -> None:
        if not weights:
            raise ConfigError("PLATE_DETECTOR=yolo nhưng chưa khai báo YOLO_WEIGHTS")
        try:
            from ultralytics import YOLO  # noqa: PLC0415 - import nặng, chỉ khi cần
        except ImportError as exc:
            raise ConfigError(
                "PLATE_DETECTOR=yolo cần gói 'ultralytics' (chưa cài). "
                "Đổi lại PLATE_DETECTOR=roi nếu chưa có trọng số."
            ) from exc
        self._model = YOLO(weights)
        self._conf = conf

    def detect(self, image: np.ndarray) -> list[Region]:
        height, width = image.shape[:2]
        results = self._model.predict(image, conf=self._conf, verbose=False)
        regions: list[Region] = []
        for result in results:
            for box in result.boxes:
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                x1, x2 = max(0, x1), min(width, x2)
                y1, y2 = max(0, y1), min(height, y2)
                if x2 - x1 < 8 or y2 - y1 < 8:
                    continue
                regions.append(
                    Region(image=image[y1:y2, x1:x2].copy(), box=(x1, y1, x2, y2), source=self.name)
                )
        return regions


class RoiFallbackDetector(RoiDetector):
    """ROI dùng khi bật yolo_onnx nhưng không nạp được model (xem log lúc khởi động)."""

    name = "roi_fallback_vi_thieu_model"
    yolo_loaded = False


class _CropDetector(Protocol):
    def find(self, image: np.ndarray) -> list[np.ndarray]: ...


class OnnxFallbackDetector:
    """Adapter đưa FallbackDetector (detector_onnx) về interface Detector của dịch vụ.

    `FallbackDetector` trả ảnh đã cắt qua `find()`, còn Pipeline cần `detect()` trả `Region`.
    Adapter dùng đúng FallbackDetector đã có test riêng, không sửa detector_onnx.py.
    `last_mode` là "yolo" hoặc "roi_fallback"; chế độ roi thuần do RoiDetector đảm nhiệm.
    """

    name = "yolo_onnx"
    yolo_loaded = True

    def __init__(self, primary: _CropDetector, fallback: _CropDetector) -> None:
        from .detector_onnx import FallbackDetector  # noqa: PLC0415 - chỉ nạp khi bật yolo_onnx

        self._impl = FallbackDetector(primary, fallback)

    @property
    def last_mode(self) -> str:
        """"yolo" hoặc "roi_fallback" của lần dò gần nhất (FallbackDetector tự cập nhật)."""
        return self._impl.last_mode

    def detect(self, image: np.ndarray) -> list[Region]:
        crops = self._impl.find(image)
        height, width = image.shape[:2]
        # find() chỉ trả ảnh đã cắt (không trả toạ độ), nên box ghi toàn ảnh thay vì bịa toạ độ;
        # Pipeline chỉ dùng Region.image.
        return [
            Region(image=crop, box=(0, 0, width, height), source=self.last_mode)
            for crop in crops
        ]


def _build_yolo_onnx(settings: Settings) -> Detector:
    """Nạp YOLO ONNX; lỗi model/gói thì log rõ và lùi về ROI để dịch vụ vẫn khởi động."""
    from .detector_onnx import YoloOnnxDetector  # noqa: PLC0415

    try:
        primary = YoloOnnxDetector(
            settings.yolo_onnx,
            conf=settings.yolo_conf,
            iou=settings.yolo_iou,
            pad=settings.yolo_pad,
        )
    except Exception:  # noqa: BLE001 - lỗi model không được làm sập dịch vụ lúc demo
        log.error(
            "Không nạp được YOLO ONNX tại %s - dùng ROI cố định. "
            "Tải trọng số: python tools/yolo/download_weights.py",
            settings.yolo_onnx,
            exc_info=True,
        )
        return RoiFallbackDetector(settings.roi)
    return OnnxFallbackDetector(primary, RoiDetector(settings.roi))


def build_detector(settings: Settings) -> Detector:
    if settings.detector == "roi":
        return RoiDetector(settings.roi)
    if settings.detector == "yolo_onnx":
        return _build_yolo_onnx(settings)
    return YoloDetector(settings.yolo_weights, settings.yolo_conf)
