# NETWORK - chia mạng Docker và kế hoạch VLSM cho mạng bãi xe

Có hai phần:

1. **Mạng Docker (chạy thật trên laptop)**: 4 mạng con `/28`, mỗi mạng chỉ chứa các dịch vụ cần nói chuyện với nhau.
2. **Mạng bãi xe (thiết kế cho báo cáo)**: VLSM trên `192.168.50.0/24` cho 4 VLAN. Phần này là **mô phỏng**
   (Cisco Packet Tracer, router-on-a-stick + ACL), chưa chạy trên thiết bị thật.

## 1. Mạng Docker (`docker-compose.yml`)

### 1.1 Subnet

| Mạng | Subnet | Network | Dải host dùng được | Broadcast | Thành viên |
|---|---|---|---|---|---|
| `net_edge` | 172.28.10.0/28 | 172.28.10.0 | 172.28.10.1 – 172.28.10.14 | 172.28.10.15 | portal, backend |
| `net_iot` | 172.28.20.0/28 | 172.28.20.0 | 172.28.20.1 – 172.28.20.14 | 172.28.20.15 | mosquitto, backend |
| `net_data` (internal) | 172.28.30.0/28 | 172.28.30.0 | 172.28.30.1 – 172.28.30.14 | 172.28.30.15 | postgres, backend, forecast |
| `net_ai` | 172.28.40.0/28 | 172.28.40.0 | 172.28.40.1 – 172.28.40.14 | 172.28.40.15 | alpr, forecast, backend |

Mỗi `/28` có 14 địa chỉ dùng được (16 địa chỉ trừ network và broadcast). Docker tự cấp IP trong dải này.

- `backend` là thành viên duy nhất của cả 4 mạng, vì nó là điểm nối giữa portal (edge), broker (iot),
  CSDL (data) và ALPR/forecast (ai).
- `forecast` (giai đoạn 6) nằm ở `net_ai` (để backend gọi) và `net_data` (chỉ để đọc bảng `sessions`
  khi huấn luyện bằng dữ liệu thật; đặt priority 60 > 40 như backend). Nó không nằm ở `net_edge`/`net_iot`.
- `net_data` đặt `internal: true`: portal và mosquitto **không có đường** tới PostgreSQL.
  Muốn truy cập CSDL từ máy host thì dùng `docker compose exec postgres psql ...`.
- `backend` gọi camera-service trên máy host qua `http://host.docker.internal:8002/capture`. Docker Desktop
  (Windows/macOS) tự có tên này. Trên Linux, thêm `extra_hosts: ["host.docker.internal:host-gateway"]`
  cho `backend`.
- `backend` đặt `priority` cho 4 mạng (net_edge 100 > net_iot 80 > net_ai 60 > net_data 40). Lý do: tuyến
  mặc định (`0.0.0.0/0`) đi theo mạng có priority cao nhất; nếu rơi vào `net_data` (internal, không có
  gateway ra ngoài) thì `host.docker.internal` báo `Network is unreachable`.

### 1.2 Cổng mở ra máy host

| Cổng host | Dịch vụ | Ai gọi được | Ghi chú |
|---|---|---|---|
| 8080 | portal (nginx) | máy trong LAN | portal và API `/api/*`, `/ws` qua proxy nginx |
| 1883 | mosquitto | thiết bị trong LAN | ESP32 và script `tools/`; broker đã bật xác thực + ACL |
| 127.0.0.1:8000 | backend | chỉ máy chạy Docker | gỡ lỗi bằng `curl http://localhost:8000/api/health` |
| 127.0.0.1:8001 | alpr | chỉ máy chạy Docker | gỡ lỗi bằng `curl http://localhost:8001/health` |
| 127.0.0.1:8003 | forecast | chỉ máy chạy Docker | gỡ lỗi bằng `curl http://localhost:8003/health`; backend gọi qua `http://forecast:8003/forecast` |
| — | postgres | không mở ra host | chỉ `backend` trong `net_data` kết nối được, port 5432 |

Không mở 5432 ra host: CSDL chỉ nhận kết nối từ `backend` và `forecast` qua `net_data`.

### 1.3 Kiểm chứng

