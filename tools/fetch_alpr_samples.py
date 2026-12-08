"""Tải lại ảnh mẫu cho datasets/alpr_samples dựa trên labels.csv.

Ảnh không commit vào git (xem .gitignore), chỉ `labels.csv` được commit. Máy khác
clone repo chạy script này để có đủ ảnh rồi mới chạy `bench_alpr.py`.

Mỗi dòng trong labels.csv có 2 cột nguồn:
    source    - trang gốc của ảnh (để tra giấy phép/ghi công)
    download  - URL tải trực tiếp (ảnh JPEG/PNG)

Chạy:
    python tools/fetch_alpr_samples.py                     # tải ảnh còn thiếu
    python tools/fetch_alpr_samples.py --force             # tải lại tất cả
    python tools/fetch_alpr_samples.py --dir anh-mau       # thư mục khác

Script bỏ qua file đã có, nên chạy lại nhiều lần vô hại. Ảnh không phải
JPEG/PNG (ví dụ trang lỗi HTML) bị từ chối và báo lỗi.

Chỉ dùng thư viện chuẩn (urllib) - không cần cài thêm gói.
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "smart-parking-demo/1.0 (do an bai xe thong minh)"
MAGIC_JPEG = b"\xff\xd8"
MAGIC_PNG = b"\x89PNG"
PAUSE_SECONDS = 0.5  # lịch sự với máy chủ nguồn, tránh bị 429
TIMEOUT_SECONDS = 60.0


def read_manifest(directory: Path) -> list[dict[str, str]]:
    labels_path = directory / "labels.csv"
    if not labels_path.is_file():
        raise SystemExit(f"Không thấy file nhãn: {labels_path}")
    with labels_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = [c.strip() for c in (reader.fieldnames or [])]
        if "filename" not in columns:
            raise SystemExit(f"{labels_path} thiếu cột 'filename'")
        if "download" not in columns:
            raise SystemExit(
                f"{labels_path} thiếu cột 'download' (URL ảnh); không tải lại được"
            )
        return [row for row in reader if (row.get("filename") or "").strip()]


def looks_like_image(data: bytes) -> bool:
    return data.startswith(MAGIC_JPEG) or data.startswith(MAGIC_PNG)


def download(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_one(row: dict[str, str], directory: Path, force: bool, timeout: float) -> str:
    """Trả 'skip' | 'ok' | 'loi'. In tiến trình cho từng ảnh."""
    filename = row["filename"].strip()
    destination = directory / filename
    if destination.is_file() and not force:
        return "skip"

    url = (row.get("download") or "").strip()
    if not url:
        print(f"  {filename}: THIẾU cột download")
        return "loi"

    try:
        data = download(url, timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"  {filename}: LỖI tải {type(exc).__name__}: {exc}")
        return "loi"

    if not looks_like_image(data):
        print(f"  {filename}: LỖI nội dung không phải JPEG/PNG ({len(data)} byte)")
        return "loi"

    destination.write_bytes(data)
    print(f"  {filename}: ok ({len(data)} byte)")
    return "ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Tải lại ảnh mẫu ALPR theo labels.csv (bỏ qua ảnh đã có)."
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path("datasets/alpr_samples"),
        help="thư mục chứa labels.csv và ảnh (mặc định datasets/alpr_samples)",
    )
    parser.add_argument("--force", action="store_true", help="tải lại cả ảnh đã có")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_SECONDS, help="timeout mỗi ảnh (giây)")
    args = parser.parse_args(argv)

    directory: Path = args.dir
    if not directory.is_dir():
        raise SystemExit(f"Không thấy thư mục: {directory}")

    rows = read_manifest(directory)
    if not rows:
        raise SystemExit(f"{directory / 'labels.csv'} không có dòng dữ liệu nào")

    print(f"Thư mục: {directory.resolve()}")
    print(f"Ảnh cần: {len(rows)}{' (tải lại tất cả)' if args.force else ''}\n")

    counts = {"ok": 0, "skip": 0, "loi": 0}
    for index, row in enumerate(rows, start=1):
        print(f"[{index}/{len(rows)}] {row['filename'].strip()}", end="")
        status = fetch_one(row, directory, args.force, args.timeout)
        if status == "skip":
            print(": đã có, bỏ qua")
        counts[status] += 1
        if status == "ok":
            time.sleep(PAUSE_SECONDS)

    print(
        f"\nTải mới {counts['ok']} | bỏ qua {counts['skip']} | lỗi {counts['loi']}"
    )
    if counts["loi"]:
        print("Còn ảnh lỗi: chạy lại script để thử tải tiếp, hoặc tải tay theo cột 'source'.")
        return 1
    print("Đủ ảnh. Chạy bench: python tools/bench_alpr.py --dir datasets/alpr_samples")
    return 0


if __name__ == "__main__":
    # Console Windows mặc định cp1252 -> in tiếng Việt bị lỗi khi ghi ra file/pipe.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nĐã dừng.")
        raise SystemExit(130)
