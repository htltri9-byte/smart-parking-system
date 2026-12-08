"""Kiểm thử detector_onnx bằng model ONNX GIẢ (xuất sẵn các hộp cố định).
Chứng minh phần tiền xử lý, giải mã, NMS và đổi tọa độ về ảnh gốc đúng.
KHÔNG chứng minh độ chính xác của model thật; việc đó phải thử bằng tools/yolo/try_onnx.py trên ảnh thật."""
import os
import sys

import cv2
import numpy as np
import onnx
import pytest
from onnx import TensorProto, helper

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.detector_onnx import FallbackDetector, YoloOnnxDetector  # noqa: E402


def make_model(path, size, rows, n=1029, transposed=False):
    """rows: danh sách (cx, cy, w, h, score) theo tọa độ ảnh đã letterbox. Còn lại là anchor điểm 0."""
    arr = np.zeros((1, 5, n), np.float32)
    for i, row in enumerate(rows):
        arr[0, :, i] = row
    if transposed:
        arr = arr.transpose(0, 2, 1).copy()
    inp = helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, size, size])
    out = helper.make_tensor_value_info("output0", TensorProto.FLOAT, list(arr.shape))
    nodes = [
        helper.make_node("ReduceSum", ["images"], ["s"], keepdims=0),
        helper.make_node("Mul", ["s", "zero"], ["z"]),
        helper.make_node("Add", ["const", "z"], ["output0"]),
    ]
    inits = [helper.make_tensor("const", TensorProto.FLOAT, arr.shape, arr.flatten().tolist()),
             helper.make_tensor("zero", TensorProto.FLOAT, [], [0.0])]
    model = helper.make_model(helper.make_graph(nodes, "dummy", [inp], [out], inits),
                              opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    onnx.save(model, path)


def to_net(box, r, left, top, score):
    """Hộp (x1,y1,x2,y2) ở ảnh gốc -> (cx,cy,w,h,score) ở ảnh letterbox."""
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2 * r + left, (y1 + y2) / 2 * r + top, (x2 - x1) * r, (y2 - y1) * r, score)


def scene(w=640, h=480):
    img = np.full((h, w, 3), 90, np.uint8)
    cv2.rectangle(img, (200, 150), (440, 260), (240, 240, 240), -1)
    cv2.putText(img, "30A-12345", (215, 220), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 4)
    return img


def test_maps_back_to_original_coordinates(tmp_path):
    # ảnh 640x480 vào 224x224: r=0.35, đệm trên 28 px
    p = str(tmp_path / "m.onnx")
    make_model(p, 224, [to_net((200, 150, 440, 260), 0.35, 0, 28, 0.9)])
    boxes = YoloOnnxDetector(p).detect(scene())
    assert len(boxes) == 1
    b = boxes[0]
    assert (abs(b.x1 - 200) <= 3 and abs(b.y1 - 150) <= 3 and abs(b.x2 - 440) <= 3 and abs(b.y2 - 260) <= 3), b
    assert b.score == pytest.approx(0.9, abs=1e-4)


def test_nms_and_confidence_threshold(tmp_path):
    p = str(tmp_path / "m.onnx")
    strong = to_net((200, 150, 440, 260), 0.35, 0, 28, 0.9)
    duplicate = to_net((203, 152, 443, 262), 0.35, 0, 28, 0.8)      # trùng gần như hoàn toàn -> bị NMS loại
    other = to_net((20, 20, 120, 70), 0.35, 0, 28, 0.7)             # biển khác, giữ lại
    weak = to_net((500, 300, 600, 360), 0.35, 0, 28, 0.1)           # dưới ngưỡng conf, bỏ
    make_model(p, 224, [strong, duplicate, other, weak])
    boxes = YoloOnnxDetector(p, conf=0.25, iou=0.45).detect(scene())
    assert [round(b.score, 1) for b in boxes] == [0.9, 0.7]


def test_input_size_read_from_model_and_640(tmp_path):
    p = str(tmp_path / "m640.onnx")
    make_model(p, 640, [to_net((200, 150, 440, 260), 640 / 640, 0, 80, 0.95)], n=8400)
    det = YoloOnnxDetector(p)
    assert det.size == (640, 640)
    b = det.detect(scene())[0]
    assert abs(b.x1 - 200) <= 3 and abs(b.y2 - 260) <= 3


def test_transposed_output_layout(tmp_path):
    p = str(tmp_path / "m.onnx")
    make_model(p, 224, [to_net((200, 150, 440, 260), 0.35, 0, 28, 0.9)], transposed=True)
    assert len(YoloOnnxDetector(p).detect(scene())) == 1


def test_find_returns_padded_crop_inside_image(tmp_path):
    p = str(tmp_path / "m.onnx")
    make_model(p, 224, [to_net((0, 0, 100, 50), 0.35, 0, 28, 0.9)])   # sát góc ảnh
    crops = YoloOnnxDetector(p, pad=0.2).find(scene())
    assert len(crops) == 1 and crops[0].shape[0] > 0 and crops[0].shape[1] > 0


def test_crop_is_readable_by_ocr(tmp_path):
    """Vùng cắt phải chứa biển (kiểm tra bằng mật độ chữ đen trên nền sáng)."""
    p = str(tmp_path / "m.onnx")
    make_model(p, 224, [to_net((200, 150, 440, 260), 0.35, 0, 28, 0.9)])
    crop = YoloOnnxDetector(p, pad=0.0).find(scene())[0]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    assert (gray > 200).mean() > 0.5 and (gray < 60).mean() > 0.03


class _Roi:
    def find(self, img):
        return [img[:10, :10]]


def test_fallback_when_nothing_detected(tmp_path):
    p = str(tmp_path / "m.onnx")
    make_model(p, 224, [])
    fb = FallbackDetector(YoloOnnxDetector(p), _Roi())
    assert fb.find(scene())[0].shape[:2] == (10, 10)
    assert fb.last_mode == "roi_fallback"


def test_uses_yolo_when_found(tmp_path):
    p = str(tmp_path / "m.onnx")
    make_model(p, 224, [to_net((200, 150, 440, 260), 0.35, 0, 28, 0.9)])
    fb = FallbackDetector(YoloOnnxDetector(p), _Roi())
    fb.find(scene())
    assert fb.last_mode == "yolo"


def test_missing_model_gives_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="download_weights"):
        YoloOnnxDetector(str(tmp_path / "khong_co.onnx"))
