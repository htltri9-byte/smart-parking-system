"""Cấu hình service forecast - đọc từ biến môi trường (AGENTS.md: không hardcode)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    port: int = int(os.getenv("FORECAST_PORT", "8003"))
    slots_total: int = int(os.getenv("SLOTS_TOTAL", "4"))
    # Ưu tiên dữ liệu thật: chỉ huấn luyện từ bảng sessions khi có đủ số phiên này.
    min_real_sessions: int = int(os.getenv("FORECAST_MIN_REAL_SESSIONS", "200"))
    database_url: str = os.getenv("DATABASE_URL", "")
    model_path: str = os.getenv("FORECAST_MODEL", "/app/model/forecast_rf.joblib")
    sim_days: int = int(os.getenv("FORECAST_SIM_DAYS", "56"))
    random_seed: int = int(os.getenv("FORECAST_SEED", "42"))


settings = Settings()
