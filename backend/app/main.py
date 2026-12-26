import asyncio
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select, text

from .config import settings
from .db import SessionLocal, init_db
from .models import Event, GateTrace, ParkingSession, Slot
from .gate_flow import ManualPlateError
from .mqtt_client import bridge, iso, slot_to_dict
from .plate import format_plate
from .traces import trace_to_dict, traces_to_csv
from .ws import manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("backend")


def seed_slots() -> None:
    with SessionLocal() as db:
        for i in range(1, settings.num_slots + 1):
            if db.get(Slot, i) is None:
                db.add(Slot(id=i, occupied=False))
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_slots()
    bridge.start(asyncio.get_running_loop())
    yield
    bridge.stop()


app = FastAPI(title="Smart Parking Backend", lifespan=lifespan)


def _db_ok() -> bool:
    """Kiểm tra kết nối CSDL - dùng cho /api/health và healthcheck của Docker."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return True
    except Exception as exc:  # DB tắt, sai mật khẩu, chưa sẵn sàng...
        log.warning("Kiểm tra kết nối DB lỗi: %s", exc)
        return False


@app.get("/api/health")
def health(response: Response):
    """Trả 200 khi MQTT (không bắt buộc) và DB đều ổn; 503 khi DB mất kết nối."""
    db_ok = _db_ok()
    if not db_ok:
        response.status_code = 503
    return {
        "status": "ok" if db_ok else "error",
        "mqtt_connected": bridge.connected,
        "db_connected": db_ok,
    }


@app.get("/api/slots")
def get_slots():
    with SessionLocal() as db:
        slots = db.scalars(
            select(Slot).where(Slot.id <= settings.num_slots).order_by(Slot.id)
        ).all()
        return [slot_to_dict(s) for s in slots]


@app.get("/api/events")
def get_events(limit: int = Query(50, ge=1, le=500)):
    with SessionLocal() as db:
        rows = db.scalars(select(Event).order_by(Event.id.desc()).limit(limit)).all()
        return [
            {"id": e.id, "ts": iso(e.ts), "topic": e.topic, "payload": e.payload}
            for e in rows
        ]


@app.get("/api/plates/suggest")
def suggest_plates(q: str = Query("", max_length=20), limit: int = Query(8, ge=1, le=20)):
    """Gợi ý biển số đã có trong CSDL theo các ký tự đầu (nhập tay nhanh)."""
    prefix = q.strip()
    if len(prefix) < 2:
        return []
    # Tránh ký tự wildcard của LIKE (% và _) trong input của người dùng.
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    with SessionLocal() as db:
        rows = db.scalars(
            select(ParkingSession.plate)
            .where(ParkingSession.plate.ilike(f"{escaped}%", escape="\\"))
            .distinct()
            .order_by(ParkingSession.plate)
            .limit(limit)
        ).all()
    return list(rows)


@app.get("/api/sessions")
def get_sessions(limit: int = Query(50, ge=1, le=500)):
    with SessionLocal() as db:
        rows = db.scalars(select(ParkingSession).order_by(ParkingSession.id.desc()).limit(limit)).all()
        return [
            {
                "id": s.id,
                "plate": s.plate,
                "entry_time": iso(s.entry_time),
                "exit_time": iso(s.exit_time),
                "status": s.status,
                "confidence": s.confidence,
            }
            for s in rows
        ]


@app.get("/api/traces")
def get_traces(limit: int = Query(100, ge=1, le=1000)):
    """Độ trễ chia chặng của các lượt xe gần nhất (giai đoạn 7)."""
    with SessionLocal() as db:
        rows = db.scalars(select(GateTrace).order_by(GateTrace.id.desc()).limit(limit)).all()
        return [trace_to_dict(row) for row in rows]


@app.get("/api/traces.csv")
def download_traces(limit: int = Query(100, ge=1, le=1000)):
    """Tải CSV các lượt gần nhất, kèm cột chặng tính sẵn."""
    with SessionLocal() as db:
        rows = db.scalars(select(GateTrace).order_by(GateTrace.id.desc()).limit(limit)).all()
        body = traces_to_csv(list(rows))
    return Response(
        content="\ufeff" + body,  # BOM để Excel mở đúng tiếng Việt
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="gate_traces.csv"'},
    )


@app.get("/api/stats")
def get_stats():
    """Thống kê hôm nay (ngày UTC của máy chủ) - giai đoạn 6, theo docs/CONTRACT.md."""
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    with SessionLocal() as db:
        entries = db.scalars(
            select(ParkingSession.entry_time).where(
                ParkingSession.entry_time >= start, ParkingSession.entry_time < end
            )
        ).all()
        exits = db.scalar(
            select(func.count()).select_from(ParkingSession).where(
                ParkingSession.exit_time >= start, ParkingSession.exit_time < end
            )
        ) or 0
        inside = db.scalar(
            select(func.count()).select_from(ParkingSession).where(ParkingSession.status == "inside")
        ) or 0
        slots = db.scalars(select(Slot).order_by(Slot.id)).all()

    slots_total = len(slots)
    slots_occupied = sum(1 for slot in slots if slot.occupied)
    hours = Counter(ts.astimezone(timezone.utc).hour for ts in entries)
    peak_hour = None
    peak_entries = 0
    if hours:
        peak_hour, peak_entries = sorted(hours.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    return {
        "date": start.date().isoformat(),
        "entries_today": len(entries),
        "exits_today": int(exits),
        "inside": int(inside),
        "slots_total": slots_total,
        "slots_occupied": slots_occupied,
        "occupancy_pct": round(slots_occupied / slots_total * 100, 1) if slots_total else 0.0,
        "peak_hour": peak_hour,
        "peak_hour_entries": peak_entries,
        "data_source": "database",
    }


@app.get("/api/forecast")
def get_forecast(hours: int = Query(6, ge=1, le=24)):
    """Gọi service forecast; trả nguyên JSON; 503 khi service lỗi (docs/CONTRACT.md)."""
    url = f"{settings.forecast_url}?{urllib.parse.urlencode({'hours': hours})}"
    try:
        with urllib.request.urlopen(url, timeout=settings.http_timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        log.warning("Gọi service forecast lỗi: %s", exc)
        raise HTTPException(status_code=503, detail="Service forecast không sẵn sàng") from exc


class BarrierCommand(BaseModel):
    """Body của POST /api/gate/{gate}/barrier (docs/CONTRACT.md mục 3)."""

    action: Literal["open", "close"]


@app.post("/api/gate/{gate}/barrier", status_code=202)
def control_barrier(gate: Literal["in", "out"], command: BarrierCommand):
    """Điều khiển barrier thủ công từ portal: publish MQTT `gate/<gate>/cmd`.

    Phản hồi của barrier đến qua topic `gate/<gate>/ack` (ESP32 gửi sau khi servo quay xong);
    backend đẩy bản tin đó lên WebSocket `/ws` dạng `event` để portal báo trạng thái.
    """
    if not bridge.connected:
        raise HTTPException(status_code=503, detail="MQTT chưa kết nối")
    topic = f"gate/{gate}/cmd"
    if not bridge.publish(topic, {"barrier": command.action}):
        raise HTTPException(status_code=503, detail="Không publish được lệnh MQTT")
    log.info("Lệnh điều khiển thủ công: %s/%s barrier=%s", settings.mqtt_prefix, topic, command.action)
    return {
        "status": "published",
        "gate": gate,
        "action": command.action,
        "topic": f"{settings.mqtt_prefix}/{topic}",
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


class ManualPlateCommand(BaseModel):
    """Body của POST /api/gate/{gate}/manual (docs/CONTRACT.md mục 3)."""

    plate: str


@app.post("/api/gate/{gate}/manual", status_code=202)
def manual_plate(gate: Literal["in", "out"], command: ManualPlateCommand):
    """Nhập biển thủ công khi camera/ALPR không đọc được.

    Cổng vào: tạo phiên `inside` rồi mở barrier kèm LCD. Cổng ra: đóng phiên `inside`
    theo biển rồi mở barrier. Lệnh mở barrier dùng chung topic `gate/<gate>/cmd` và có
    hẹn giờ tự đóng như lượt xe tự động.
    """
    plate, valid = format_plate(command.plate)
    if not valid or plate is None:
        raise HTTPException(
            status_code=422,
            detail="Biển số không đúng quy định (ví dụ 51F-5555 hoặc 59X2-12345)",
        )
    try:
        if gate == "in":
            result = bridge.gate.manual_entry(plate)
            action = "entry"
        else:
            result = bridge.gate.manual_exit(plate)
            action = "exit"
    except ManualPlateError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    topic = f"{settings.mqtt_prefix}/gate/{gate}/cmd"
    log.info("Nhập biển thủ công: %s gate=%s session=%s", plate, gate, result["session_id"])
    return {
        "status": "published",
        "gate": gate,
        "action": action,
        "plate": plate,
        "session_id": result["session_id"],
        "lcd": result["lcd"],
        "topic": topic,
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()  # giữ kết nối; client không cần gửi gì
    except WebSocketDisconnect:
        manager.disconnect(ws)
