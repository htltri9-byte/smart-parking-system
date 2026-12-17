"""Huấn luyện Random Forest dự báo số lượt vào theo giờ trong ngày (tuỳ chọn).

Chạy:
    python forecast/train_rf.py --days 14
Cần: scikit-learn, sqlalchemy, python-dotenv (tuỳ chọn).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

try:
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import mean_absolute_error
    SKLEARN_OK = True
except Exception as exc:  # pragma: no cover - thông báo dễ hiểu
    SKLEARN_OK = False
    SKLEARN_ERROR = exc


def load_hourly_counts(days: int = 14) -> dict[int, list[int]]:
    """Lấy số lượt vào theo (ngày, giờ) từ CSDL."""
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from app.models import ParkingSession

    database_url = os.getenv("DATABASE_URL", "sqlite:///../backend/parking.db")
    engine = create_engine(database_url)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    counts: dict[tuple[int, int, int, int], int] = {}
    with Session(engine) as db:
        for (entry_time,) in db.execute(
            select(ParkingSession.entry_time).where(ParkingSession.entry_time >= since)
        ):
            dt = entry_time.astimezone(timezone.utc) if entry_time.tzinfo else entry_time.replace(tzinfo=timezone.utc)
            key = (dt.year, dt.month, dt.day, dt.hour)
            counts[key] = counts.get(key, 0) + 1
    # Gom theo giờ trong ngày.
    by_hour: dict[int, list[int]] = {h: [] for h in range(24)}
    for (year, month, day, hour), value in counts.items():
        by_hour[hour].append(value)
    # Nếu giờ nào chưa có dữ liệu, điền 0.
    for hour in range(24):
        if not by_hour[hour]:
            by_hour[hour].append(0)
    return by_hour


def synthetic_hourly_counts() -> dict[int, list[int]]:
    """Sinh dữ liệu mô phỏng theo giờ nếu CSDL rỗng."""
    import random

    random.seed(42)
    by_hour = {}
    for hour in range(24):
        base = 2 if 8 <= hour <= 18 else 0.5
        values = [max(0, int(random.gauss(base, base * 0.4 + 0.3))) for _ in range(14)]
        by_hour[hour] = values
    return by_hour


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=14)
    args = parser.parse_args()

    if not SKLEARN_OK:
        print(f"Thiếu scikit-learn: {SKLEARN_ERROR}")
        print("Cài: pip install scikit-learn numpy")
        return 1

    by_hour = load_hourly_counts(args.days)
    if all(len(v) == 1 and v[0] == 0 for v in by_hour.values()):
        print("CSDL rỗng, dùng dữ liệu mô phỏng.")
        by_hour = synthetic_hourly_counts()

    # Xây tập huấn luyện: X = giờ trong ngày, y = số lượt vào.
    X = []
    y = []
    for hour in range(24):
        for value in by_hour[hour]:
            X.append([hour])
            y.append(value)
    X_arr = np.array(X)
    y_arr = np.array(y)

    model = RandomForestRegressor(n_estimators=100, random_state=42)
    model.fit(X_arr, y_arr)
    pred = model.predict(X_arr)
    mae = float(mean_absolute_error(y_arr, pred))

    out_dir = Path(__file__).resolve().parent
    import pickle

    with (out_dir / "model.pkl").open("wb") as handle:
        pickle.dump(model, handle)
    metrics = {"mae": round(mae, 3), "samples": len(y_arr)}
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"Huấn luyện xong: MAE={mae:.3f}, mẫu={len(y_arr)}")
    print(f"Đã lưu: {out_dir / 'model.pkl'}, {out_dir / 'metrics.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
