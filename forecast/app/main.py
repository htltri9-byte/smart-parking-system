"""API service forecast theo docs/CONTRACT.md: GET /health, GET /forecast."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse

from .config import Settings, settings
from .data import load_from_database, simulate
from .model import build_forecast, load_model, save_model, train

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("forecast")

bundle: dict[str, object] | None = None


def prepare_bundle(cfg: Settings) -> dict[str, object]:
    """Chọn nguồn dữ liệu theo thứ tự: CSDL thật (đủ phiên) → model đã lưu → mô phỏng."""
    db_short = False
    db_count = 0
    if cfg.database_url:
        try:
            dataset, count = load_from_database(
                cfg.database_url,
                cfg.slots_total,
                cfg.min_real_sessions,
                days=cfg.sim_days,
            )
            if dataset is not None:
                trained = train(dataset, cfg.slots_total, cfg.random_seed)
                log.info(
                    "Huấn luyện từ CSDL thật: %d phiên, %d mẫu giờ, MAE=%.3f",
                    count,
                    trained["n_samples"],
                    trained["mae"],
                )
                try:
                    save_model(trained, cfg.model_path)
                except OSError as exc:  # chỉ cảnh báo, không chặn dịch vụ
                    log.warning("Không lưu được model: %s", exc)
                return trained
            db_short = True
            db_count = count
            log.info("CSDL có %d phiên (< %d) - dùng model mô phỏng", count, cfg.min_real_sessions)
        except Exception as exc:  # DB chưa sẵn sàng / sai URL: không chặn dịch vụ
            log.warning("Không đọc được CSDL (%s) - dùng model mô phỏng", exc)

    try:
        loaded = load_model(cfg.model_path)
        if loaded.get("source") == "database" and db_short:
            # Model đã lưu huấn luyện từ CSDL nhưng nay CSDL không còn đủ phiên (ví dụ đã xoá dữ liệu thử).
            log.warning(
                "Model đã lưu huấn luyện từ CSDL nhưng CSDL chỉ còn %d phiên (< %d) - huấn luyện lại từ mô phỏng",
                db_count,
                cfg.min_real_sessions,
            )
        elif int(loaded.get("slots_total", -1)) == cfg.slots_total:
            log.info(
                "Nạp model đã lưu: source=%s slots_total=%s n_samples=%s",
                loaded.get("source"),
                loaded.get("slots_total"),
                loaded.get("n_samples"),
            )
            return loaded
        else:
            log.warning("Model lưu có slots_total khác %d - huấn luyện lại", cfg.slots_total)
    except FileNotFoundError:
        pass
    except Exception as exc:
        log.warning("Không nạp được model đã lưu (%s) - huấn luyện lại", exc)

    dataset = simulate(cfg.slots_total, days=cfg.sim_days, seed=cfg.random_seed)
    trained = train(dataset, cfg.slots_total, cfg.random_seed)
    log.info(
        "Huấn luyện từ dữ liệu mô phỏng: %d mẫu giờ, MAE=%.3f (tập test)",
        trained["n_samples"],
        trained["mae"],
    )
    try:
        save_model(trained, cfg.model_path)
    except OSError as exc:
        log.warning("Không lưu được model: %s", exc)
    return trained


@asynccontextmanager
async def lifespan(app: FastAPI):
    global bundle
    log.info("Forecast khởi động: slots_total=%d min_real_sessions=%d", settings.slots_total, settings.min_real_sessions)
    bundle = prepare_bundle(settings)
    log.info("Model sẵn sàng: source=%s", bundle["source"])
    yield
    bundle = None


app = FastAPI(title="Smart Parking Forecast", lifespan=lifespan)


@app.get("/health")
def health() -> JSONResponse:
    """200 khi model đã nạp xong; 503 trong lúc khởi động (dùng cho healthcheck)."""
    ready = bundle is not None
    return JSONResponse(
        {
            "status": "ok" if ready else "error",
            "ready": ready,
            "model_loaded": ready,
            "data_source": str(bundle["source"]) if ready else None,
        },
        status_code=200 if ready else 503,
    )


@app.get("/forecast")
def forecast(hours: int = Query(6, ge=1, le=24)) -> dict[str, object]:
    if bundle is None:
        raise HTTPException(status_code=503, detail="Forecast đang khởi động")
    return build_forecast(bundle, hours)
