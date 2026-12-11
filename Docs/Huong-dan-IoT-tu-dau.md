# Hiểu dự án IoT từ đầu đến khi chạy mạch thật

Tài liệu dành cho Bùi Anh, người phụ trách Yolo UNO #2 trong bài tập lớn giám sát cửa và môi trường. Bạn có thể đọc từ đầu dù chưa biết IoT, C++ nhúng hay mạng. Khi đọc phần code, mở song song file được dẫn và thử chỉ ra một giá trị đi vào ở đâu, đổi thành gì rồi xuất hiện ở đâu.

Sau khi đọc, bạn sẽ giải thích được vì sao điện áp ở chân D3 biến thành khoảng cách trên web, vì sao hai board có thể nói chuyện qua sóng, và chính xác khi nào #2 gửi sự kiện cửa đến laptop. Phần cuối có trình tự đấu, nạp, test và câu hỏi tự kiểm tra.

| Nếu đang cần | Đọc phần |
| --- | --- |
| Hiểu nhóm đang xây hệ thống gì | 1–2 |
| Hiểu dây, chân cắm và số đo | 3 và 6 |
| Mở code mà chưa biết bắt đầu ở đâu | 4–9 |
| Hiểu phần của Hiếu Anh, Ân và CoreIOT | 10 |
| Cầm board lên nạp và làm thử | 11–13 |
| Tự giải thích để báo cáo hoặc vấn đáp | 14 |

## 1 Bức tranh toàn cảnh

**IoT** là hệ thống có thiết bị vật lý đo hoặc tác động lên môi trường và trao đổi dữ liệu qua mạng. Trong bài này, thiết bị vật lý là hai mạch Yolo UNO. Mỗi mạch có vi điều khiển ESP32-S3 chạy firmware. Firmware là chương trình được biên dịch rồi nạp vào bộ nhớ flash của mạch.

Có hai đầu vào:

- **Môi trường.** DHT20 đo nhiệt độ và độ ẩm. Board #1 đọc số đo, dự kiến gửi sang #2 qua ESP-NOW và đưa số đo đến Gateway qua MQTT.
- **Cửa.** Sharp đo khoảng cách đến vật phía trước. Board #2 đọc điện áp, đổi thành cm và kiểm tra vật có đi vào ngưỡng hay không.

Có ba giao diện ở ba nơi:

- **Web trên #2.** Truy cập IP của chính board để xem số đo, bật/tắt giám sát và chỉnh ngưỡng.
- **Dashboard Gateway.** Laptop dự kiến nhận sự kiện, xử lý camera, hiển thị kết quả và lưu lịch sử.
- **Dashboard CoreIOT.** Nền tảng từ xa dự kiến nhận dữ liệu do Gateway chuyển lên và dùng quy tắc để tạo cảnh báo.

### Hai đường dữ liệu chính

~~~text
DHT20 ── I2C ──▶ Yolo UNO #1 ── ESP-NOW ──▶ Yolo UNO #2
Sharp ── điện áp analog ───────────────────▶ Yolo UNO #2
Yolo UNO #2 ── HTTP qua Wi-Fi ──────────────▶ Trình duyệt

Yolo UNO #2 ── MQTT qua Wi-Fi ──▶ Broker trên laptop ──▶ Gateway
                                                       │
                                                       ├── Camera → AI → Dashboard / lịch sử
                                                       ├── Kết quả AI → lệnh về #2 → LED RGB
                                                       └── Dữ liệu → CoreIOT → RuleChain / cảnh báo
~~~

Đọc mũi tên từ nguồn đến nơi dùng dữ liệu. Sharp tạo điện áp. Board #2 biến nó thành số rồi phục vụ số đó cho trình duyệt. Khi khoảng cách chạm ngưỡng, #2 có thể gửi MQTT để Gateway bắt đầu xử lý camera.

### Trạng thái hiện tại của repo

| Thành phần | Tìm thấy trong repo hoặc bản bàn giao |
| --- | --- |
| #2 Node DOOR | Đọc Sharp, phục vụ WebServer, nhận ESP-NOW và phát MQTT sự kiện cửa. Broker host trong code còn rỗng. |
| #1 Node ENV trong repo | Code demo nháy LED. |
| #1 trong tệp `node_env.rar` | Đọc DHT20 và in Serial. Có cấu hình Wokwi. Bản này cần thêm phía gửi để thử ESP-NOW với #2. |
| Gateway và broker | Có các thư mục khung cho MQTT, AI, dashboard, dữ liệu và broker. Cần bản chạy hoặc cấu hình từ người phụ trách. |
| CoreIOT | Có thư mục khung. Cần dashboard, RuleChain và cấu hình kết nối của bản demo. |
| Đường trả kết quả về LED #2 | Có trong thiết kế. Firmware #2 hiện chưa có lệnh nhận kết quả AI và điều khiển LED. |

Handoff là ghi chú vào thời điểm bàn giao. Đoạn nói phía nhận ESP-NOW chưa nối vào web đã cũ. Code hiện tại đăng ký callback, chuyển mẫu qua hàng đợi, rồi cập nhật trạng thái web. Phần cứng của #2 theo code là **Sharp GP2Y0A02YK0F**. Nếu linh kiện bạn cầm là **JSN-SR04T** như trong hình kiến trúc nhóm, cần đối chiếu thiết kế trước khi cấp nguồn vì hai loại dùng chân và cách đo khác nhau. [README repo](../README.md) · [Code #2](../Node_DOOR/src/main.cpp)

## 2 Phân biệt các cách giao tiếp

| Thuật ngữ | Dùng ở đâu | Dữ liệu cụ thể |
| --- | --- | --- |
| **Analog** | Sharp → board #2 | Điện áp, ví dụ 1,25 V. |
| **I2C** | DHT20 → board #1 | Các byte số đo qua SDA và SCL. SDA mang dữ liệu, SCL mang nhịp. |
| **USB Serial** | Board ↔ laptop | Ký tự log để đọc khi debug. Windows hiện tên như `COM7`. |
| **Wi-Fi** | Board ↔ mạng LAN | Đưa thiết bị vào mạng để truy cập IP của nhau. Repo dùng Wi-Fi cho HTTP và MQTT. |
| **ESP-NOW** | Board #1 → board #2 | Gói trực tiếp giữa hai ESP32 trên cùng kênh radio. Gói môi trường của bài có 8 byte. |
| **HTTP** | Trình duyệt ↔ WebServer trên #2 | Trình duyệt gửi yêu cầu, #2 trả HTML hoặc JSON. |
| **MQTT** | #2 → broker → Gateway | #2 phát thông điệp lên topic `door/events`, Gateway đăng ký nhận topic. |
| **RPC** | Nền tảng hoặc Gateway → thiết bị, theo thiết kế | Yêu cầu thiết bị thực hiện lệnh từ xa. Cần luồng nhận lệnh ở phía đích. |

- **COM** chọn cổng USB Serial trên Windows. Khi nạp hay mở Serial Monitor, chọn đúng COM của board đang cắm. Cổng có thể khác giữa hai board và giữa chế độ nạp với chế độ chạy.
- **IP** là địa chỉ của thiết bị trong mạng LAN. Ví dụ, #2 có IP `192.168.1.23` và laptop có IP khác. Dùng IP #2 để mở web. Điền IP của máy chạy broker vào `mqttHost` trong `Shared/network_config.h`.
- **MAC STA** là địa chỉ của giao diện Wi-Fi khi ESP32 làm trạm kết nối mạng. Nếu #1 gửi ESP-NOW unicast, địa chỉ đích là MAC STA mà #2 in, có dạng sáu cặp hex.
- **Cổng TCP** chọn dịch vụ trên một thiết bị có IP. Web của #2 nghe TCP port **80**. MQTT trong code hướng đến TCP port **1883**. COM áp dụng cho liên kết Serial với máy tính. [I2C của NXP](https://www.nxp.com/docs/en/user-guide/UM10204.pdf) · [ESP-NOW của Espressif](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/network/esp_now.html) · [Đặc tả MQTT](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)

