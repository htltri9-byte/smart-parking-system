"""Tổng hợp số đo phần cứng trong results/hw_measurements.csv.

Chạy:  python tools/summarize_hw.py
       python tools/summarize_hw.py --input duong/dan/khac.csv --output results/hw_summary.csv

File vào có cột: metric, unit, trial, value, note. Dòng có value trống hoặc không phải số thì bỏ qua
(in số dòng bị bỏ). Script chỉ đọc số đã đo tay, không tự sinh số liệu.
In bảng markdown n, min, p50, p95, max theo metric và ghi CSV tổng hợp.
"""
import argparse
import csv
import sys
from collections import OrderedDict
from pathlib import Path

DEFAULT_INPUT = Path("results/hw_measurements.csv")
DEFAULT_OUTPUT = Path("results/hw_summary.csv")
SUMMARY_COLUMNS = ("metric", "unit", "n", "min", "p50", "p95", "max")


def percentile(values: list[float], percent: float) -> float:
    """Nội suy tuyến tính - cùng cách tính với export_latency.py."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * percent / 100.0
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def read_measurements(path: Path) -> tuple[OrderedDict[str, dict], int]:
    groups: OrderedDict[str, dict] = OrderedDict()
    skipped = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"metric", "unit", "value"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            sys.exit(f"{path}: cần có cột metric, unit, trial, value, note (thiếu {sorted(required - set(reader.fieldnames or []))})")
        for row in reader:
            metric = (row.get("metric") or "").strip()
            raw_value = (row.get("value") or "").strip().replace(",", ".")
            if not metric and not raw_value:
                continue
            try:
                value = float(raw_value)
            except ValueError:
                skipped += 1
                continue
            unit = (row.get("unit") or "").strip()
            group = groups.setdefault(metric, {"unit": unit, "values": []})
            group["values"].append(value)
    return groups, skipped


def fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def build_summary(groups: OrderedDict[str, dict]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for metric, group in groups.items():
        values = group["values"]
        rows.append(
            {
                "metric": metric,
                "unit": group["unit"],
                "n": str(len(values)),
                "min": fmt(min(values)),
                "p50": fmt(percentile(values, 50)),
                "p95": fmt(percentile(values, 95)),
                "max": fmt(max(values)),
            }
        )
    return rows


def print_markdown(rows: list[dict[str, str]]) -> None:
    if not rows:
        print("(chưa có số đo nào — results/hw_measurements.csv chỉ có dòng tiêu đề)")
        return
    print("| metric | đơn vị | n | min | p50 | p95 | max |")
    print("|---|---|---:|---:|---:|---:|---:|")
    for row in rows:
        print(
            f"| {row['metric']} | {row['unit']} | {row['n']} | {row['min']} | "
            f"{row['p50']} | {row['p95']} | {row['max']} |"
        )


def write_summary(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tổng hợp results/hw_measurements.csv thành bảng n/min/p50/p95/max.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="CSV số đo tay")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="CSV tổng hợp ghi ra")
    args = parser.parse_args(argv)

    if not args.input.exists():
        sys.exit(f"Không thấy {args.input}. Tạo file với dòng tiêu đề: metric,unit,trial,value,note")

    groups, skipped = read_measurements(args.input)
    rows = build_summary(groups)
    print_markdown(rows)
    if skipped:
        print(f"Bỏ qua {skipped} dòng không có value hợp lệ.")
    write_summary(args.output, rows)
    print(f"\nĐã ghi {args.output} ({len(rows)} metric).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
