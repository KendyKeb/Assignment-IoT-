# Tích hợp Gateway của Ân

## Các file đã đưa vào repo

- `Gateway/app/` có mã nhận MQTT, lưu SQLite, nối CoreIoT và xử lý AI.
- `Gateway/config/` và `Gateway/tools/` có cấu hình công khai, công cụ cài AI và tra cứu dữ liệu.
- `requirements.txt`, `requirements-ai.txt` và `Infrastructure/mosquitto/mosquitto.conf` phục vụ cài và chạy trên laptop.
- `.gitignore` bỏ qua cấu hình chứa mật khẩu, token và thư mục mật khẩu Mosquitto. File Markdown cũ, môi trường Python, dữ liệu SQLite và thông tin đăng nhập từ bản của Ân nằm ngoài phần import.

## Refactor và sửa chỗ không khớp

| Phần | Đã sửa |
| --- | --- |
| `Gateway/app/main.py` | Tra topic một lần, làm rõ luồng ACK và dùng lại màu LED đã tính. |
| `Gateway/app/coreiot/mappers.py` | Đọc loại bản tin một lần khi tạo dữ liệu CoreIoT. |
| `Gateway/app/ai/engine.py` | Dùng lại số người đã đếm và tìm khung hình chưa xác minh trong một lượt. Quy tắc ra kết quả giữ như bản của Ân. |
| `Node_DOOR/src/main.cpp` | Gửi dữ liệu môi trường lên `home/env/telemetry` với `device_id=env-01`, `temperature` và `humidity`. Gửi lượt tới cửa lên `home/door/event` với `device_id=door-01`, `event=door_triggered`, `event_id` và `distance_cm`. |

DHT20 vẫn đi qua ESP-NOW từ Node_ENV tới Node_DOOR. Node_DOOR chuyển tiếp số đo với ID của ENV. Web cục bộ tiếp tục đọc `temperatureC` và `humidityPercent` từ `/api/status`. Gateway gắn thời gian nhận khi bản tin MQTT chưa có `timestamp`.

## Dùng laptop này làm Gateway

1. Mở PowerShell ở `D:\project\Assignment-IoT-` và tạo môi trường Python riêng trên máy này.

   ```powershell
   Set-Location 'D:\project\Assignment-IoT-'
   python -m venv .venv
   & .\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
   & .\.venv\Scripts\python.exe -m Gateway.app.main --check-config
   ```

2. Cài [Mosquitto cho Windows](https://mosquitto.org/download/). Từ thư mục gốc repo, tạo tài khoản broker theo `mqtt.username` trong `Gateway/config/config.json`. Cấu hình mặc định dùng `iot_group`. Lệnh bên dưới hỏi mật khẩu qua bàn phím khi tạo file lần đầu.

   ```powershell
   $mosquitto = 'C:\Program Files\mosquitto'
   $private = '.\Infrastructure\mosquitto\private'
   New-Item -ItemType Directory -Force $private | Out-Null
   $passwordFile = Join-Path $private 'passwd'
   if (-not (Test-Path -LiteralPath $passwordFile)) {
       & "$mosquitto\mosquitto_passwd.exe" -c $passwordFile iot_group
   }
   & "$mosquitto\mosquitto.exe" -c '.\Infrastructure\mosquitto\mosquitto.conf' -v
   ```

3. Tạo `Gateway/config/config.local.json`. Điền đúng mật khẩu broker. Để thử MQTT nội bộ trước, có thể để `coreiot.enabled` là `false`. Khi thử dashboard thật, dùng token của thiết bị thử đã bật **Is gateway** trong CoreIoT.

   ```json
   {
     "mqtt": {"password": "MAT_KHAU_MOSQUITTO_CUA_BAN"},
     "coreiot": {"enabled": true, "access_token": "YOUR_REAL_GATEWAY_TOKEN"}
   }
   ```

4. Chạy Gateway trong cửa sổ PowerShell khác. Python kết nối Mosquitto qua `127.0.0.1:1883`. Với Node_DOOR, điền **IPv4 Wi-Fi của laptop** từ `ipconfig` vào `mqttHost` trong `Shared/network_config.h`, dùng tài khoản của broker local rồi nạp lại board. Giữ laptop và DOOR trên cùng mạng LAN. Nếu Windows chặn kết nối, cho phép chương trình Mosquitto trên mạng Private và giới hạn trong subnet máy đang dùng. [Windows Firewall](https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/configure)

   ```powershell
   & .\.venv\Scripts\python.exe -m Gateway.app.main --check-config
   & .\.venv\Scripts\python.exe -m Gateway.app.main --log-level INFO
   ```

5. Trong CoreIoT, mở thiết bị `YoloUNO_Env` và xem **Latest telemetry**. Khi `temperature` và `humidity` đã cập nhật, trỏ widget dashboard vào thiết bị và hai key đó. [Hướng dẫn Dashboard CoreIoT](https://coreiot.io/docs/)

## Kiểm tra khi chạy

Khi hai mạch và Gateway đang chạy, lệnh này xem các số đo đã lưu trên laptop.

```powershell
& .\.venv\Scripts\python.exe -m Gateway.tools.inspect_db --table telemetry
```

Nếu SQLite có dữ liệu mới, kiểm tra **Latest telemetry** của `YoloUNO_Env` để xác nhận lượt gửi tới CoreIoT. Các bộ test và công cụ giả lập MQTT đã được dọn khỏi repo.

## Phần còn thiếu cho demo toàn bộ

- **Telemetry lên CoreIoT** cần chạy Mosquitto, điền IP laptop vào `mqttHost` trong `Shared/network_config.h`, cấu hình token Gateway và tạo widget trỏ vào thiết bị con. Hai firmware và mã Python nhận, lưu, chuyển tiếp số đo đã có.
- **Dashboard trên laptop (T10)** còn thiếu mã ứng dụng và giao diện. Web Node_DOOR chạy trên mạch.
- **Nhận diện và LED** cần cài phụ thuộc AI, tải model bằng `Gateway.tools.setup_ai_models` và tạo dữ liệu người quen trên laptop. Firmware Node_DOOR còn thiếu phần nhận `home/door/cmd`, đổi màu NeoPixel và gửi ACK lên `home/door/state`.
- **CoreIoT** trong repo mới có thư mục cho dashboard, Rule Chain và đồng bộ T15. Nếu các phần này đã được cấu hình trên cloud, cần quyền truy cập hoặc bản xuất để xác nhận.
