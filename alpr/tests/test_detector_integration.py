"""Kiểm thử tích hợp detector ONNX vào dịch vụ ALPR - dùng model ONNX GIẢ.

Chỉ kiểm tra việc chọn detector của build_detector() (adapter, fallback khi thiếu model);
KHÔNG chứng minh độ chính xác của trọng số thật (xem mục "chưa kiểm tra" trong README).

Chạy:  cd alpr && python -m pytest tests -q
"""
from __future__ import annotations

import logging
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

from app.config import load_settings  # noqa: E402
from app.detector import OnnxFallbackDetector, RoiDetector, build_detector  # noqa: E402
from test_detector_onnx import make_model  # noqa: E402


def test_plate_detector_yolo_onnx_tra_ve_fallback_detector(tmp_path, monkeypatch):
    """PLATE_DETECTOR=yolo_onnx + model giả hợp lệ -> adapter bọc FallbackDetector."""
    model = tmp_path / "yolov8n_edge.onnx"
    make_model(str(model), 224, [])
    monkeypatch.setenv("PLATE_DETECTOR", "yolo_onnx")
    monkeypatch.setenv("YOLO_ONNX", str(model))

    detector = build_detector(load_settings())

    assert isinstance(detector, OnnxFallbackDetector)
    assert detector.name == "yolo_onnx"
    assert detector.yolo_loaded is True
    assert detector.last_mode == "yolo"


def test_plate_detector_yolo_onnx_thieu_model_tra_ve_roi(tmp_path, monkeypatch, caplog):
    """Thiếu file model -> RoiDetector, không ném lỗi, có log ERROR rõ ràng."""
    monkeypatch.setenv("PLATE_DETECTOR", "yolo_onnx")
    monkeypatch.setenv("YOLO_ONNX", str(tmp_path / "khong_co.onnx"))

    with caplog.at_level(logging.ERROR, logger="alpr.detector"):
        detector = build_detector(load_settings())

    assert isinstance(detector, RoiDetector)
    assert detector.name == "roi_fallback_vi_thieu_model"
    assert detector.yolo_loaded is False
    assert "Không nạp được YOLO ONNX" in caplog.text
