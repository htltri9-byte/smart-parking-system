"""Tải trọng số YOLOv8n phát hiện biển số Việt Nam (ONNX) và kiểm tra SHA-256.

Nguồn: https://huggingface.co/neitpm/vn-plate-detection-benchmark (giấy phép MIT).
Chạy:  python tools/yolo/download_weights.py [--out models/yolov8n_edge.onnx]
Nếu không có Internet hoặc tải lỗi: vào trang trên, tab Files, tải weights/yolov8n_edge.onnx, chép vào models/.
"""
import argparse
import hashlib
import os
import sys
import urllib.request

# Console Windows mặc định cp1252, in tiếng Việt sẽ lỗi UnicodeEncodeError.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = "https://huggingface.co/neitpm/vn-plate-detection-benchmark/resolve/main/weights/yolov8n_edge.onnx"
SHA256 = "28c4c12958f705ae658c6901f2e9e755a7e03f629a73c23750c7d37761af31dd"  # lấy từ model card


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="models/yolov8n_edge.onnx")
    ap.add_argument("--force", action="store_true", help="tải lại dù file đã có")
    args = ap.parse_args()

    if os.path.exists(args.out) and not args.force:
        ok = sha256_of(args.out) == SHA256
        print(f"{args.out} đã có, SHA-256 {'khớp' if ok else 'KHÔNG khớp'}.")
        return 0 if ok else 1

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    tmp = args.out + ".part"
    print(f"Đang tải {URL} ...")
    try:
        urllib.request.urlretrieve(URL, tmp)
    except Exception as exc:
        print(f"Tải lỗi: {exc}\nHãy tải tay từ trang Hugging Face (tab Files) rồi chép vào {args.out}")
        return 2
    digest = sha256_of(tmp)
    if digest != SHA256:
        os.remove(tmp)
        print(f"SHA-256 không khớp (nhận {digest}). Đã xóa file, KHÔNG dùng file này.")
        return 1
    os.replace(tmp, args.out)
    print(f"Xong: {args.out} ({os.path.getsize(args.out) // 1024} KB), SHA-256 khớp.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
