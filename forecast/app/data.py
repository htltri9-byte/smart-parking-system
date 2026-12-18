"""Nguồn dữ liệu huấn luyện: dữ liệu mô phỏng hoặc bảng `sessions` trong CSDL.

Mỗi dòng dữ liệu là một giờ: đặc trưng (hour, weekday, is_weekend) và nhãn là
số ô đang có xe trong giờ đó (mô phỏng) hoặc số phiên còn trong bãi tại giờ đó
(CSDL thật).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np

FEATURES = ["hour", "weekday", "is_weekend"]

# Tỉ lệ chiếm dụng gốc theo giờ 0..23: đông giờ đi làm (7-9h) và tan làm (17-19h).
HOUR_PROFILE = [
    0.05, 0.05, 0.05, 0.05, 0.05, 0.05,
    0.15, 0.45, 0.75, 0.80, 0.65, 0.55,
    0.50, 0.55, 0.45, 0.50, 0.65, 0.85,
    0.90, 0.75, 0.50, 0.30, 0.15, 0.08,
]
# Hệ số theo thứ (0 = thứ hai ... 6 = chủ nhật): cuối tuần vắng hơn.
WEEKDAY_FACTOR = [1.0, 1.0, 1.0, 1.0, 1.0, 0.75, 0.55]


@dataclass(frozen=True)
class Dataset:
    source: str  # "simulated" | "database"
    x: np.ndarray  # (n, 3) float: hour, weekday, is_weekend
    y: np.ndarray  # (n,) float: số ô chiếm dụng
    start: str  # ISO thời điểm mẫu đầu
    end: str  # ISO thời điểm mẫu cuối


def _row(moment: datetime, occupied: float) -> tuple[list[float], float]:
    weekday = moment.weekday()
    return [float(moment.hour), float(weekday), 1.0 if weekday >= 5 else 0.0], occupied


def _floor_hour(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def simulate(
    slots_total: int,
    days: int = 56,
    seed: int = 42,
    now: datetime | None = None,
) -> Dataset:
    """Sinh dữ liệu giờ trong `days` ngày gần nhất (mô phỏng, có nhiễu cố định seed)."""
    rng = np.random.default_rng(seed)
    end = _floor_hour(now or datetime.now(timezone.utc))
    start = end - timedelta(days=days)
    xs: list[list[float]] = []
    ys: list[float] = []
    stamps: list[datetime] = []
    moment = start
    while moment <= end:
        base = HOUR_PROFILE[moment.hour] * WEEKDAY_FACTOR[moment.weekday()]
        noise = float(rng.normal(0.0, 0.35))
        occupied = float(np.clip(slots_total * base + noise, 0.0, float(slots_total)))
        row, target = _row(moment, occupied)
        xs.append(row)
        ys.append(target)
        stamps.append(moment)
        moment += timedelta(hours=1)
    return Dataset(
        source="simulated",
        x=np.asarray(xs, dtype=float),
        y=np.asarray(ys, dtype=float),
        start=stamps[0].isoformat(),
        end=stamps[-1].isoformat(),
    )


def from_sessions(
    rows: list[tuple[datetime, datetime | None]],
    slots_total: int,
    now: datetime | None = None,
    days: int = 56,
) -> Dataset | None:
    """Chuyển (entry_time, exit_time) thành chuỗi giờ: số phiên còn trong bãi tại mỗi giờ."""
    if not rows:
        return None
    end = _floor_hour(now or datetime.now(timezone.utc))
    start_limit = end - timedelta(days=days)
    normalized: list[tuple[datetime, datetime | None]] = []
    for entry, exit_time in rows:
        entry_utc = entry.replace(tzinfo=timezone.utc) if entry.tzinfo is None else entry.astimezone(timezone.utc)
        exit_utc: datetime | None = None
        if exit_time is not None:
            exit_utc = exit_time.replace(tzinfo=timezone.utc) if exit_time.tzinfo is None else exit_time.astimezone(timezone.utc)
        normalized.append((entry_utc, exit_utc))

    first_entry = _floor_hour(min(entry for entry, _ in normalized))
    start = max(first_entry, start_limit)
    xs: list[list[float]] = []
    ys: list[float] = []
    stamps: list[datetime] = []
    moment = start
    while moment <= end:
        occupied = sum(1 for entry, exit_time in normalized if entry <= moment and (exit_time is None or exit_time > moment))
        row, target = _row(moment, float(min(occupied, slots_total)))
        xs.append(row)
        ys.append(target)
        stamps.append(moment)
        moment += timedelta(hours=1)
    return Dataset(
        source="database",
        x=np.asarray(xs, dtype=float),
        y=np.asarray(ys, dtype=float),
        start=stamps[0].isoformat(),
        end=stamps[-1].isoformat(),
    )


def load_from_database(
    database_url: str,
    slots_total: int,
    min_sessions: int,
    now: datetime | None = None,
    days: int = 56,
) -> tuple[Dataset | None, int]:
    """Đọc bảng `sessions` trong PostgreSQL. Trả (dataset, tổng số phiên).

    dataset = None khi số phiên < min_sessions (chưa đủ dữ liệu thật để huấn luyện).
    """
    import psycopg

    conninfo = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(conninfo, connect_timeout=3) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM sessions")
        count = int(cur.fetchone()[0])
        if count < min_sessions:
            return None, count
        cur.execute("SELECT entry_time, exit_time FROM sessions ORDER BY entry_time")
        rows: list[tuple[datetime, datetime | None]] = [(entry, exit_time) for entry, exit_time in cur.fetchall()]
    return from_sessions(rows, slots_total, now=now, days=days), count
