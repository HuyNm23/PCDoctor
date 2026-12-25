# 🩺 PC Doctor – Khám tổng quát máy tính

Ứng dụng Windows viết bằng Python (giao diện customtkinter) để kiểm tra nhanh "sức khỏe" máy.

## Tính năng
| Mục | Nội dung |
|---|---|
| Tổng quan | Điểm sức khỏe 0–100, kết luận và cảnh báo, CPU/RAM/pin cập nhật trực tiếp, top 5 app ngốn RAM |
| CPU & RAM | Tên CPU, số nhân/luồng, xung nhịp, tải từng luồng (trực tiếp), RAM, bộ nhớ ảo |
| Pin & Nguồn | % pin, đang sạc hay không, công suất sạc/xả (W), điện áp, **độ chai pin**, số lần sạc, xuất báo cáo pin của Windows |
| Ổ đĩa | Dung lượng từng ổ, tình trạng ổ cứng (Healthy/Warning), SSD/HDD, NVMe/SATA, nhiệt độ, độ hao mòn |
| Ứng dụng chạy ngầm | Danh sách app/tiến trình, sắp xếp theo CPU/RAM, tìm kiếm, **tắt app** (có chặn tiến trình hệ thống) |
| Khởi động cùng máy | Các app tự chạy khi bật máy |
| Nhiệt độ | Cảm biến của Windows, ổ đĩa, và LibreHardwareMonitor nếu đang mở |
| Bản quyền Windows | Đã kích hoạt chưa, loại key (OEM/Retail/KMS…), 5 ký tự cuối của key, máy có key trong BIOS không |

Có thêm nút **Xuất báo cáo** để lưu toàn bộ kết quả ra file `.txt`.

## Cách chạy
1. Cài [Python 3.10+](https://www.python.org/downloads/). Khi cài, nhớ tick **"Add Python to PATH"**.
2. Bấm đúp **`run.bat`**. Lần đầu sẽ tự cài thư viện.

Hoặc chạy bằng tay:
```
pip install -r requirements.txt
python main.py
```

## Đóng gói thành file .exe
Bấm đúp **`build_exe.bat`**. File `dist\PCDoctor.exe` chạy được trên máy khác mà không cần cài Python, và tự xin quyền Admin khi mở.

## Lưu ý
- Nên chạy **quyền Admin** để đọc đủ độ chai pin, nhiệt độ và thông tin ổ cứng.
- Windows không có sẵn nhiệt độ từng nhân CPU. Muốn xem thì mở **LibreHardwareMonitor** rồi bấm "Quét lại".
- Windows không đo được công suất củ sạc hay nguồn máy bàn, chỉ đo được công suất sạc vào/xả ra từ pin.

## Cấu trúc code
- `collectors.py`: lấy thông tin máy (psutil + PowerShell/WMI), chấm điểm, tạo báo cáo. Chạy riêng `python collectors.py` sẽ in báo cáo ra màn hình.
- `main.py`: giao diện.
