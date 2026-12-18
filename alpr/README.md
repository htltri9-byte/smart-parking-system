# alpr - nhận diện biển số (giai đoạn 3)

Dịch vụ FastAPI nhận ảnh và trả biển số đã chuẩn hoá theo [docs/CONTRACT.md](../docs/CONTRACT.md).
Chạy trong Docker (cổng 8001), hoặc chạy trực tiếp bằng Python.

## Endpoint

`POST /recognize` (multipart, trường `image`):

```json
{"plate": "30A-12345", "confidence": 0.94, "valid": true, "ms": 180}
```

- Không đọc ra biển hợp lệ: `{"plate": null, "confidence": 0.0, "valid": false, "ms": 150}` — **vẫn HTTP 200**.
- Thêm `?debug=true` để nhận thêm `"raw"` (chữ OCR thô, gồm cả lần thử CLAHE).
- Ảnh hỏng/không giải mã được: HTTP `400`.

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `OCR_ENGINE` | `rapidocr` | `rapidocr` (PP-OCR qua ONNX, nhẹ) hoặc `easyocr` (cần cài thêm + torch) |
| `OCR_USE_CLS` | `0` | `1` = bật model phân loại hướng xoay của RapidOCR (chậm hơn ~25%, chỉ cần khi ảnh bị xoay) |
| `OCR_THREADS` | `4` | số luồng ONNX; đo thực tế 4 luồng nhanh nhất trong Docker Desktop |
| `PLATE_DETECTOR` | `roi` | `roi` = cắt vùng cố định; `yolo_onnx` = YOLOv8n ONNX; `yolo` = YOLOv8 qua ultralytics (**để sẵn, chưa dùng**) |
| `ROI` | rỗng = toàn ảnh | `"x1,y1,x2,y2"` tỉ lệ 0–1, ví dụ `0.1,0.6,0.9,0.95` |
| `YOLO_WEIGHTS` | rỗng | đường dẫn trọng số khi `PLATE_DETECTOR=yolo` |
| `YOLO_ONNX` | `/models/yolov8n_edge.onnx` | file `.onnx` khi `PLATE_DETECTOR=yolo_onnx` (trong Docker: `/models` là `./models` gắn read-only) |
| `YOLO_CONF` | `0.25` | ngưỡng tin cậy YOLO |
| `YOLO_IOU` | `0.45` | ngưỡng IoU cho NMS của YOLO ONNX |
| `YOLO_PAD` | `0.08` | tỉ lệ nới rộng vùng biển trước khi OCR |
| `MIN_PLATE_WIDTH` | `480` | vùng biển hẹp hơn thì phóng to trước khi OCR |

## Chạy trong Docker (khuyến nghị)

```bash
docker compose build alpr
docker compose up -d alpr
curl -F image=@anh.jpg http://localhost:8001/recognize
curl -F image=@anh.jpg "http://localhost:8001/recognize?debug=true"
```

Log khởi động có dòng `ALPR khởi động: ocr=rapidocr detector=roi roi=-` và `Warmup xong sau N ms`
(model được nạp một lần, ảnh trắng chạy thử để lần gọi đầu không bị chậm).

## Chạy trực tiếp (không Docker)

