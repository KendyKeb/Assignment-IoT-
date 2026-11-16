# Cấu trúc dự án

Cây thư mục mục tiêu; không liệt kê các tệp có sẵn khác, tệp build và các tệp giữ chỗ `.gitkeep`.

```text
CodeBTLIoT/
├── Node_DOOR/                   # TV1 - Cảm biến cửa
│   ├── boards/
│   │   └── yolo_uno.json
│   ├── include/
│   ├── lib/
│   ├── src/
│   │   ├── sensors/             # GP2Y0A02YK0F (ADC)
│   │   ├── actuators/           # Điều khiển LED RGB
│   │   ├── communications/      # ESP-NOW, Wi-Fi, MQTT
│   │   ├── web/                 # Web Server T07
│   │   └── main.cpp
│   ├── test/
│   └── platformio.ini
├── Node_ENV/                    # TV2 - Môi trường
│   ├── boards/
│   │   └── yolo_uno.json
│   ├── include/
│   ├── lib/
│   ├── src/
│   │   ├── sensors/             # DHT20 (I2C)
│   │   ├── communications/      # ESP-NOW, Wi-Fi, MQTT
│   │   └── main.cpp
│   ├── test/
│   └── platformio.ini
├── Gateway/                     # TV3 - Local Gateway
│   ├── app/
│   │   ├── mqtt/                # MQTT Bridge - T08
│   │   ├── ai/                  # YOLOv8n + Face Recognition - T09
│   │   ├── api/                 # API điều khiển
│   │   ├── storage/             # SQLite - N06
│   │   ├── dashboard/           # T10 + N06
│   │   │   ├── templates/
│   │   │   └── static/
│   │   └── coreiot/             # Kết nối CoreIOT
│   ├── config/
│   ├── data/
│   └── tests/
├── CoreIOT/                     # TV2 + TV3
│   ├── dashboards/              # T11
│   ├── rulechains/              # T12, T13
│   └── gateway_sync_t15/        # T15
├── Simulators/                  # Mô phỏng
│   ├── wokwi/
│   ├── velxio/
│   └── mqtt_mock/
├── Shared/                      # Dùng chung cả nhóm
│   ├── contracts/               # Chuẩn JSON, MQTT topics
│   └── examples/
├── Infrastructure/
│   └── mosquitto/               # MQTT Broker
├── Docs/
│   ├── architecture/            # Sơ đồ kiến trúc
│   ├── hardware/                # Sơ đồ nối dây
│   ├── testing/                 # Test cases
│   └── report/                  # Tài liệu báo cáo
├── .gitignore
├── README.md
└── TREE.md
```
