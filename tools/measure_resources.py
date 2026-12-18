"""Đo CPU/RAM các container Docker theo thời gian (giai đoạn tối ưu tài nguyên).

Chỉ dùng thư viện chuẩn + lệnh `docker stats` (Docker Desktop phải đang chạy).
Chạy:
    python tools/measure_resources.py --label idle --samples 5 --interval 1
    python tools/measure_resources.py --label alpr_load --samples 10 --interval 1

Kết quả ghi nối vào results/docker_resources.csv (tạo mới nếu chưa có):
    label,timestamp,container,cpu_pct,mem_mib,mem_pct
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COLUMNS = ("label", "timestamp", "container", "cpu_pct", "mem_mib", "mem_pct")
_MEM_UNITS = {"B": 1.0, "KiB": 1 / 1024, "MiB": 1.0, "GiB": 1024.0}


def to_mib(text: str) -> float | None:
    """'108.3MiB' -> 108.3 ; '1.2GiB' -> 1228.8 ; không đọc được -> None."""
    match = re.match(r"^\s*([0-9.]+)\s*(B|KiB|MiB|GiB)\s*$", text)
    if not match:
        return None
    return float(match.group(1)) * _MEM_UNITS[match.group(2)]


def to_percent(text: str) -> float | None:
    match = re.match(r"^\s*([0-9.]+)\s*%\s*$", text)
    return float(match.group(1)) if match else None


def sample() -> list[dict[str, object]]:
    """Chạy `docker stats --no-stream` một lần, trả danh sách container."""
    result = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"docker stats lỗi: {result.stderr.strip() or result.stdout.strip()}")
    rows: list[dict[str, object]] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        item = json.loads(line)
        mem_usage = str(item.get("MemUsage", ""))
        rows.append(
            {
                "container": item.get("Name", ""),
                "cpu_pct": to_percent(str(item.get("CPUPerc", ""))),
                "mem_mib": to_mib(mem_usage.split("/")[0]),
                "mem_pct": to_percent(str(item.get("MemPerc", ""))),
            }
        )
    return sorted(rows, key=lambda row: str(row["container"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Đo CPU/RAM container Docker, ghi CSV.")
    parser.add_argument("--label", default="idle", help="nhãn cho lần đo (idle, alpr_load, soak...)")
    parser.add_argument("--samples", type=int, default=5, help="số lần lấy mẫu")
    parser.add_argument("--interval", type=float, default=1.0, help="giây giữa 2 lần lấy mẫu")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("results/docker_resources.csv"),
        help="file CSV ghi nối kết quả",
    )
    args = parser.parse_args(argv)
    if args.samples < 1 or args.interval < 0:
        raise SystemExit("--samples phải >= 1 và --interval phải >= 0")

    args.csv.parent.mkdir(parents=True, exist_ok=True)
    new_file = not args.csv.is_file()
    collected: list[dict[str, object]] = []

    for index in range(1, args.samples + 1):
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rows = sample()
        for row in rows:
            collected.append({"label": args.label, "timestamp": stamp, **row})
        total_mem = sum(float(row["mem_mib"] or 0.0) for row in rows)
        total_cpu = sum(float(row["cpu_pct"] or 0.0) for row in rows)
        print(
            f"[{index}/{args.samples}] {args.label}: {len(rows)} container | "
            f"RAM tổng {total_mem:.1f} MiB | CPU tổng {total_cpu:.2f}%",
            flush=True,
        )
        if index < args.samples:
            time.sleep(args.interval)

    with args.csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        if new_file:
            writer.writeheader()
        for row in collected:
            writer.writerow(row)

    print(f"Đã ghi {len(collected)} dòng vào {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