```bash
cd alpr
python -m venv .venv && .\.venv\Scripts\Activate.ps1     # Windows PowerShell
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

## Bật detector YOLOv8n ONNX (`yolo_onnx`)

```bash
# 1) tải trọng số công khai (~11,6 MB, MIT) vào models/ - kiểm tra SHA-256
python tools/yolo/download_weights.py
# 2) bật trong .env
#    PLATE_DETECTOR=yolo_onnx
#    YOLO_ONNX=/models/yolov8n_edge.onnx
docker compose up -d alpr
curl -s http://localhost:8001/health
# mong đợi: {"status":"ok","ready":true,"detector":"yolo_onnx","yolo_loaded":true}
```

- Không có file model (hoặc nạp lỗi) thì dịch vụ **vẫn khởi động** bằng ROI cố định,
  `/health` trả `"detector":"roi_fallback_vi_thieu_model","yolo_loaded":false` và log có dòng
  `ERROR ... Không nạp được YOLO ONNX ...`.
- YOLO không thấy biển trong một request thì request đó tự dùng ROI; `POST /recognize?debug=true`
  cho biết đã dùng `yolo`, `roi_fallback` hay `roi`.
- Chi tiết nguồn model, giấy phép và cách đánh giá: [docs/YOLO_PRETRAINED.md](../docs/YOLO_PRETRAINED.md).

## Cách hoạt động

1. `detector.py` cắt vùng nghi là biển (`roi`, `yolo_onnx`; `yolo` để sẵn cho giai đoạn sau).
2. Vùng rộng < `MIN_PLATE_WIDTH` px được phóng to (tối đa 4×, nội suy CUBIC).
3. `ocr.py` đọc chữ; nhiều đoạn chữ được ghép: 1 dòng nối theo trục x, **2 dòng (xe máy) ghép dòng trên trước, dòng dưới sau theo toạ độ y**.
4. `plate.py` chuẩn hoá: bỏ ký tự ngoài `A-Z0-9`, sửa nhầm theo vị trí (số: `O→0 I→1 B→8 S→5 Z→2`; chữ: `8→B 0→D 5→S`), khớp mẫu ô tô / xe máy, xuất `"30A-12345"`.
5. Bản gốc không ra biển hợp lệ thì thử lại trên bản tăng tương phản **CLAHE**.

## Kiểm thử

```bash
# test tự động (cần requirements-dev.txt: pytest + onnx)
# Trên máy host Python 3.14 không cài được rapidocr-onnxruntime==1.4.4 -> chạy trong container alpr:
docker compose run --rm --no-deps -v "$(pwd -W)/alpr/tests:/tests:ro" alpr \
  sh -c "pip install pytest==9.2.0 onnx==1.23.2 && cd /app && python -m pytest /tests -q"
# Kết quả 17/12/2026: 55 passed. Cách chạy trên Python 3.12 có sẵn các gói:
#   pip install -r requirements.txt -r requirements-dev.txt && python -m pytest tests -q

# ảnh biển rõ nét -> phải ra đúng số
curl -F image=@bien-so.jpg http://localhost:8001/recognize

# ảnh trắng / không có biển -> HTTP 200, plate null, valid false
curl -F image=@trang.jpg http://localhost:8001/recognize

# đo thời gian
curl -s -F image=@bien-so.jpg http://localhost:8001/recognize | python -c "import json,sys;print(json.load(sys.stdin)['ms'])"
```

Mục tiêu < 500 ms/ảnh trên CPU (đo bằng trường `ms`). Số đo thực tế trên laptop i5/Ryzen 4 nhân
(Docker Desktop, `OCR_USE_CLS=0`, `OCR_THREADS=4`): ảnh 1280×720 có biển ≈ **320 ms**, ảnh biển
phóng to 900×300 (biển chiếm gần hết khung) ≈ **550 ms** — trường hợp nặng nhất vẫn xấp xỉ ngưỡng.

Với `PLATE_DETECTOR=yolo_onnx` + trọng số thật (`models/yolov8n_edge.onnx`), bench 15 ảnh mẫu ngày
17/12/2026: đúng 15/15, `detector_used=yolo` 15/15, nhưng p50 **1010–1025 ms**, p95 **1790–1937 ms**,
0/15 ảnh dưới 500 ms (máy chạy chậm hơn máy đã ghi bảng cũ 556/938 ms). Xem `results/alpr_summary.csv`.
Tài nguyên container khi chạy bench: xem `results/docker_resources.csv` và `tools/measure_resources.py`.

## Ghi chú

- Vùng ROI mặc định là toàn bộ ảnh: với ảnh chụp cả ô tô, đặt `ROI` quanh biển sẽ nhanh và chính xác hơn.
- `PLATE_DETECTOR=yolo` cần `ultralytics` + trọng số; chưa cài nên sẽ báo lỗi rõ ràng nếu bật.
- Chữ series hợp lệ: `ABCDEFGHKLMNPRSTUVXYZ` (không có I, J, O, Q, W).
