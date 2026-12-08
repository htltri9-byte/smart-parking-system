"""Thử detector YOLO ONNX trên một thư mục ảnh (không cần nhãn): lưu ảnh có vẽ khung và ảnh biển đã cắt.

  python tools/yolo/try_onnx.py --weights models/yolov8n_edge.onnx --dir anh-thu --out results/yolo_try
In: ảnh nào tìm thấy biển, điểm tin cậy, thời gian; cuối cùng tỉ lệ tìm thấy và p50/p95.
Chỉ tìm thấy hay không (không có đáp án), nên phải MỞ ẢNH TRONG --out để xem khung có đúng biển không.
"""
import argparse
import os
import sys

import cv2

# Console Windows mặc định cp1252, in tiếng Việt sẽ lỗi UnicodeEncodeError.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "alpr"))
from app.detector_onnx import YoloOnnxDetector  # noqa: E402


def pct(v: list[float], p: float) -> float:
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))] if v else 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="models/yolov8n_edge.onnx")
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", default="results/yolo_try")
    ap.add_argument("--conf", type=float, default=0.25)
    args = ap.parse_args()

    det = YoloOnnxDetector(args.weights, conf=args.conf)
    os.makedirs(args.out, exist_ok=True)
    files = sorted(f for f in os.listdir(args.dir) if f.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")))
    if not files:
        print("Thư mục không có ảnh")
        return 1
    found, times = 0, []
    for name in files:
        img = cv2.imread(os.path.join(args.dir, name))
        if img is None:
            print(f"{name}: không đọc được")
            continue
        boxes = det.detect(img)
        times.append(det.last_ms)
        vis = img.copy()
        for b in boxes:
            cv2.rectangle(vis, (b.x1, b.y1), (b.x2, b.y2), (0, 200, 0), 2)
            cv2.putText(vis, f"{b.score:.2f}", (b.x1, max(15, b.y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 0), 2)
        cv2.imwrite(os.path.join(args.out, f"box_{name}"), vis)
        for i, crop in enumerate(det.find(img)):
            cv2.imwrite(os.path.join(args.out, f"crop_{i}_{name}"), crop)
        found += bool(boxes)
        top = f"{boxes[0].score:.2f}" if boxes else "-"
        print(f"{name}: {'TÌM THẤY' if boxes else 'không thấy':10} điểm cao nhất={top}  {det.last_ms:.1f} ms")
    print(f"\nTìm thấy biển: {found}/{len(files)} ({100 * found / len(files):.1f}%)")
    print(f"Thời gian detector: p50={pct(times, 50):.1f} ms, p95={pct(times, 95):.1f} ms")
    print(f"Ảnh kết quả trong {args.out}/ (box_*.jpg, crop_*.jpg): hãy mở xem khung có đúng biển không.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
