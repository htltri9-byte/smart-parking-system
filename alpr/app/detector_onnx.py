"""Phát hiện biển số bằng YOLOv8n chạy trên ONNX Runtime (không cần torch/ultralytics).

- Đọc kích thước ảnh đầu vào (224, 640, ...) trực tiếp từ file .onnx.
- Đầu ra YOLOv8 dạng (1, 4+nc, N) hoặc (1, N, 4+nc): cx, cy, w, h (pixel của ảnh đã letterbox) + điểm số lớp.
- File độc lập: không import cấu hình của dịch vụ, nên dùng được cả trong tools/.
"""
import logging
import os
import time
from dataclasses import dataclass

import cv2
import numpy as np

log = logging.getLogger("alpr.detector_onnx")


@dataclass(frozen=True)
class Box:
    x1: int
    y1: int
    x2: int
    y2: int
    score: float


class YoloOnnxDetector:
    def __init__(self, model_path: str, conf: float = 0.25, iou: float = 0.45,
                 pad: float = 0.08, max_candidates: int = 3, threads: int = 0) -> None:
        import onnxruntime as ort

        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Không thấy file model: {model_path}. Chạy: python tools/yolo/download_weights.py")
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if threads > 0:
            opts.intra_op_num_threads = threads
        self.session = ort.InferenceSession(model_path, sess_options=opts,
                                            providers=["CPUExecutionProvider"])
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        h, w = inp.shape[2], inp.shape[3]
        # trục động (chuỗi/None) thì dùng 640, kích thước mặc định của YOLOv8
        self.size = (int(h), int(w)) if isinstance(h, int) and isinstance(w, int) else (640, 640)
        self.conf, self.iou, self.pad, self.max_candidates = conf, iou, pad, max_candidates
        self.last_ms = 0.0
        self.session.run(None, {self.input_name: np.zeros((1, 3, *self.size), np.float32)})  # làm nóng
        log.info("YOLO ONNX sẵn sàng: %s, đầu vào %sx%s", os.path.basename(model_path), *self.size)

    # ---- tiền xử lý: letterbox giữ tỉ lệ, đệm màu xám 114 ----
    def _letterbox(self, img: np.ndarray):
        h0, w0 = img.shape[:2]
        H, W = self.size
        r = min(H / h0, W / w0)
        nh, nw = int(round(h0 * r)), int(round(w0 * r))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        top, left = (H - nh) // 2, (W - nw) // 2
        canvas = np.full((H, W, 3), 114, np.uint8)
        canvas[top:top + nh, left:left + nw] = resized
        return canvas, r, left, top

    def detect(self, img: np.ndarray) -> list[Box]:
        t0 = time.perf_counter()
        canvas, r, left, top = self._letterbox(img)
        x = np.ascontiguousarray(canvas[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        out = self.session.run(None, {self.input_name: x})[0]
        pred = np.squeeze(out, 0)
        if pred.shape[0] < pred.shape[1]:  # (4+nc, N) -> (N, 4+nc)
            pred = pred.T
        scores = pred[:, 4:].max(axis=1)
        keep = scores >= self.conf
        pred, scores = pred[keep], scores[keep]
        boxes: list[Box] = []
        if len(pred):
            cx, cy, bw, bh = pred[:, 0], pred[:, 1], pred[:, 2], pred[:, 3]
            xywh = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], axis=1)
            idx = cv2.dnn.NMSBoxes(xywh.tolist(), scores.tolist(), self.conf, self.iou)
            h0, w0 = img.shape[:2]
            for i in np.array(idx).reshape(-1):
                x1 = int(np.clip((xywh[i, 0] - left) / r, 0, w0 - 1))
                y1 = int(np.clip((xywh[i, 1] - top) / r, 0, h0 - 1))
                x2 = int(np.clip((xywh[i, 0] + xywh[i, 2] - left) / r, 0, w0 - 1))
                y2 = int(np.clip((xywh[i, 1] + xywh[i, 3] - top) / r, 0, h0 - 1))
                if x2 - x1 >= 4 and y2 - y1 >= 4:
                    boxes.append(Box(x1, y1, x2, y2, float(scores[i])))
        boxes.sort(key=lambda b: b.score, reverse=True)
        self.last_ms = (time.perf_counter() - t0) * 1000
        return boxes[: self.max_candidates]

    def find(self, img: np.ndarray) -> list[np.ndarray]:
        """Trả về các ảnh biển đã cắt (có chừa lề), điểm cao nhất trước."""
        h, w = img.shape[:2]
        crops = []
        for b in self.detect(img):
            px, py = int(self.pad * (b.x2 - b.x1)), int(self.pad * (b.y2 - b.y1))
            crop = img[max(0, b.y1 - py):min(h, b.y2 + py + 1), max(0, b.x1 - px):min(w, b.x2 + px + 1)]
            if crop.size:
                crops.append(crop)
        return crops


class FallbackDetector:
    """Dùng YOLO trước; nếu không tìm thấy biển thì quay lại detector dự phòng (ROI cố định)."""

    def __init__(self, primary, fallback) -> None:
        self.primary, self.fallback = primary, fallback
        self.last_mode = "yolo"

    def find(self, img: np.ndarray) -> list[np.ndarray]:
        crops = self.primary.find(img)
        if crops:
            self.last_mode = "yolo"
            return crops
        self.last_mode = "roi_fallback"
        return self.fallback.find(img)
