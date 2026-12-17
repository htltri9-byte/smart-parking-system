# forecast - AI dự báo mật độ bãi xe

Module này phục vụ giai đoạn 6 của đề tài: thống kê và dự báo mật độ bãi xe.

## Cách chạy (phát triển, SQLite)

```bash
cd backend
DATABASE_URL=sqlite:///./parking.db uvicorn app.main:app --reload
curl http://localhost:8000/api/stats
curl "http://localhost:8000/api/forecast?hours=6"
```

## Huấn luyện Random Forest (tuỳ chọn, cần scikit-learn)

```bash
cd forecast
python train_rf.py --days 14
```

Script sinh dữ liệu theo giờ từ CSDL (hoặc dữ liệu mô phỏng nếu CSDL rỗng), huấn luyện
`RandomForestRegressor` dự đoán số lượt vào theo giờ trong ngày, lưu `model.pkl` và
`metrics.json`. Kết quả chỉ để báo cáo/thí nghiệm; backend dùng phương pháp trung bình
động theo giờ (không phụ thuộc scikit-learn) để nhẹ và ổn định.
