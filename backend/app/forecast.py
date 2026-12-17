"""Dự báo mật độ bãi xe (giai đoạn 6).

Mô-đun này cung cấp:
- `compute_stats(db)`: thống kê tổng quan từ CSDL.
- `forecast_occupancy(db, hours)`: dự báo số xe trong bãi cho `hours` giờ tới.

Phương pháp: trung bình động theo giờ trong ngày (moving average theo giờ).
Không cần thư viện ML để chạy trong backend; mô-đun `forecast/` ở gốc repo chứa
script huấn luyện Random Forest để báo cáo/thí nghiệm.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Event, ParkingSession, Slot


def compute_stats(db: Session) -> dict[str, Any]:
    """Thống kê tổng quan từ CSDL."""
    total_sessions = db.scalar(select(func.count()).select_from(ParkingSession)) or 0
    inside = db.scalar(
        select(func.count()).select_from(ParkingSession).where(ParkingSession.status == "inside")
    ) or 0
    exited = total_sessions - inside
    total_events = db.scalar(select(func.count()).select_from(Event)) or 0

    slots = db.scalars(select(Slot).order_by(Slot.id)).all()
    slot_total = len(slots)
    slot_occupied = sum(1 for slot in slots if slot.occupied)

    # Thời gian đỗ trung bình (phút) của các phiên đã ra.
    durations: list[float] = []
    exited_rows = db.scalars(
        select(ParkingSession).where(ParkingSession.status == "exited")
    ).all()
    for session in exited_rows:
        if session.exit_time is not None and session.entry_time is not None:
            delta = (session.exit_time - session.entry_time).total_seconds() / 60.0
            if delta >= 0:
                durations.append(delta)
    avg_stay = (sum(durations) / len(durations)) if durations else 0.0

    # Số lượt vào trong 24 giờ gần nhất.
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    entries_24h = db.scalar(
        select(func.count()).select_from(ParkingSession).where(ParkingSession.entry_time >= since)
    ) or 0

    return {
        "total_sessions": int(total_sessions),
        "inside": int(inside),
        "exited": int(exited),
        "total_events": int(total_events),
        "slots": {"total": slot_total, "occupied": slot_occupied},
        "avg_stay_minutes": round(avg_stay, 1),
        "entries_last_24h": int(entries_24h),
    }


def _hourly_entry_counts(db: Session, days: int = 14) -> dict[int, float]:
    """Trung bình số lượt vào theo giờ trong ngày, lấy từ `days` ngày gần nhất."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(
        select(ParkingSession.entry_time).where(ParkingSession.entry_time >= since)
    ).all()
    buckets: dict[int, list[int]] = defaultdict(list)
    # Gom theo (ngày, giờ) trước, rồi trung bình.
    per_day_hour: dict[tuple[int, int, int, int], int] = defaultdict(int)
    for entry_time in rows:
        dt = entry_time.astimezone(timezone.utc) if entry_time.tzinfo else entry_time.replace(tzinfo=timezone.utc)
        per_day_hour[(dt.year, dt.month, dt.day, dt.hour)] += 1
    by_hour: dict[int, list[int]] = defaultdict(list)
    for (year, month, day, hour), count in per_day_hour.items():
        by_hour[hour].append(count)
    result: dict[int, float] = {}
    for hour in range(24):
        values = by_hour.get(hour, [])
        result[hour] = (sum(values) / len(values)) if values else 0.0
    return result


def forecast_occupancy(db: Session, hours: int = 6) -> dict[str, Any]:
    """Dự báo số xe trong bãi cho `hours` giờ tới."""
    hours = max(1, min(hours, 24))
    stats = compute_stats(db)
    current = stats["inside"]
    slot_total = stats["slots"]["total"] or 0
    hourly = _hourly_entry_counts(db)

    # Giả định tỉ lệ ra ≈ tỉ lệ vào trong cùng giờ (đơn giản, đủ cho demo).
    now = datetime.now(timezone.utc)
    predictions: list[dict[str, Any]] = []
    occupied = current
    for step in range(1, hours + 1):
        future = now + timedelta(hours=step)
        hour = future.hour
        predicted_entries = hourly.get(hour, 0.0)
        # Số xe ra ≈ số xe vào trung bình cùng giờ (giữ occupancy ổn định).
        predicted_exits = predicted_entries * 0.8
        occupied = max(0, min(slot_total if slot_total else occupied + predicted_entries, occupied + predicted_entries - predicted_exits))
        predictions.append(
            {
                "hour": future.replace(minute=0, second=0, microsecond=0).isoformat(),
                "predicted_entries": round(predicted_entries, 2),
                "predicted_occupied": int(round(occupied)),
            }
        )

    method = "moving_average_hourly" if any(v > 0 for v in hourly.values()) else "current_only"
    return {
        "generated_at": now.isoformat(),
        "hours": hours,
        "method": method,
        "current_occupied": current,
        "slot_total": slot_total,
        "predictions": predictions,
    }
