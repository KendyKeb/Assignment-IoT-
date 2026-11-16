# CodeBTLIoT

Kho mã nguồn bài tập lớn IoT, tổ chức theo từng node và thành phần hệ thống.

| Thành phần | Phụ trách | Nội dung |
| --- | --- | --- |
| Node_DOOR | TV1 | Cảm biến cửa GP2Y0A02YK0F (ADC), LED RGB, ESP-NOW, Wi-Fi, MQTT và Web Server T07 |
| Node_ENV | TV2 | Cảm biến DHT20 (I2C), ESP-NOW, Wi-Fi và MQTT |
| Gateway | TV3 | MQTT Bridge T08, YOLOv8n và Face Recognition T09, API, SQLite N06, dashboard T10 + N06, kết nối CoreIOT |
| CoreIOT | TV2 + TV3 | Dashboard T11, rule chains T12/T13 và gateway sync T15 |
| Simulators | Cả nhóm | Mô phỏng Wokwi, Velxio và MQTT mock |
| Shared | Cả nhóm | Chuẩn JSON, MQTT topics và ví dụ dùng chung |
| Infrastructure | Cả nhóm | Cấu hình MQTT broker Mosquitto |
| Docs | Cả nhóm | Kiến trúc, nối dây, test cases và báo cáo |

## Làm việc với firmware

Mỗi node là một project PlatformIO độc lập, có cấu hình board tại
`boards/yolo_uno.json` và cấu hình build tại `platformio.ini`.

Chạy lệnh từ thư mục gốc sau khi cài PlatformIO CLI:

```powershell
pio run --project-dir Node_DOOR
pio run --project-dir Node_ENV
```

Có thể mở từng thư mục node trong VS Code với extension PlatformIO.

## Quy ước tổ chức

- Đặt mã cảm biến trong `src/sensors/`, mã giao tiếp trong `src/communications/`.
- Đặt chuẩn dữ liệu và MQTT topics dùng chung trong `Shared/contracts/`.
- Đặt cấu hình Gateway trong `Gateway/config/`, dữ liệu chạy trong `Gateway/data/`.
- Các thư mục chưa có nội dung dùng `.gitkeep` để được lưu trong Git.
- Các thành phần ngoài firmware hiện là khung thư mục, chưa có ứng dụng triển khai.

Xem [TREE.md](TREE.md) để biết cấu trúc thư mục mục tiêu.