```bash
# 1) Xem subnet và thành viên từng mạng (tên mạng có tiền tố tên thư mục dự án)
docker network inspect smart-parking-system_net_edge \
  --format '{{range .IPAM.Config}}{{.Subnet}}{{end}} {{range .Containers}}{{.Name}} {{end}}'
docker network inspect smart-parking-system_net_iot \
  --format '{{range .IPAM.Config}}{{.Subnet}}{{end}} {{range .Containers}}{{.Name}} {{end}}'
docker network inspect smart-parking-system_net_data \
  --format 'internal={{.Internal}} {{range .IPAM.Config}}{{.Subnet}}{{end}} {{range .Containers}}{{.Name}} {{end}}'
docker network inspect smart-parking-system_net_ai \
  --format '{{range .IPAM.Config}}{{.Subnet}}{{end}} {{range .Containers}}{{.Name}} {{end}}'

# 2) portal KHÔNG phân giải được postgres (mong đợi: lỗi Name or service not known / not found)
docker compose exec portal wget -T 3 -qO- http://postgres:5432/

# 3) backend kết nối được postgres
docker compose exec backend python -c "import socket; print(socket.gethostbyname('postgres'))"
docker compose exec backend python -c "import os, psycopg; print(psycopg.connect(os.environ['DATABASE_URL'].replace('+psycopg', '')).execute('select 1').fetchone())"

# 4) postgres không mở cổng ra host (mong đợi: connection refused)
curl -s --max-time 3 http://localhost:5432/ || echo "5432 khong mo ra host"

# 5) backend vẫn gọi được camera-service trên máy host (cần camera-service đang chạy ở cổng 8002)
docker compose exec backend python -c "import urllib.request; print(len(urllib.request.urlopen('http://host.docker.internal:8002/capture').read()))"
```

Kết quả mong đợi: mỗi lệnh (1) in đúng subnet và danh sách container như bảng 1.1; (2) lỗi phân giải;
(3) in `1` / `(1,)`; (4) in `5432 khong mo ra host`; (5) in số byte ảnh > 10000.

## 2. Mạng bãi xe - VLSM trên 192.168.50.0/24 (mô phỏng)

Thiết kế cho 4 VLAN, dùng VLSM chia từ lớn tới nhỏ. **Phần này chưa chạy trên thiết bị thật**:
ESP32 và laptop hiện dùng chung hotspot điện thoại; muốn tách VLAN thật cần router/switch hỗ trợ VLAN.
Khi demo thật với router gia đình: dùng một LAN, đặt DHCP reservation cho laptop (IP của `MQTT_HOST`
trong `config.h` không đổi).

| VLAN | Dùng cho | Subnet | Gateway | Host dùng được | Broadcast |
|---|---|---|---|---|---|
| 10 | IoT: ESP32, camera | 192.168.50.0/27 | 192.168.50.1 | 30 (.1 – .30) | 192.168.50.31 |
| 20 | Máy chủ (laptop chạy Docker) | 192.168.50.32/28 | 192.168.50.33 | 14 (.33 – .46) | 192.168.50.47 |
| 99 | Quản trị | 192.168.50.48/29 | 192.168.50.49 | 6 (.49 – .54) | 192.168.50.55 |
| 30 | Máy xem portal | 192.168.50.64/26 | 192.168.50.65 | 62 (.65 – .126) | 192.168.50.127 |

Còn dư 192.168.50.128 – 192.168.50.255 để dự phòng.

Luật ACL giữa các VLAN (router-on-a-stick, chỉ mở đúng cổng cần dùng):

| Nguồn | Đích | Cổng | Việc |
|---|---|---|---|
| VLAN 10 (IoT) | VLAN 20 (máy chủ) | TCP 1883 | cho phép (MQTT) |
| VLAN 30 (portal) | VLAN 20 (máy chủ) | TCP 8080 | cho phép (web portal) |
| VLAN 99 (quản trị) | mọi VLAN | any | cho phép (quản trị) |
| còn lại | còn lại | any | chặn |

Ghi chú mô phỏng:

- Dựng bằng Cisco Packet Tracer: router-on-a-stick (1 cổng trunk, 4 subinterface `.1Q`), ACL mở rộng
  áp lên từng subinterface vào, bật `ip routing`. Chụp ảnh `show ip route`, `show access-lists`,
  `ping` thành công/thất bại để đưa vào báo cáo.
- Nếu mô phỏng cần DHCP, DNS hoặc NTP giữa các VLAN thì mở riêng trong ACL (ví dụ UDP 67 từ client tới
  DHCP server ở VLAN 20), ghi rõ luật đã thêm.
- Trong VLAN 10, ESP32 chỉ cần TCP 1883 tới máy chủ; không cho phép nó tới 8000/8001/5432.

## 3. Giới hạn còn lại

- MQTT đi dạng rõ trên cổng 1883 (chưa có TLS). Đã có xác thực tài khoản + ACL.
- API backend ở cổng 8000 chưa có đăng nhập; hiện chỉ mở trên `127.0.0.1`. Portal ở cổng 8080 mở ra LAN
  và cũng chưa có đăng nhập.
- Trên Windows, thêm luật chỉ cho mạng nội bộ vào cổng 1883 (PowerShell admin):
  ```powershell
  New-NetFirewallRule -DisplayName "MQTT LAN" -Direction Inbound -Protocol TCP -LocalPort 1883 -RemoteAddress LocalSubnet -Action Allow
  ```