## 3 Linh kiện và cách đấu dây

### 3.1 Đọc tên chân trước khi cắm

**GPIO** là chân tín hiệu được đánh số theo chip. Chữ in trên board là tên mà nhà sản xuất chọn để người dùng cắm dây. Firmware đưa số `6` vào `analogReadMilliVolts()`, nghĩa là đọc **GPIO6**. Trên sơ đồ Yolo UNO của OhStem, GPIO6 nối ra **D3**, lỗ in số **3** ở hàng bên phải khi đặt board với cổng USB-C hướng lên. Chân D6 trên board tương ứng GPIO9. [Sơ đồ chân Yolo UNO](https://ohstem.vn/wp-content/uploads/2023/12/pinout-mach-yolo-uno.png) · [Khai báo chân trong firmware](../Node_DOOR/src/main.cpp#L10)

### 3.2 Cắm Sharp vào board số 2

Rút USB trước khi đấu. Xác định số chân trên đầu nối Sharp theo hình datasheet. Dùng số chân và tên tín hiệu để nhận diện dây vì màu dây tùy bộ cáp.

| Chân trên Sharp GP2Y0A02YK0F | Chức năng | Chân trên Yolo UNO #2 |
| --- | --- | --- |
| 1, `VO` | Điện áp tín hiệu | `D3` / GPIO6, lỗ số `3` ở hàng bên phải |
| 2, `GND` | Mốc 0 V chung cho cảm biến và board | `G` / `GND` ở hàng nguồn |
| 3, `VCC` | Nguồn nuôi | Chân `5V` của board |

- Sharp cần nguồn **4,5–5,5 V**. Dây 5 V chỉ vào `VCC` của cảm biến. Nếu có đồng hồ, khi chưa nối `VO` vào board, đo `VO` so với `GND` trong các khoảng cách dự kiến. Nếu đo được từ khoảng **3,1 V** trở lên, kiểm tra dây và model trước khi nối vào ADC. Mốc **3,1 V** là giới hạn dải đo ADC ở mức suy hao cao theo tài liệu Arduino-ESP32.
- Sharp khuyến nghị tụ bypass **10 µF trở lên** giữa `VCC` và `GND` gần cảm biến để ổn định nguồn. Nếu dùng tụ có cực, nối dấu `+` vào 5 V và dấu `−` vào GND.
- Dải đo công bố là **20–150 cm**. Dưới 20 cm, đặc tuyến có thể đổi chiều, nên một điện áp có thể trùng với một khoảng cách khác. Dùng bìa phẳng trước hai mắt cảm biến khi hiệu chuẩn. [Datasheet Sharp, trang 2–3 và 5–6](https://global.sharp/products/device/lineup/data/pdf/datasheet/gp2y0a02yk_e.pdf) · [Dải đo ADC ESP32-S3](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html)

### 3.3 Cắm DHT20 vào board số 1

Với module Grove DHT20 của OhStem, dùng cáp Grove 4 dây vào cổng đỏ **I2C1**. Nếu dùng dây rời với module tương thích 3,3 V, nối **SDA → GPIO11**, **SCL → GPIO12**, **VCC → 3,3 V** và **GND → GND** trên #1. Trong `node_env.rar`, `Wire.begin(11, 12)` chọn SDA trước, SCL sau. ESP-NOW đi qua radio nên hai board có thể cấp nguồn USB riêng, không cần dây tín hiệu giữa chúng. [Đấu DHT20 của OhStem](https://docs.ohstem.vn/en/latest/yolo_uno/smart_home_uno/dht20.html) · [Sơ đồ chân Yolo UNO](https://ohstem.vn/wp-content/uploads/2023/12/pinout-mach-yolo-uno.png)

### 3.4 Từ tín hiệu analog đến số

**ADC** là bộ chuyển đổi analog sang số. Nó đối chiếu điện áp trên chân với các mức bên trong chip. Arduino trả số đo đã quy đổi sang **millivolt** qua `analogReadMilliVolts()`. Ví dụ **1,25 V = 1.250 mV**. Số này vẫn là điện áp. Hàm `voltageToCm()` mới đổi mV sang cm bằng bảng hiệu chuẩn. DHT20 xử lý tín hiệu bên trong cảm biến và #1 lấy con số qua I2C. [Arduino-ESP32 ADC](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html)

## 4 Mở repo và đọc code theo thứ tự

| Nơi đọc | Nội dung cần tìm |
| --- | --- |
| [Node_DOOR/platformio.ini](../Node_DOOR/platformio.ini) | Cấu hình board, môi trường build, tốc độ Serial và thư viện. |
| [Node_DOOR/boards/yolo_uno.json](../Node_DOOR/boards/yolo_uno.json) | Mô tả board cho PlatformIO, gồm vi điều khiển ESP32-S3 và cấu hình bộ nhớ/nạp. |
| [Node_DOOR/src/main.cpp](../Node_DOOR/src/main.cpp) | Bắt đầu ở `setup()` và `loop()`. Đây là chỗ mọi phần được gọi. |
| [DoorWebServer.h](../Node_DOOR/src/web/DoorWebServer.h) | Trạng thái web và khai báo hai hàm để `main.cpp` gọi. |
| [DoorWebServer.cpp](../Node_DOOR/src/web/DoorWebServer.cpp) | HTML, CSS, JavaScript và các route HTTP do ESP32 xử lý. |
| [DoorEspNow.h](../Node_DOOR/src/communications/DoorEspNow.h) và [DoorEspNow.cpp](../Node_DOOR/src/communications/DoorEspNow.cpp) | API nhận ESP-NOW, callback, hàng đợi một ô. |
| [Shared/contracts/EnvReading.h](../Shared/contracts/EnvReading.h) | Cấu trúc gói mà bên gửi và bên nhận dùng chung. |
| [Node_ENV/src/main.cpp](../Node_ENV/src/main.cpp) | Demo LED của #1 trong repo. Mã DHT20 nằm trong tệp RAR riêng. |
| [README](../README.md) và [TREE](../TREE.md) | Cấu trúc cấp hệ thống, phần nào nằm ở đâu. |

### 4.1 C++ tối thiểu để đọc các dòng đầu

~~~cpp
constexpr int distanceSensorPin = 6;
constexpr unsigned long distanceSampleIntervalMs = 100;
DoorWebState door;
~~~

- `int` chứa số nguyên. `unsigned long` chứa số nguyên không âm, dùng cho biến thời gian từ `millis()`. Hậu tố `Ms` ghi đơn vị mili giây, `Cm` ghi centimet. `constexpr` xác định hằng số tại thời điểm biên dịch.
- `DoorWebState` là một `struct`, tức một kiểu gom nhiều trường có liên quan. `door` là biến kiểu đó. `door.distanceCm` lấy riêng trường khoảng cách. `bool` có hai giá trị `true` và `false`. `float` chứa số có phần lẻ, như `28.5f`.
- Hàm `float voltageToCm(int voltageMv)` nhận một số nguyên mV và trả số cm dạng `float`. `void` ở `void setup()` nghĩa là hàm không trả giá trị. `return` kết thúc lần gọi hàm.
- `#include` đưa khai báo từ header vào. File `.h` thường mô tả gì được gọi. File `.cpp` chứa cách thực hiện. `namespace { ... }` giữ các biến và hàm nội bộ trong file.
- `DoorWebState& state` là tham chiếu tới đối tượng gốc. Khi WebServer đổi `state.detectThresholdCm`, biến `door` mà `loop()` dùng đổi theo. Trong chỗ khác, `&reading` ở lời gọi hàm nghĩa là lấy địa chỉ của biến để hàm C có thể sao chép byte.
- `if` thực hiện một nhánh khi điều kiện đúng. `&&` yêu cầu cả hai vế đúng, `||` cần ít nhất một vế đúng, `!` đảo bool. `=` gán giá trị và `==` so sánh. Nhìn dấu ngoặc để biết phần nào sẽ chạy.

### 4.2 Build, upload và Serial Monitor

1. **Build** biên dịch C++ rồi liên kết với thư viện. Nếu thành công, PlatformIO tạo firmware. Có thể build khi board đang rút USB.
2. **Upload** ghi firmware vào flash của đúng board qua USB. Firmware có thể chạy sau khi cấp nguồn lại.
3. **Monitor** mở cổng để xem chữ như IP, MAC và `ENV: ...`.

Project `Node_DOOR` dùng môi trường `yolo_uno`, nền tảng `espressif32` và framework Arduino. Arduino cung cấp `setup()`, `loop()`, `millis()` và API ADC. `PubSubClient` giao tiếp MQTT. `ArduinoJson` tạo và đọc JSON. `WiFi` và `WebServer` đến từ framework. Cấu hình có thư viện NeoPixel cho LED, nhưng luồng hiện tại chưa gọi điều khiển LED. `ARDUINO_USB_CDC_ON_BOOT=1` bật Serial qua USB khi khởi động. `monitor_speed = 9600` khớp với `Serial.begin(9600)` trên #2. [Cấu hình project](../Node_DOOR/platformio.ini) · [PlatformIO cho Yolo UNO](https://wiki.ohstem.vn/orc_bot/arduino_platformio/cau_hinh_project)

### 4.3 Tìm nơi gọi hàm

Trong VS Code, dùng **Go to Definition** ở `readDoorEspNow(reading)` để đi từ chỗ gọi sang hàm được khai báo hoặc định nghĩa. Dùng **Find All References** trên tên hàm để tìm những nơi gọi nó. Repo cũng có chỉ mục CodeGraph. Từ thư mục gốc, lệnh `codegraph explore "loop readDoorEspNow updateSettings"` cho xem các đoạn code liên quan cùng đường gọi. Bạn có thể dùng nó để trả lời câu hỏi như “Chỗ nào ghi vào biến `door` và chỗ nào đọc ra?”.

## 5 Đi một vòng qua firmware Node DOOR

### 5.1 Lúc bật nguồn

Framework Arduino gọi [setup](../Node_DOOR/src/main.cpp#L103) một lần. Code mở Serial, bắt đầu kết nối Wi-Fi và lưu các mốc thời gian. Nếu có host MQTT, code gán máy chủ cho MQTT client và đặt timeout kết nối/đọc. Các mốc ban đầu được đặt để firmware có thể đọc Sharp ngay và có thể khởi tạo MQTT/ESP-NOW ngay khi đủ điều kiện.

### 5.2 Những việc chạy lặp lại

~~~text
loop()
  ├─ Đến mốc 100 ms thì đọc ADC và cập nhật khoảng cách
  ├─ Có gói môi trường mới thì cập nhật door và in Serial
  ├─ serviceNetwork(now)
  │    ├─ Wi-Fi chưa kết nối thì kiểm tra lịch thử lại rồi thoát hàm
  │    ├─ Mở WebServer một lần, in IP, MAC STA và kênh Wi-Fi
  │    ├─ Thử mở ESP-NOW khi chưa thành công
  │    ├─ Xử lý yêu cầu web đang đến
  │    └─ Nếu có broker thì thử kết nối hoặc duy trì MQTT
  └─ Kiểm tra cần mở lại phát hiện hay phát sự kiện cửa
~~~

**Hai vòng thời gian.** Firmware đo khoảng cách theo mục tiêu mỗi **100 ms**, còn JavaScript hỏi web sau **1.000 ms** kể từ khi lần hỏi trước kết thúc. Vì thế web có thể đổi khoảng một giây sau khi dời bìa. `millis()` đếm ms kể từ lúc khởi động. Phép `now - lastDistanceSampleMs >= 100` kiểm tra đã đến hạn và vẫn cho phép các lượt `loop()` khác xử lý mạng. Đây là lịch lấy mẫu theo vòng lặp, nên thao tác mạng tốn thời gian có thể làm lượt lấy mẫu muộn hơn. [Loop hiện tại](../Node_DOOR/src/main.cpp#L117)

### 5.3 Lúc WebServer và ESP-NOW bắt đầu

Trong [serviceNetwork](../Node_DOOR/src/main.cpp#L61), `return` khi chưa có Wi-Fi chỉ thoát khỏi hàm này. `loop()` vẫn tiếp tục. Sau khi Wi-Fi kết nối, `doorWebStarted` giúp các route chỉ được đăng ký một lần. `espNowStarted` ghi riêng việc khởi tạo bộ nhận có thành công chưa. Nếu lỗi, firmware đợi khoảng **5 giây** rồi thử lại. Log IP, MAC và kênh giúp kết nối web và thiết lập #1. `ESP-NOW ready` xác nhận bộ nhận khởi tạo thành công. Dòng `ENV: ...` cho biết #2 đã lấy được mẫu hợp lệ.

### 5.4 Trạng thái door

[DoorWebState](../Node_DOOR/src/web/DoorWebServer.h) tập hợp những gì trình duyệt cần. Lúc mới khởi động, khoảng cách mặc định là `-1.0`, giám sát bật, ngưỡng `50` cm và `hasEnvironmentReading = false`. Hai trường nhiệt độ và độ ẩm khởi tạo bằng 0 trong RAM. Cờ có mẫu phân biệt **chưa từng nhận** với **đã nhận số đo hợp lệ bằng 0**, chẳng hạn 0 °C.

## 6 Từ điện áp Sharp đến khoảng cách

Trong [bảng calibration](../Node_DOOR/src/main.cpp#L39), mỗi cặp có dạng `{điện áp mV, khoảng cách cm}`. Bảng trải từ **2.550 mV / 20 cm** đến **450 mV / 150 cm**. Trong vùng dùng để đo, vật gần hơn tương ứng điện áp cao hơn. Điện áp giảm không đều khi đi xa, nên firmware nội suy giữa từng cặp mốc.

### 6.1 Tính tay một mẫu

Giả sử ADC trả **1.400 mV**. Hàm [voltageToCm](../Node_DOOR/src/main.cpp#L48) duyệt cặp mốc kề nhau đến khi tìm thấy **1.550 mV / 40 cm** và **1.250 mV / 50 cm**. Hàm giả sử đoạn nhỏ giữa hai mốc gần như thẳng.

~~~text
tỷ lệ đi từ mốc gần sang mốc xa = (1550 − 1400) / (1550 − 1250) = 0,5
khoảng cách = 40 + 0,5 × (50 − 40) = 45 cm
~~~

Trong C++, chia hai số nguyên `150 / 300` cho `0` do mất phần lẻ. Dòng `static_cast<float>(...)` đổi tử số sang số thực trước khi chia, giữ kết quả `0.5`. Điều kiện `i + 1 < count` bảo đảm còn mốc kế bên để dùng.

### 6.2 Khi đọc ngoài bảng

Với **400 mV**, hàm không tìm thấy đoạn nào và trả `-1.0f`. WebServer thấy khoảng cách âm nên trả JSON `null`, rồi JavaScript hiện **Ngoài dải đo**. Nguyên nhân có thể là vật ra khỏi vùng đo, dây sai hoặc mốc bảng chưa khớp. Dưới 20 cm, Sharp có thể tạo điện áp nằm trong bảng dù vật rất gần. Vì vậy cần dùng thước để kiểm tra giới hạn thực của cảm biến.

### 6.3 Hiệu chuẩn trên mạch

Hiệu chuẩn là đo lại cặp **mV–cm** với đúng mạch, nguồn và cách lắp khi demo. Đặt bìa ở một khoảng cách biết trước, giữ im và ghi nhiều mẫu mV. So với các mốc tham khảo như **30 cm / 2.000 mV**, **50 cm / 1.250 mV** và **80 cm / 820 mV**. Đo kỹ quanh ngưỡng **50 cm** và vùng **55–65 cm** dùng để mở lại phát hiện.

Nếu cần thêm log để chẩn đoán, đọc ADC một lần vào biến cục bộ rồi dùng cùng mẫu cho phép đổi và log. Đọc hai lần có thể lấy hai mẫu hơi khác nhau. Thay dòng gán `door.distanceCm` trong nhánh lấy mẫu bằng đoạn thử dưới đây. Giữ lại dòng `lastDistanceSampleMs = now;`. Chạy ngắn để lấy dữ liệu rồi bỏ dòng in khi đã đo xong.

~~~cpp
const int voltageMv = analogReadMilliVolts(distanceSensorPin);
door.distanceCm = voltageToCm(voltageMv);
Serial.printf("Sharp: %d mV, %.1f cm\n", voltageMv, door.distanceCm);
~~~

## 7 Dữ liệu ESP-NOW đi từ board số 1 đến web

### 7.1 Định dạng mà hai board dùng chung

Mở [EnvReading.h](../Shared/contracts/EnvReading.h). Nó mô tả cấu trúc này:

~~~cpp
struct EnvReading {
    float temperatureC;
    float humidityPercent;
};
~~~

Hai ESP32 trong project dùng `float` 4 byte. Một mẫu thành **8 byte**, nhiệt độ trước và độ ẩm sau. Ví dụ `{28.5f, 68.0f}` là 28,5 °C và 68% RH. `% RH` là phần trăm độ ẩm tương đối. Bên gửi cần gửi byte của đúng cấu trúc. Chuỗi JSON `{"temperatureC":28.5,"humidityPercent":68}` có kiểu dữ liệu và độ dài khác.

Hai ESP32 cần cùng **kênh Wi-Fi** lúc truyền. Cho hai board dùng cùng một điểm phát 2,4 GHz để dễ kiểm tra. In kênh ở hai board và so sánh. Khi gửi unicast, nhập MAC STA của #2 vào phía gửi. [ESP-NOW của Espressif](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/network/esp_now.html)

### 7.2 Đọc DoorEspNow.cpp

| Vị trí | Chuyện gì xảy ra | Vì sao |
| --- | --- | --- |
| `envQueue` | Giữ địa chỉ hàng đợi, ban đầu là `nullptr`. | Lúc mới boot, chưa có hàng đợi để chuyển mẫu. |
| `beginDoorEspNow()` | Tạo hàng đợi một ô, gọi `esp_now_init()` rồi đăng ký callback. | Cần chỗ để callback đặt mẫu trước khi nhận gói. Nếu lỗi, code dọn tài nguyên để lần thử sau bắt đầu sạch. |
| `onEspNowReceive(...)` | Được task Wi-Fi gọi khi có gói. Kiểm tra con trỏ và độ dài, rồi dùng `std::memcpy` sao chép byte vào `EnvReading`. | Gói phải vừa đúng kích thước cấu trúc. Sao chép mẫu để dùng độc lập với vùng nhớ của gói đến. |
| Kiểm tra giá trị | Chấp nhận nhiệt độ từ **−40 đến 80 °C**, độ ẩm từ **0 đến 100%**. | Mẫu sai như 101% bị bỏ trước khi có thể thay mẫu hợp lệ đang chờ. |
| `xQueueOverwrite(...)` | Ghi vào ô duy nhất, có thể thay mẫu cũ chưa đọc. | Web cần số mới nhất. Callback làm việc ngắn rồi trả về để task Wi-Fi chạy tiếp. |
| `readDoorEspNow(...)` | `xQueueReceive(..., 0)` lấy mẫu nếu có. | Giá trị `0` nghĩa là không chờ khi hàng đợi rỗng. `loop()` tiếp tục xử lý Sharp và web. |

**Task** là một luồng công việc mà hệ điều hành thời gian thực FreeRTOS lập lịch. **Callback** là hàm bạn đăng ký để thư viện gọi khi có sự kiện. Ở đây callback chạy từ task Wi-Fi, còn trạng thái web được cập nhật trong `loop()`. Hàng đợi chuyển dữ liệu giữa hai nơi.

Trong [loop](../Node_DOOR/src/main.cpp#L124), khi đọc được mẫu, #2 gán `door.temperatureC`, `door.humidityPercent`, đặt `door.hasEnvironmentReading = true` và in Serial. Khi trình duyệt hỏi API, WebServer đọc các trường này. Nếu #1 ngừng phát sau khi #2 đã có mẫu, bản hiện tại giữ **mẫu hợp lệ cuối** đến khi nhận mẫu mới hoặc #2 reset. Nếu web giữ nguyên số, nhìn xem Serial còn dòng `ENV: ...` mới không. [Code bộ nhận](../Node_DOOR/src/communications/DoorEspNow.cpp)

## 8 WebServer của board số 2

### 8.1 Hai nơi chạy code

Khi mở `http://IP_CUA_BOARD`, trình duyệt gửi một yêu cầu HTTP đến ESP32. `WebServer server(80)` lắng nghe cổng 80. C++ chạy trên board và trả nội dung. Trình duyệt tải HTML để dựng cấu trúc, CSS để trình bày và JavaScript để cập nhật chữ trên trang và gửi cài đặt. Trong file C++, `R"HTML(... )HTML"` là chuỗi nhiều dòng chứa cả trang. `PROGMEM` đánh dấu nội dung tĩnh dùng từ bộ nhớ chương trình. [Mã trang web](../Node_DOOR/src/web/DoorWebServer.cpp)

| Yêu cầu | Trình duyệt muốn gì | Board làm gì |
| --- | --- | --- |
| `GET /` | Lấy trang web giám sát. | Trả HTML có CSS và JavaScript. |
| `GET /api/status` | Đọc ảnh chụp trạng thái hiện tại. | Trả JSON, gồm số đo, trạng thái bật/tắt và ngưỡng. |
| `POST /api/settings` | Gửi cài đặt mới. | Kiểm tra JSON, cập nhật `door` và trả lại trạng thái mới nếu hợp lệ. |

**API** là giao diện có định dạng để hai phần chương trình gọi nhau. Ở đây, các đường dẫn `/api/...` cho JavaScript đọc và ghi trạng thái. **JSON** là văn bản có cặp khóa–giá trị. Ví dụ kết quả `GET /api/status` khi Sharp đang ở khoảng 45 cm và chưa nhận mẫu môi trường:

~~~json
{
  "distanceCm": 45,
  "temperatureC": null,
  "humidityPercent": null,
  "monitoringEnabled": true,
  "detectThresholdCm": 50,
  "minimumThresholdCm": 20,
  "maximumThresholdCm": 145
}
~~~

Giá trị `null` biểu thị đang thiếu số hợp lệ. `sendStatus()` dùng `hasEnvironmentReading` để quyết định điền số môi trường. JavaScript trong `renderStatus()` dùng `toFixed(1)` để hiện một chữ số thập phân, nên `45` được hiển thị là `45.0 cm`. `sendJson()` đặt `Cache-Control: no-store` để yêu cầu bên nhận không lưu bản phản hồi trạng thái dùng lại. [Định nghĩa route](../Node_DOOR/src/web/DoorWebServer.cpp#L185) · [Tạo JSON](../Node_DOOR/src/web/DoorWebServer.cpp#L126)

### 8.2 Vì sao web đổi số và giữ giá trị đang nhập

1. `refreshStatus()` gọi `fetch('/api/status')`. `await` chờ kết quả trong hàm bất đồng bộ JavaScript. Trình duyệt vẫn có thể xử lý thao tác khác trong lúc chờ.
2. Nếu HTTP thành công, `response.json()` đọc JSON rồi `renderStatus()` cập nhật các ô số đo. `fillSettings()` được gọi ở lần tải trạng thái đầu để mở form và điền giá trị.
3. Những lần hỏi tiếp theo tiếp tục đổi ô số đo. Form đang hoạt động được giữ trong lúc bạn gõ, nên giá trị bạn chưa lưu không bị lần hỏi tiếp theo ghi đè.
4. Nếu không nhận phản hồi hợp lệ, JavaScript hiện **Mất kết nối với YoloUNO #2**. Khối `finally` lên lịch thử lại sau 1 giây dù lần trước thành công hay lỗi.

### 8.3 Điều gì xảy ra khi bấm Lưu cài đặt

Form chặn hành vi tải lại trang mặc định bằng `event.preventDefault()`. JavaScript gửi `POST` với `Content-Type: application/json` và JSON như sau:

~~~json
{"monitoringEnabled":false,"detectThresholdCm":60}
~~~

- **Bộ nhận C++.** `updateSettings()` kiểm tra kiểu nội dung. Bản hiện tại so khớp giá trị `application/json` không phân biệt hoa thường, nên client bên ngoài nên gửi đúng giá trị này. Kiểu nội dung sai trả **415**.
- **Đọc JSON.** Nội dung dài hơn 128 byte, JSON lỗi hoặc kiểu trường sai sẽ trả **400**. `monitoringEnabled` cần là bool. Ngưỡng cần là số nguyên.
- **Kiểm tra ngưỡng.** Chấp nhận **20–145 cm**. Sharp được dùng tới 150 cm, và khi đặt 145 cm vẫn còn 5 cm để đo mốc mở lại phát hiện ở 150 cm.
- **Cập nhật.** Khi dữ liệu hợp lệ, firmware gán cả hai trường rồi trả **200** và trạng thái mới. Form cập nhật theo phản hồi. Cài đặt được giữ trong RAM, nên tải lại trang vẫn thấy giá trị đã lưu. Sau khi reset board, firmware khởi tạo lại **Bật / 50 cm**. [Xử lý POST trong firmware](../Node_DOOR/src/web/DoorWebServer.cpp#L158)

Bạn có thể mở `http://IP_CUA_BOARD/api/status` trên trình duyệt để xem JSON. Nếu API có số đúng mà giao diện sai, tiếp tục kiểm tra cách JavaScript hiển thị. Nếu API cũng sai, kiểm tra dữ liệu gốc trong firmware hoặc giá trị nhập vào.

## 9 MQTT và quyết định khi nào báo cửa

**Broker** nhận thông điệp từ thiết bị phát và gửi cho các chương trình đang đăng ký topic phù hợp. Trong project, #2 là bên **publish**, laptop chạy broker như Mosquitto, và Gateway **subscribe** `door/events`. `door/events` là tên topic, còn `{"event":"door_near"}` là payload, tức nội dung đi trên topic đó. Trong C++, chuỗi thô `R"JSON(... )JSON"` chứa dấu ngoặc kép của JSON mà không cần thêm dấu gạch chéo. [Đặc tả MQTT](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html) · [Khai báo MQTT trong #2](../Node_DOOR/src/main.cpp#L16)

### 9.1 Kết nối broker

1. Địa chỉ broker, tài khoản MQTT và Wi-Fi nằm trong `Shared/network_config.h` (chép từ `network_config.example.h`). Nếu broker chưa chạy, #2 chỉ thử kết nối lại mỗi 5 giây; Sharp, web và ESP-NOW vẫn chạy.
2. Khi điền host, `setup()` gọi `mqtt.setServer(...)`. Sau khi có Wi-Fi, `serviceNetwork()` thử `mqtt.connect(...)` theo nhịp tối đa khoảng 5 giây một lần khi mất kết nối.
3. Board dùng ID MQTT `node-door` và tài khoản theo lệnh `mqtt.connect` trong code. Cần khớp cấu hình broker của buổi demo. `mqtt.loop()` giúp thư viện duy trì phiên MQTT khi đã kết nối.
4. Để kiểm tra broker, xem một subscriber thật có nhận đúng topic và payload hay không. Có IP trên Serial mới chứng tỏ #2 vào được LAN. Có web mở được mới chứng tỏ đường HTTP chạy. Cả hai quan sát này vẫn thiếu bằng chứng MQTT đến broker. [Phục vụ mạng trong firmware](../Node_DOOR/src/main.cpp#L61)

### 9.2 Vì sao cần biến ready

Nếu ở 40 cm và ngưỡng là 50 cm, điều kiện `distanceCm <= 50` đúng trong nhiều lượt `loop()` liên tiếp. `ready` ghi rằng firmware đã sẵn sàng phát cho lượt tiếp cận mới hay đang đợi vật lùi ra.

~~~cpp
const int rearmThresholdCm = door.detectThresholdCm + doorRearmMarginCm;
if (!door.monitoringEnabled || door.distanceCm >= rearmThresholdCm) {
    ready = true;
}

if (door.monitoringEnabled && ready &&
    door.distanceCm >= 0.0f && door.distanceCm <= door.detectThresholdCm &&
    WiFi.status() == WL_CONNECTED && mqtt.connected()) {
    if (mqtt.publish(doorEventTopic, doorNearEvent)) {
        ready = false;
    }
}
~~~

Giả sử bật giám sát, ngưỡng **50 cm**, broker đã kết nối và mỗi lệnh publish dưới đây thành công.

| Mẫu trên web | Code làm gì |
| --- | --- |
| 65 cm | Vượt mốc 55 cm nên `ready = true`. |
| 40 cm | Vào ngưỡng. Phát sự kiện lần 1 và đặt `ready = false`. |
| Đứng yên ở 40 cm | `ready` vẫn là `false`. |
| Lùi đến 52 cm | Qua ngưỡng 50 cm, vẫn chưa chạm mốc mở lại 55 cm. |
| Lùi đến 65 cm | `ready = true`. |
| Tiến lại 40 cm | Phát sự kiện lần 2. |

Khoảng cách giữa hai mốc là **5 cm**. Cách dùng hai mốc để tránh bật lại khi số đo dao động quanh 50 cm gọi là **hysteresis**. Nếu publish trả lỗi, `ready` còn `true` và có thể thử ở lượt sau khi đủ điều kiện. Firmware hiện chưa lưu hàng đợi sự kiện để phát muộn. Giá trị `true` từ thư viện cũng chưa xác nhận Camera hay CoreIOT đã xử lý. [Logic phát sự kiện](../Node_DOOR/src/main.cpp#L134)

**Tình huống cần test thật.** Khi vật đi khỏi vùng đo và `distanceCm` nhảy thẳng từ 40 cm thành `-1`, `-1 >= 55` là sai. Nếu firmware đã phát một sự kiện trước đó, nó có thể chưa mở lại phát hiện. Chạy một lượt lùi qua mốc hợp lệ 65 cm, rồi chạy thêm một lượt rời ngang ra ngoài dải để phân biệt hai hành vi.

## 10 Từ board môi trường đến Gateway và CoreIOT

### 10.1 Đọc bản DHT20 của Hiếu Anh

Trong repo, [main.cpp của Node ENV](../Node_ENV/src/main.cpp) tạo hai task demo bằng `xTaskCreate`. Một task bật/tắt LED, một task đổi màu NeoPixel. Đoạn này giúp kiểm tra board chạy. Bản `node_env.rar` là một project riêng có firmware đọc cảm biến.

| File trong RAR | Cách đọc |
| --- | --- |
| `platformio.ini` | Chọn ESP32-S3, Arduino, Serial 115200 và thư viện Rob Tillaart DHT20. Có môi trường Wokwi và môi trường phần cứng. |
| `include/env_sensor.h` | Khai báo `EnvData` gồm nhiệt độ, độ ẩm và cờ `valid`. Khai báo hai hàm cảm biến. |
| `src/env_sensor_dht20.cpp` | `env_sensor_init()` mở I2C với SDA 11 và SCL 12 rồi gọi `dht20.begin()`. `env_sensor_read(EnvData& out)` xóa cờ hợp lệ, đọc cảm biến, kiểm tra mã trả về, rồi ghi số đo và đặt hợp lệ khi thành công. |
| `src/main.cpp` | `setup()` mở Serial và báo kết quả khởi tạo. `loop()` gọi hàm đọc, in số đo nếu thành công, rồi đợi 2 giây trước lượt tiếp theo. |
| `diagram.json`, `wokwi.toml`, `chips/` | Mô tả mạch Wokwi, đường dẫn firmware và chip DHT20 mô phỏng. Dùng để tập kiểm tra phần đọc cảm biến trong mô phỏng. |

DHT20 dùng địa chỉ I2C **0x38**. Có thể hình dung địa chỉ là số nhận diện thiết bị trên dây SDA/SCL dùng chung. Thư viện chuyển dữ liệu từ cảm biến thành độ C và phần trăm độ ẩm. Trong bản RAR, dấu hiệu chạy được là hai số xuất hiện ở Serial #1. `EnvData` dùng nội bộ chứa thêm `valid`. Hợp đồng `EnvReading` dùng cho sóng chỉ gồm **hai trường float**, nên phía gửi cần đưa đúng hai số từ mẫu hợp lệ sang gói chung. [Thư viện DHT20](https://github.com/RobTillaart/DHT20) · [Cấu hình mô phỏng Wokwi](https://docs.wokwi.com/vscode/project-config)

### 10.2 Laptop làm gì với door_near

Kịch bản thiết kế của nhóm là:

1. **Broker chuyển sự kiện.** #2 gửi `door_near`. Gateway đang subscribe `door/events` nên biết có vật đi vào ngưỡng.
2. **Gateway lấy ảnh.** Camera laptop cung cấp hình. Cảm biến khoảng cách chỉ cho biết có vật ở gần, nên cần ảnh để phân biệt người với vật.
3. **YOLOv8n phát hiện người.** Mô hình phát hiện vật thể có thể trả nhãn `person`, hộp bao quanh và điểm tin cậy. Bước so khớp danh tính thuộc phần nhận diện khuôn mặt. Khi demo, kiểm tra riêng ca có người, người đã đăng ký và người không nhận ra. [YOLOv8 của Ultralytics](https://docs.ultralytics.com/models/yolov8)
4. **Gateway lưu và hiển thị.** Theo thiết kế, lưu thời điểm, sự kiện và kết quả để dashboard tra cứu lịch sử. SQLite là cơ sở dữ liệu lưu trong file trên laptop. Web Gateway hiển thị từ ứng dụng trên laptop, còn web #2 hiển thị trực tiếp từ ESP32.
5. **Gateway gửi kết quả về #2 nếu dùng LED.** Hai đầu cần thống nhất topic, nội dung và cách ánh xạ kết quả sang màu LED. Ở repo hiện tại còn thiếu cả luồng nhận lệnh và điều khiển LED trên #2. Chưa thể suy ra chân đấu một module LED ngoài từ firmware đang chạy.

### 10.3 CoreIOT dùng dữ liệu thế nào

- **Telemetry** là số đo được gửi theo thời gian, ví dụ 28,5 °C và 68% RH.
- **Event** là điều đã xảy ra, ví dụ một lượt đến gần cửa. **Alarm** là trạng thái cảnh báo được tạo theo quy tắc, ví dụ phát hiện người chưa xác minh.
- **RuleChain** là chuỗi bước xử lý một thông điệp. Ví dụ, nếu một bản tin độ ẩm hợp lệ vượt 75% thì tạo alarm và chuyển đến bước gửi thông báo, nếu RuleChain được cấu hình như vậy. Ví dụ này giải thích kiến trúc và cần cấu hình thật để demo.
- **Dashboard** trình bày dữ liệu và trạng thái. **RPC** cho phép gửi yêu cầu điều khiển về thiết bị khi Gateway và firmware có luồng tương ứng. Hiển thị telemetry và điều khiển thiết bị là hai đường dữ liệu cần kiểm tra riêng. [Tài liệu CoreIOT](https://coreiot.io/docs/) · [Giới thiệu Rule Engine](https://coreiot.io/docs/gioi-thieu-rule-engine-2/)

| Tiêu chí theo kiến trúc nhóm | Quan sát để chứng minh |
| --- | --- |
| T06, ESP-NOW | #1 phát hai mẫu. Serial và web #2 cập nhật theo. |
| T07, web trên thiết bị | Mở IP #2, xem khoảng cách và cập nhật được cài đặt. |
| T08, Gateway | Thấy MQTT đến broker, Gateway nhận đúng bản tin và chuyển dữ liệu theo luồng tích hợp. |
| T09, AI | Webcam có người. Model phát hiện người, rồi luồng nhận diện trả kết quả để kiểm tra. |
| T10 và N06, dashboard và lịch sử | Dashboard laptop hiển thị sự kiện và có thể tra lại bản ghi. |
| T11, CoreIOT dashboard | Số đo và sự kiện đến dashboard của đúng thiết bị. |
| T12 và T13, RuleChain và thông báo | Gửi tình huống thỏa điều kiện, quan sát alarm được tạo và thông báo đến đích. |

## 11 Build, nạp và mở Serial trên Windows

### 11.1 Chuẩn bị

Cần Yolo UNO #2, cáp USB-C có dữ liệu, laptop có PlatformIO, và một mạng hoặc hotspot **2,4 GHz**. Để biết cổng nào là #2, cắm **một board tại một thời điểm**. Nếu cần đổi Wi-Fi, chỉnh lời gọi `WiFi.begin(...)` trong [setup](../Node_DOOR/src/main.cpp#L103), rồi build lại. Laptop mở web cần truy cập được LAN của board.

### 11.2 Chạy theo thứ tự

Mở PowerShell. Các lệnh dưới đây dùng đường dẫn cài PlatformIO đã có trên máy. Nếu chạy trong terminal của PlatformIO và lệnh `pio` đã có sẵn, có thể dùng trực tiếp `pio`.

~~~powershell
Set-Location 'D:\project\Assignment-IoT-'
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"

# Kiểm tra build, kể cả khi board chưa cắm
& $pio run --project-dir Node_DOOR

# Cắm board số 2 rồi liệt kê COM
& $pio device list
~~~

Nếu kết quả hiện **COM7**, dùng `COM7` ở lệnh nạp dưới đây. Nếu hiện **COM5**, dùng `COM5`. Bạn sửa tham số trong terminal, còn file C++ không cần chứa số COM.

~~~powershell
# COM7 chỉ là ví dụ. Thay bằng cổng thực của board số 2
& $pio run --project-dir Node_DOOR -t upload --upload-port COM7

# Kiểm tra COM lại sau khi nạp rồi mở monitor ở 9600
& $pio device list
& $pio device monitor --port COM7 --baud 9600
~~~

- `&` trong PowerShell gọi chương trình theo đường dẫn lưu trong biến `$pio`. `--project-dir Node_DOOR` chọn thư mục có `platformio.ini` của #2. `-t upload` yêu cầu nạp sau khi build.
- Nếu nạp lần đầu cần bootloader, giữ **BOOT**, nhấn và thả **RESET**, rồi thả **BOOT**. Chạy lại `device list` vì cổng có thể đổi. Nếu cổng đang bận, đóng monitor và các phần mềm khác đang giữ COM trước khi nạp.
- Sau khi mở monitor, nhấn **RESET** để xem log khởi động. Tìm `Door web server: http://...`, `Wi-Fi STA MAC: ...` và `ESP-NOW ready`. Gõ đầy đủ `http://` khi mở địa chỉ board trong trình duyệt. Thoát monitor bằng `Ctrl+C`. [Lệnh PlatformIO](https://docs.platformio.org/en/latest/core/userguide/cmd_run.html) · [Chế độ nạp Yolo UNO](https://wiki.ohstem.vn/yolo_uno/arduino_yolo_uno/upload_code)

## 12 Bài test trên mạch thật

### 12.1 Test riêng board số 2

| Làm gì | Kết quả cần thấy |
| --- | --- |
| Build `Node_DOOR`. | PlatformIO báo `SUCCESS` và tạo firmware trong `Node_DOOR/.pio/build/yolo_uno/`. |
| Nạp #2, mở Serial rồi reset. | Board vào Wi-Fi và in IP web, MAC STA và kênh. |
| Mở IP #2 khi #1 chưa phát gói. | Trang tải được, ô nhiệt độ/độ ẩm hiện **Chưa có dữ liệu**. |
| Đặt bìa phẳng lần lượt ở 30, 50, 80 cm. | Khoảng cách web tăng theo. Ghi cả cm trên thước và cm trên web để biết độ lệch. |
| Tắt giám sát, đổi sang 60 cm rồi bấm lưu. Tải lại trang. | Web vẫn hiện **Tắt / 60 cm**. Nếu mở `/api/status`, thấy `false` và `60`. |
| Reset #2 rồi mở lại địa chỉ in trên Serial. | Cài đặt trở về **Bật / 50 cm**. |
| Kiểm tra phản hồi lỗi bằng API nếu cần. | Nội dung sai kiểu hoặc ngưỡng 146 cm với JSON hợp lệ trả **400**. Kiểu nội dung khác `application/json` trả **415**. |

### 12.2 Test hai board

1. Kiểm tra DHT20 trên Serial #1 trước. Bản RAR dùng 115200. Firmware tích hợp của nhóm có thể dùng cấu hình khác, chọn theo mã đang nạp.
2. Cần bản #1 có sender ESP-NOW. Dùng cùng kênh Wi-Fi và đúng MAC STA của #2 nếu unicast. Nếu muốn kiểm tra định dạng trước khi ghép DHT20, người làm #1 có thể phát mẫu cố định theo hợp đồng chung mỗi 5 giây.
3. Đề nghị gửi **28,5 °C / 68%** trước và **29 °C / 70%** sau. Một lượt đạt khi thấy cả hai mẫu lần lượt trên Serial #2 và trên web. Ghi lại thời điểm, MAC đích, kênh của cả hai board và ảnh web.
4. Nếu muốn thử bộ lọc, gửi **29 °C / 101%** sau một mẫu hợp lệ. Kết quả mong đợi là #2 bỏ mẫu lỗi và tiếp tục giữ mẫu hợp lệ. Đổi lại số hợp lệ để xác nhận lần truyền sau vẫn đến.
5. Cuối cùng chuyển #1 sang số đo DHT20 thật. So sánh Serial #1, Serial #2 và web #2. Cho cảm biến thời gian đáp ứng để quan sát số đo thay đổi.

### 12.3 Test broker, Gateway và CoreIOT

1. Nhận IP và cấu hình broker từ Ân, điền `mqttHost`, `mqttUser`, `mqttPassword` trong `Shared/network_config.h`. Nạp lại #2. Mở subscriber trên `door/events` và giữ nó chạy trước khi đưa vật tới.
2. Trên web bật giám sát và đặt ngưỡng 50 cm. Dùng **số đo web** để chọn một vị trí xa hơn 55 cm và một vị trí trong ngưỡng nhưng từ 20 cm trở lên. Ví dụ **65 cm → 40 cm → giữ yên → 65 cm → 40 cm**. Subscriber cần nhận **hai** thông điệp `{"event":"door_near"}`. Thử thêm với giám sát tắt. Lúc này khoảng cách vẫn cập nhật và bước đưa vật vào gần không phát sự kiện.
3. Cho Gateway thật subscribe. Kiểm tra log theo thứ tự **nhận topic → kích hoạt camera → có kết quả → ghi lịch sử → dashboard cập nhật**. Gõ hoặc gửi thử sự kiện từ công cụ MQTT phù hợp nếu cần test Gateway độc lập với Sharp.
4. Khi đã có luồng trả kết quả, kiểm tra thông điệp từ Gateway, lệnh tới #2 và phản ứng LED. Dùng tài liệu đấu LED của module đã chốt và chân được khai báo trong firmware tích hợp.
5. Kiểm tra telemetry hoặc sự kiện đã tới đúng thiết bị CoreIOT. Tạo từng tình huống thỏa quy tắc đã cài và kiểm tra từng đầu ra, gồm lần tạo alarm và thông báo thực tế.

**Ghi bằng chứng theo từng mốc.** Build qua chứng minh mã nguồn biên dịch được. Log Serial chứng minh board đã chạy tới một điểm. JSON HTTP chứng minh API trả dữ liệu. Log subscriber chứng minh bản tin đi qua broker. Ảnh alarm và thông báo chứng minh luồng CoreIOT chạy đến đích. Bản Node DOOR đã được build PlatformIO và test luồng nhận trên máy. Các phép đo và truyền giữa hai board còn phải xác nhận trên mạch thật.

### 12.4 Theo dõi một ví dụ xuyên hệ thống

Giả sử #2 đã nhận **28,5 °C / 68% RH** từ #1, web đặt ngưỡng **50 cm**, broker đang kết nối và lần đo trước ở **65 cm**.

1. Sharp cho ra **1.400 mV** khi vật tiến lại. Bảng nội suy đổi mV thành **45 cm** và ghi vào `door.distanceCm`.
2. `ready` đang đúng vì lần trước vật ở 65 cm. Vòng lặp phát `door_near` lên `door/events`. Khi thư viện trả thành công, firmware đặt `ready = false`.
3. Trình duyệt hỏi trạng thái tiếp theo và nhận **45 cm, 28,5 °C, 68% RH**. Giá trị môi trường đến từ gói ESP-NOW. Khoảng cách đến từ mẫu ADC.
4. Trong bản tích hợp, Gateway nhận sự kiện và camera chụp hoặc đọc ảnh. Nếu AI phát hiện người chưa xác minh, kết quả có thể đi theo hai nhánh đã cấu hình. Một nhánh chuyển lệnh để #2 đổi màu LED, nhánh còn lại chuyển sự kiện lên CoreIOT để RuleChain xét alarm.
5. Ở ví dụ này, **68%** thấp hơn mốc **75%** của ví dụ RuleChain độ ẩm. Nếu alarm an ninh xuất hiện, hãy tìm bản tin nhận diện và kiểm tra quy tắc thực tế đã kích hoạt.

## 13 Tìm lỗi từ điểm quan sát được

| Triệu chứng | Kiểm tra tiếp ở đâu |
| --- | --- |
| Không thấy COM khi cắm | Dùng cáp USB-C có dữ liệu, cắm #2 một mình, xem cổng nào xuất hiện trong `device list`. Khi cần, vào bootloader rồi liệt kê lại. |
| Build báo không tìm thấy `esp_now_recv_info_t` | So sánh phiên bản framework trong log build. Bản #2 đã build bằng Arduino-ESP32 3.3.12, có kiểu callback đang dùng. |
| Có COM nhưng báo cổng đang bận | Đóng Serial Monitor của VS Code hoặc phần mềm khác. Chạy lại lệnh nạp với đúng COM. |
| Có log khởi động nhưng chưa có IP | Kiểm tra SSID, mật khẩu và băng 2,4 GHz. Web và bộ nhận ESP-NOW trên #2 được khởi tạo sau khi firmware thấy Wi-Fi kết nối. |
| Có IP và laptop không mở được web | Dùng đúng `http://` và IP mới in trên Serial. Kiểm tra laptop ở LAN có thể truy cập board, ví dụ cùng một hotspot cho phép các máy nối với nhau. |
| Web mở nhưng khoảng cách luôn ngoài dải | Kiểm tra D3/GPIO6, nguồn 5 V, GND chung, hướng bìa và mV. Có thể đối chiếu mV với khoảng 450–2.550 trong bảng. |
| Sharp ra số hợp lý nhưng web cập nhật chậm | Nhìn tần suất hỏi web khoảng 1 giây và giữ bìa đủ lâu. Nếu nghi ngờ front end, mở `/api/status` để xem giá trị server trả. |
| `ESP-NOW ready` nhưng ô nhiệt ẩm trống | Kiểm tra #1 có sender thật. So kênh, MAC STA, độ dài gói và thứ tự hai `float`. |
| Serial #2 có mẫu mới, web chưa đổi | Đợi lượt hỏi tiếp theo, rồi mở `/api/status` trên đúng IP #2 để xem `temperatureC` và `humidityPercent`. |
| Có mẫu cũ nhưng không thấy thêm log `ENV` | Kiểm tra lại #1 và sóng. Web giữ mẫu hợp lệ cuối trong phiên hiện tại. |
| Web đổi khoảng cách nhưng broker trống | Kiểm tra `mqttHost` trong `Shared/network_config.h`, kết nối broker, tài khoản, topic, giám sát đang bật và mốc mở lại. |
| Broker có sự kiện, camera chưa chạy | Kiểm tra log và đăng ký topic trên Gateway, rồi kiểm tra webcam độc lập. |
| Gateway có kết quả, CoreIOT chưa báo | Kiểm tra đường gửi lên cloud, thiết bị đích và dữ liệu đầu vào RuleChain. |

Cách khoanh vùng nhanh nhất là tìm **hai mốc kề nhau** trên đường dữ liệu. Ví dụ #1 có log gửi nhưng #2 chưa có log nhận thì kiểm tra liên kết ESP-NOW. Nếu #2 đã in số mà API không có số, kiểm tra từ trạng thái `door` đến `sendStatus()`. Mỗi test nên thay một yếu tố để biết kết quả đổi vì đâu.

### Phần cần lấy từ đội để ghép bài

- **Hiếu Anh.** Firmware #1 đọc DHT20 và phát `EnvReading` trên ESP-NOW. Nếu dashboard cloud cần số liệu môi trường, xác nhận thêm đường telemetry từ #1 đến Gateway và cấu hình CoreIOT/RuleChain.
- **Ân.** Cách chạy broker và Gateway, IP LAN, thông số kết nối, bản nhận `door/events`, camera, AI và sửa lỗi từ log.
- **Nhóm.** Thống nhất người phụ trách đường kết quả AI → lệnh về #2 → LED RGB, cùng topic, payload và chân LED nếu dùng module ngoài. Khi đã có bản ghép, chạy đầy đủ các mốc ở phần 12 trên hai board thật.

## 14 Tự kiểm tra trước khi demo

Đọc câu hỏi, thử trả lời thành tiếng, rồi so với đáp án.

1. **Code ghi số 6, bạn cắm chân nào?** Cắm Sharp `VO` vào **D3** vì chip GPIO6 được đưa ra lỗ số 3 trên Yolo UNO.
2. **ADC đọc 1.400 mV thì code trả bao nhiêu?** **45 cm**, nội suy giữa 1.550 mV / 40 cm và 1.250 mV / 50 cm.
3. **Vì sao trước khi #1 gửi, web không hiện 0 °C?** Vì `hasEnvironmentReading` đang là `false`, nên WebServer trả `null`.
4. **`ESP-NOW ready` có đủ để kết luận hai board nói chuyện được chưa?** Cần thấy mẫu do #1 phát xuất hiện cả ở log `ENV` lẫn web #2.
5. **Ngưỡng 50 cm. Một vật đi 65 → 40 → 52 → 40 cm. Bao nhiêu thông điệp nếu MQTT chạy tốt?** **Một.** 52 cm vẫn chưa đạt mốc mở lại 55 cm.
6. **Tắt giám sát thì Sharp có ngừng đo không?** `loop()` vẫn cập nhật khoảng cách. Cờ tắt chặn nhánh phát sự kiện MQTT.
7. **Tại sao chỉnh 60 cm xong refresh vẫn giữ, nhưng reset lại mất?** Refresh chỉ tải lại trình duyệt. Reset mạch làm trạng thái trong RAM khởi tạo lại.
8. **COM dùng để mở web được không?** Dùng IP board cho web. COM xác định cổng USB Serial khi nạp và theo dõi log.
9. **Web #2 chạy được chưa đủ để chứng minh phần nào?** ESP-NOW khi thiếu sender, nhận MQTT tại broker, camera/Gateway và luồng báo CoreIOT. Mỗi phần cần bằng chứng của chính nó.
10. **YOLO thấy nhãn person rồi biết người đó là ai chưa?** Cần thêm bước nhận diện khuôn mặt và dữ liệu người đã đăng ký.

### Tóm tắt để trình bày

> Board #2 đọc điện áp analog từ Sharp ở chân D3, đổi mV sang cm bằng bảng nội suy rồi hiển thị qua WebServer. Board #1 đọc DHT20 qua I2C. Khi #1 phát gói ESP-NOW đúng cấu trúc, callback ở #2 chuyển mẫu qua hàng đợi để vòng lặp cập nhật web. Khi khoảng cách vào ngưỡng, #2 phát MQTT đến broker để Gateway bắt đầu xử lý. Mốc mở lại cao hơn ngưỡng 5 cm giúp mỗi lượt vào gần chỉ phát một sự kiện trong điều kiện kiểm thử. Gateway, camera và CoreIOT được kiểm tra tiếp từ bản tin đó.

### Tài liệu gốc nên giữ để tra lại

- Tổ chức repo và lịch sử bàn giao. [README](../README.md) · [TREE](../TREE.md)
- Chân vật lý và cách nạp. [Sơ đồ Yolo UNO](https://ohstem.vn/wp-content/uploads/2023/12/pinout-mach-yolo-uno.png) · [Nạp firmware Yolo UNO](https://wiki.ohstem.vn/yolo_uno/arduino_yolo_uno/upload_code)
- Phần đo và liên lạc. [Datasheet Sharp](https://global.sharp/products/device/lineup/data/pdf/datasheet/gp2y0a02yk_e.pdf) · [ADC ESP32](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/adc.html) · [ESP-NOW](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/network/esp_now.html)
- Phần laptop và cloud. [MQTT 3.1.1](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html) · [YOLOv8](https://docs.ultralytics.com/models/yolov8) · [CoreIOT](https://coreiot.io/docs/)
