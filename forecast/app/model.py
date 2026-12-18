"""Huấn luyện, lưu/nạp và dự báo bằng Random Forest (scikit-learn)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from .data import FEATURES, Dataset

TEST_FRACTION = 0.2


def train(dataset: Dataset, slots_total: int, seed: int = 42) -> dict[str, object]:
    """Huấn luyện Random Forest; trả bundle (dict) gồm model + thông tin + metric tập test.

    Chia tập test theo thời gian: 20% mẫu cuối. Sau khi đo metric trên tập train,
    model được huấn luyện lại trên toàn bộ dữ liệu để dự báo.
    """
    n = len(dataset.y)
    if n < 10:
        raise ValueError(f"Cần tối thiểu 10 mẫu để huấn luyện, hiện có {n}")
    split = max(1, int(n * (1 - TEST_FRACTION)))
    if split >= n:
        split = n - 1
    x_train, x_test = dataset.x[:split], dataset.x[split:]
    y_train, y_test = dataset.y[:split], dataset.y[split:]

    params: dict[str, object] = {
        "n_estimators": 100,
        "max_depth": 10,
        "random_state": seed,
        "n_jobs": 1,
    }
    eval_model = RandomForestRegressor(**params)
    eval_model.fit(x_train, y_train)
    predicted = eval_model.predict(x_test)
    mae = float(mean_absolute_error(y_test, predicted))
    rmse = float(root_mean_squared_error(y_test, predicted))

    model = RandomForestRegressor(**params)
    model.fit(dataset.x, dataset.y)
    return {
        "model": model,
        "features": list(FEATURES),
        "source": dataset.source,
        "slots_total": int(slots_total),
        "n_samples": n,
        "n_train": split,
        "n_test": n - split,
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "data_start": dataset.start,
        "data_end": dataset.end,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": seed,
    }


def save_model(bundle: dict[str, object], path: str) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    joblib.dump(bundle, path)


def load_model(path: str) -> dict[str, object]:
    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or "model" not in bundle:
        raise ValueError(f"File model không đúng định dạng: {path}")
    return bundle


def forecast_next(bundle: dict[str, object], hours: int, now: datetime | None = None) -> list[dict[str, object]]:
    """Dự báo `hours` giờ tròn kế tiếp, mỗi giờ một phần tử."""
    if hours < 1:
        raise ValueError("hours phải >= 1")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    base = current.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    moments = [base + timedelta(hours=i) for i in range(hours)]
    slots_total = int(bundle["slots_total"])
    x = np.asarray(
        [[float(t.hour), float(t.weekday()), 1.0 if t.weekday() >= 5 else 0.0] for t in moments],
        dtype=float,
    )
    predicted = np.clip(bundle["model"].predict(x), 0.0, float(slots_total))
    items: list[dict[str, object]] = []
    for moment, value in zip(moments, predicted):
        occupied = round(float(value), 1)
        free = round(max(0.0, slots_total - occupied), 1)
        items.append(
            {
                "time": moment.isoformat(),
                "hour": moment.hour,
                "weekday": moment.weekday(),
                "predicted_occupied": occupied,
                "predicted_free": free,
                "occupancy_pct": round(occupied / slots_total * 100, 1) if slots_total else 0.0,
            }
        )
    return items


def build_forecast(bundle: dict[str, object], hours: int, now: datetime | None = None) -> dict[str, object]:
    """Chuỗi JSON trả cho GET /forecast và GET /api/forecast (theo docs/CONTRACT.md)."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return {
        "generated_at": current.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "hours": hours,
        "slots_total": int(bundle["slots_total"]),
        "data_source": str(bundle["source"]),
        "items": forecast_next(bundle, hours, now=current),
    }
