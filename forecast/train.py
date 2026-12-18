"""Huấn luyện mô hình dự báo bằng dòng lệnh, lưu model + metric.

Chạy (từ thư mục gốc repo):
    python forecast/train.py --source auto --model models/forecast_rf.joblib \
        --metrics results/forecast_metrics.csv
    python forecast/train.py --source db --database-url "$DATABASE_URL"
    python forecast/train.py --source sim

--source auto: dùng CSDL thật nếu có đủ phiên (ví dụ khi chạy trong container qua
`docker compose run ... forecast`), ngược lại dùng dữ liệu mô phỏng.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.data import load_from_database, simulate  # noqa: E402
from app.model import save_model, train  # noqa: E402

COLUMNS = ("trained_at", "source", "slots_total", "n_samples", "n_train", "n_test", "mae", "rmse", "data_start", "data_end", "model_path")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Huấn luyện Random Forest dự báo mức chiếm dụng.")
    parser.add_argument("--source", choices=("auto", "sim", "db"), default="auto")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""))
    parser.add_argument("--min-sessions", type=int, default=int(os.getenv("FORECAST_MIN_REAL_SESSIONS", "200")))
    parser.add_argument("--slots", type=int, default=int(os.getenv("SLOTS_TOTAL", "4")))
    parser.add_argument("--days", type=int, default=int(os.getenv("FORECAST_SIM_DAYS", "56")))
    parser.add_argument("--seed", type=int, default=int(os.getenv("FORECAST_SEED", "42")))
    parser.add_argument("--model", type=Path, default=Path("models/forecast_rf.joblib"))
    parser.add_argument("--metrics", type=Path, default=Path("results/forecast_metrics.csv"))
    args = parser.parse_args(argv)

    dataset = None
    if args.source in ("auto", "db"):
        if not args.database_url:
            if args.source == "db":
                raise SystemExit("--source db cần --database-url hoặc biến môi trường DATABASE_URL")
            print("Không có DATABASE_URL - dùng dữ liệu mô phỏng.")
        else:
            dataset, count = load_from_database(args.database_url, args.slots, args.min_sessions, days=args.days)
            if dataset is None:
                if args.source == "db":
                    raise SystemExit(f"CSDL chỉ có {count} phiên (< {args.min_sessions}), chưa đủ để huấn luyện")
                print(f"CSDL có {count} phiên (< {args.min_sessions}) - dùng dữ liệu mô phỏng.")

    if dataset is None:
        dataset = simulate(args.slots, days=args.days, seed=args.seed)

    result = train(dataset, args.slots, args.seed)
    save_model(result, str(args.model))
    args.metrics.parent.mkdir(parents=True, exist_ok=True)
    with args.metrics.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerow(
            {
                "trained_at": result["trained_at"],
                "source": result["source"],
                "slots_total": result["slots_total"],
                "n_samples": result["n_samples"],
                "n_train": result["n_train"],
                "n_test": result["n_test"],
                "mae": result["mae"],
                "rmse": result["rmse"],
                "data_start": result["data_start"],
                "data_end": result["data_end"],
                "model_path": str(args.model),
            }
        )
    print(f"Nguồn dữ liệu : {result['source']}")
    print(f"Mẫu           : {result['n_samples']} (train {result['n_train']} / test {result['n_test']})")
    print(f"MAE / RMSE    : {result['mae']} / {result['rmse']} (trên tập test, thang điểm = số ô)")
    print(f"Model         : {args.model}")
    print(f"Metric        : {args.metrics}")
    print(f"Xong lúc       : {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
