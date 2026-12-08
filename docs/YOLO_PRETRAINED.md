# YOLOv8n phát hiện biển số: dùng trọng số có sẵn (không cần ảnh huấn luyện)

## Nguồn
- Model: https://huggingface.co/neitpm/vn-plate-detection-benchmark (giấy phép **MIT**), mã nguồn https://github.com/neitpm/vn-plate
- File dùng: `weights/yolov8n_edge.onnx` (khoảng 11,6 MB, đầu vào **224x224**, một lớp `plate`).
- Số liệu tác giả công bố cho **bản ONNX 224x224** trên bộ test 101 ảnh của họ (ban ngày):
  **mAP@0.5 = 99,25%**, **mAP@[0.5:0.95] = 68,82%**, **recall = 96,0%**.
- Recall theo kích thước biển: **nhỏ 79,4%**, **vừa 98,0%**, **lớn 100%**.
- Con số **99,5% mAP@0.5 là của bản 640x640**, không phải bản ONNX 224 đang dùng - đừng trích nhầm.
- Vì recall giảm mạnh với biển nhỏ, nên để biển chiếm **khoảng 3-6% diện tích khung hình trở lên**
  (khung 1280x720 thì biển rộng tối thiểu ~150x60 px).
- **Biển 2 dòng (xe máy) và biển dài có thể bị bỏ sót** - bắt buộc thử trên ảnh của nhóm trước
  khi bật mặc định.
- Điểm tin cậy **dưới khoảng 0,4** cần xem lại bằng `try_onnx.py` (mở `box_*.jpg`, `crop_*.jpg`)
  trước khi tin kết quả.
- Đây là kết quả của tác giả trên dữ liệu của họ. **Chưa phải kết quả trên mô hình của nhóm**, nên bắt buộc tự kiểm tra (bước 3).

## Các bước
1. Chép các file trong gói này vào repo (cùng cấu trúc thư mục).
2. Tải trọng số (tự kiểm tra SHA-256): `python tools/yolo/download_weights.py`
3. **Thử trên ảnh thật** (vài ảnh xe/biển số bất kỳ: chụp bằng điện thoại, ảnh từ mô hình):
   `python tools/yolo/try_onnx.py --dir anh-thu --out results/yolo_try`
   Mở `results/yolo_try/box_*.jpg` xem khung xanh có đúng biển không, `crop_*.jpg` có đủ cả biển không.
4. Tích hợp vào dịch vụ ALPR (bên dưới), rồi chạy `tools/bench_alpr.py` khi đã có ảnh có nhãn.
5. Ghi kết quả vào báo cáo: số liệu của nhóm, kèm nguồn model.

## Tích hợp vào `alpr/`
`alpr/app/config.py`, thêm vào lớp Settings:
```python
yolo_onnx: str = os.getenv("YOLO_ONNX", "/models/yolov8n_edge.onnx")
yolo_conf: float = float(os.getenv("YOLO_CONF", "0.25"))
yolo_iou: float = float(os.getenv("YOLO_IOU", "0.45"))
yolo_pad: float = float(os.getenv("YOLO_PAD", "0.08"))
```
`alpr/app/detector.py`, thêm nhánh vào `build_detector()`:
```python
if settings.plate_detector == "yolo_onnx":
    from .detector_onnx import FallbackDetector, YoloOnnxDetector
    return OnnxFallbackDetector(
        YoloOnnxDetector(settings.yolo_onnx, conf=settings.yolo_conf, iou=settings.yolo_iou,
                         pad=settings.yolo_pad, max_candidates=settings.max_candidates),
        RoiDetector())
```
(Nếu YOLO không thấy biển thì tự dùng ROI cố định, `last_mode` ghi lại đã dùng chế độ nào.)

`docker-compose.yml`, dịch vụ `alpr`:
```yaml
    environment:
      PLATE_DETECTOR: yolo_onnx
      YOLO_ONNX: /models/yolov8n_edge.onnx
    volumes:
      - ./models:/models:ro
```
Cách này dùng ONNX Runtime (đã có sẵn khi cài rapidocr-onnxruntime), **không cần torch/ultralytics**, image Docker nhẹ và chạy CPU nhanh.

## Nếu YOLO bỏ sót biển trên mô hình của nhóm
- Hạ `YOLO_CONF` (ví dụ 0,15) hoặc đặt camera gần biển hơn.
- Xuất ONNX độ phân giải 640 từ file `.pt` cùng repo bằng Google Colab: `YOLO("yolov8n_edge.pt").export(format="onnx", imgsz=640)`. Chỉ tải `.pt` từ nguồn tin cậy, vì `.pt` có thể chứa mã. Ưu tiên `.onnx`.
- Tinh chỉnh thêm bằng ảnh của nhóm khi bạn cùng nhóm đã chụp (xem `tools/yolo/README.md`).

## Bộ dữ liệu công khai (nếu cần huấn luyện/tinh chỉnh)
Roboflow Universe (cần tài khoản Roboflow miễn phí để tải, kiểm tra lại giấy phép trước khi dùng):
- Vietnamese Car License Plate, 8.255 ảnh, ghi Public Domain: https://universe.roboflow.com/cuong-ta-ulxex/vietnamese-car-license-plate
- Vietnam_Plate, CC BY 4.0: https://universe.roboflow.com/nxtlprdata/vietnam_plate-qttk8
- Vietnamese License Plates, CC BY 4.0: https://universe.roboflow.com/quinnng/vietnamese-license-plates

## Cách ghi trong báo cáo
"Detector YOLOv8n là trọng số công khai của bên thứ ba (giấy phép MIT), nhóm không tự huấn luyện. Nhóm đánh giá lại trên ảnh chụp từ mô hình." Ghi rõ nguồn, và dùng số liệu đo bằng ảnh của nhóm, không dùng số của tác giả.

## Đã kiểm tra / chưa kiểm tra
- Đã chạy `pytest alpr/tests` (52 test, qua hết): model ONNX giả kiểm tra đổi tọa độ letterbox về ảnh gốc, NMS, ngưỡng điểm, đầu ra đảo chiều, đọc kích thước đầu vào 224 và 640, fallback ROI, lỗi thiếu file; kèm 2 test tích hợp adapter.
- **Đã chạy với trọng số thật**: `download_weights.py` tải 12.117.766 byte, SHA-256 khớp hằng số trong script; `try_onnx.py` trên 4 ảnh biển lấy từ Wikimedia Commons tìm thấy biển ở 3/4 ảnh, p50 6,6 ms/p95 7,3 ms (CPU, 224x224). Đây là ảnh internet, **không phải ảnh của nhóm**.
- Trên ảnh thử đó: biển 1 dòng chụp gần thì khung sát biển (điểm 0,93), biển 2 dòng bị bỏ sót, ảnh xe ở xa chỉ bắt được biển bên phải (điểm 0,28) - đúng như cảnh báo recall ở trên.
- **Chưa kiểm tra**: độ chính xác trên ảnh chụp từ mô hình của nhóm (chưa có ảnh có nhãn), `POST /recognize` đầu-cuối với RapidOCR (máy kiểm thử chỉ có Python 3.14, RapidOCR cần < 3.13), và `/health` trong Docker (`yolo_loaded: true`).
