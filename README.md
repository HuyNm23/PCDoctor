<p align="center"><img src="assets/logo.png" width="120" alt="TH²"></p>

# 🩺 PC Doctor TH² – Khám tổng quát máy tính

Ứng dụng Windows kiểm tra nhanh "sức khỏe" máy: CPU, RAM, pin, ổ cứng, nhiệt độ, app chạy ngầm, bản quyền Windows.

## ⚡ Cách dùng nhanh nhất (không cần cài gì)
1. Tải file **[`PCDoctor.exe`](release/PCDoctor.exe)** (bấm vào rồi chọn nút *Download raw file*).
2. Bấm đúp là chạy. App sẽ hỏi quyền Admin để đọc đủ thông tin (bấm *No* vẫn chạy được, chỉ thiếu vài mục).

👉 **Chép riêng file `PCDoctor.exe` vào USB là mang sang máy khác chạy được luôn**, không cần Python, không cần cài đặt.

> Lần đầu mở, Windows SmartScreen có thể báo "Windows protected your PC" vì file chưa có chữ ký số.
> Bấm **More info → Run anyway**.

## Tính năng
| Mục | Nội dung |
|---|---|
| Tổng quan | Điểm sức khỏe 0–100, kết luận và cảnh báo, CPU/RAM/pin cập nhật trực tiếp, top 5 app ngốn RAM |
| CPU & RAM | Tên CPU, số nhân/luồng, xung nhịp, tải từng luồng (trực tiếp), RAM, bộ nhớ ảo |
| Pin & Nguồn | % pin, đang sạc hay không, công suất sạc/xả (W), điện áp, **độ chai pin**, số lần sạc, xuất báo cáo pin |
| Ổ đĩa | Dung lượng từng ổ, tình trạng ổ cứng, SSD/HDD, NVMe/SATA, nhiệt độ, độ hao mòn |
| Ứng dụng chạy ngầm | Danh sách app/tiến trình, sắp xếp theo CPU/RAM, tìm kiếm, **tắt app** (chặn tắt tiến trình hệ thống) |
| Khởi động cùng máy | Các app tự chạy khi bật máy |
| Nhiệt độ | Cảm biến của Windows, ổ đĩa, và LibreHardwareMonitor nếu đang mở |
| Bản quyền Windows | Đã kích hoạt chưa, loại key (OEM/Retail/KMS…), 5 ký tự cuối của key, key trong BIOS |

Có nút **Xuất báo cáo** để lưu kết quả ra file `.txt`.

## Chạy từ mã nguồn (dành cho dev)
> ⚠️ Nếu tải bằng nút **Code → Download ZIP**, phải **giải nén (Extract All)** trước, đừng chạy trực tiếp trong file ZIP.

1. Cài [Python 3.10+](https://www.python.org/downloads/), tick **"Add Python to PATH"**.
2. Bấm đúp **`run.bat`** (lần đầu tự cài thư viện).

Hoặc:
```
pip install -r requirements.txt
python main.py
```

## Tự đóng gói file .exe
Bấm đúp **`build_exe.bat`** → ra file `dist\PCDoctor.exe` (dùng cấu hình trong `PCDoctor.spec`).

## Lưu ý
- Nên chạy **quyền Admin** để đọc đủ độ chai pin, nhiệt độ và thông tin ổ cứng.
- Windows không có sẵn nhiệt độ từng nhân CPU. Muốn xem thì mở **LibreHardwareMonitor** rồi bấm "Quét lại".
- Windows chỉ đo được công suất sạc vào / xả ra từ pin, không đo được công suất củ sạc hay nguồn máy bàn.

## Cấu trúc code
- `collectors.py`: lấy thông tin máy (psutil + PowerShell/WMI), chấm điểm, tạo báo cáo.
- `main.py`: giao diện (customtkinter).
- `assets/`: logo TH² (`make_logo.py` để tạo lại logo).
- `PCDoctor.spec`: cấu hình đóng gói PyInstaller.
- `release/PCDoctor.exe`: bản chạy độc lập đã đóng gói sẵn.
