"""Kiểm thử service forecast: dữ liệu mô phỏng, huấn luyện, dự báo và API.

Chạy trong container forecast (Python 3.12):
    docker compose run --rm --no-deps -v "$(pwd -W)/forecast/tests:/tests:ro" forecast \
      sh -c "pip install pytest==9.2.0 httpx==0.28.1 && cd /app && python -m pytest /tests -q"
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

from app.data import from_sessions, simulate  # noqa: E402
from app.model import build_forecast, forecast_next, load_model, save_model, train  # noqa: E402

NOW = datetime(2026, 12, 17, 13, 20, tzinfo=timezone.utc)


def test_simulate_shape_bounds_and_features() -> None:
    dataset = simulate(slots_total=4, days=7, seed=1, now=NOW)
    assert dataset.source == "simulated"
    assert len(dataset.x) == len(dataset.y) == 7 * 24 + 1
    assert dataset.x.shape[1] == 3
    assert dataset.y.min() >= 0.0 and dataset.y.max() <= 4.0
    assert {int(row[0]) for row in dataset.x} == set(range(24))


def test_simulate_is_deterministic() -> None:
    first = simulate(slots_total=4, days=3, seed=7, now=NOW)
    second = simulate(slots_total=4, days=3, seed=7, now=NOW)
    assert (first.y == second.y).all()


def test_from_sessions_counts_sessions_inside_parking() -> None:
    rows = [
        (datetime(2026, 12, 17, 8, 10, tzinfo=timezone.utc), datetime(2026, 12, 17, 10, 30, tzinfo=timezone.utc)),
        (datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc), None),
    ]
    dataset = from_sessions(rows, slots_total=4, now=NOW, days=1)
    assert dataset is not None and dataset.source == "database"
    # 10:00 có xe thứ nhất, 11:00 chỉ còn xe thứ hai (chưa ra)
    at_10 = [int(row[0]) for row, y in zip(dataset.x, dataset.y) if row[0] == 10.0]
    assert at_10 and max(dataset.y) == 2.0


def test_from_sessions_empty_returns_none() -> None:
    assert from_sessions([], slots_total=4, now=NOW) is None


def test_train_forecast_and_roundtrip(tmp_path) -> None:
    dataset = simulate(slots_total=4, days=28, seed=3, now=NOW)
    bundle = train(dataset, slots_total=4, seed=3)
    assert bundle["n_samples"] == len(dataset.y)
    assert bundle["n_train"] + bundle["n_test"] == bundle["n_samples"]
    assert bundle["mae"] < 1.0  # dữ liệu mô phỏng có nhiễu nhỏ, RF học được profile giờ

    path = str(tmp_path / "rf.joblib")
    save_model(bundle, path)
    loaded = load_model(path)
    assert loaded["source"] == "simulated" and loaded["slots_total"] == 4

    items = forecast_next(loaded, hours=6, now=NOW)
    assert len(items) == 6
    assert [item["hour"] for item in items] == [14, 15, 16, 17, 18, 19]
    assert items[0]["time"].startswith("2026-12-17T14:00:00")
    for item in items:
        assert 0.0 <= item["predicted_occupied"] <= 4.0
        assert item["predicted_free"] >= 0.0
        assert round(item["predicted_occupied"] + item["predicted_free"], 1) == 4.0
        assert 0.0 <= item["occupancy_pct"] <= 100.0


def test_forecast_hours_out_of_range() -> None:
    dataset = simulate(slots_total=4, days=3, seed=1, now=NOW)
    bundle = train(dataset, slots_total=4)
    try:
        forecast_next(bundle, hours=0, now=NOW)
    except ValueError:
        return
    raise AssertionError("hours=0 phải báo ValueError")


def _database_dataset(days: int = 3) -> object:
    rows = [
        (datetime(2026, 12, d, h, 0, tzinfo=timezone.utc), datetime(2026, 12, d, h, 45, tzinfo=timezone.utc))
        for d in range(1, days + 1)
        for h in range(6, 22)
    ]
    return from_sessions(rows, slots_total=4, now=datetime(2026, 12, days, 23, 0, tzinfo=timezone.utc), days=56)


def test_prepare_bundle_uses_database_when_enough_sessions(monkeypatch, tmp_path) -> None:
    import app.main as main_module
    from app.config import Settings

    dataset = _database_dataset()
    monkeypatch.setattr(main_module, "load_from_database", lambda *a, **k: (dataset, 300))
    cfg = Settings(database_url="postgresql://x/y", model_path=str(tmp_path / "m.joblib"), sim_days=3)
    bundle = main_module.prepare_bundle(cfg)
    assert bundle["source"] == "database"


def test_prepare_bundle_ignores_stale_database_model(monkeypatch, tmp_path) -> None:
    """CSDL hết đủ phiên thì không nạp lại model cũ train từ CSDL (tránh báo sai data_source)."""
    import app.main as main_module
    from app.config import Settings

    model_path = str(tmp_path / "m.joblib")
    save_model(train(_database_dataset(), slots_total=4), model_path)
    monkeypatch.setattr(main_module, "load_from_database", lambda *a, **k: (None, 5))
    cfg = Settings(database_url="postgresql://x/y", model_path=model_path, sim_days=3)
    bundle = main_module.prepare_bundle(cfg)
    assert bundle["source"] == "simulated"


def test_api_health_and_forecast(monkeypatch, tmp_path) -> None:
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("FORECAST_MODEL", str(tmp_path / "model.joblib"))
    monkeypatch.setenv("FORECAST_SIM_DAYS", "10")

    import importlib

    import app.config as config_module
    import app.main as main_module

    importlib.reload(config_module)
    importlib.reload(main_module)

    with TestClient(main_module.app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {
            "status": "ok",
            "ready": True,
            "model_loaded": True,
            "data_source": "simulated",
        }

        body = client.get("/forecast", params={"hours": 3}).json()
        assert body["hours"] == 3 and body["slots_total"] == 4
        assert body["data_source"] == "simulated"
        assert len(body["items"]) == 3
        assert set(body["items"][0]) == {
            "time",
            "hour",
            "weekday",
            "predicted_occupied",
            "predicted_free",
            "occupancy_pct",
        }
        assert client.get("/forecast", params={"hours": 0}).status_code == 422
        assert client.get("/forecast", params={"hours": 25}).status_code == 422
        # Nạp lại model đã lưu từ lần huấn luyện trước đó
        assert os.path.isfile(os.path.join(tmp_path, "model.joblib"))
