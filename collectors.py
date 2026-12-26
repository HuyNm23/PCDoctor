"""
PC Doctor TH² - phần thu thập thông tin máy tính.

Dùng psutil cho các số liệu đa nền tảng và PowerShell/WMI cho các thông tin
riêng của Windows (bản quyền, pin chi tiết, sức khỏe ổ cứng, nhiệt độ...).
Khi quét toàn bộ trên Windows, gom mọi truy vấn WMI/CIM vào 1 phiên PowerShell
duy nhất để giảm mạnh tải CPU/RAM và tăng tốc độ quét.
"""
from __future__ import annotations

import base64
import ctypes
import datetime
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import psutil

IS_WINDOWS = sys.platform == "win32"
_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
_UNSET = object()


# --------------------------------------------------------------------------- #
# Tiện ích
# --------------------------------------------------------------------------- #
def is_admin() -> bool:
    if IS_WINDOWS:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return hasattr(os, "geteuid") and os.geteuid() == 0


def run_ps(script: str, timeout: int = 30):
    """Chạy một đoạn PowerShell, trả về kết quả JSON đã parse (hoặc None)."""
    if not IS_WINDOWS:
        return None
    full = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$ErrorActionPreference='SilentlyContinue';" + script
    )
    encoded = base64.b64encode(full.encode("utf-16-le")).decode("ascii")
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            capture_output=True, timeout=timeout, creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = r.stdout.decode("utf-8", errors="replace").strip()
    if not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def _get_power_plan() -> str | None:
    if not IS_WINDOWS:
        return None
    try:
        r = subprocess.run(
            ["powercfg", "/getactivescheme"],
            capture_output=True, timeout=8, creationflags=_NO_WINDOW,
        )
        out = r.stdout.decode("utf-8", errors="replace").strip()
        if not out:
            out = r.stdout.decode("mbcs", errors="replace").strip()
        m = re.search(r"\((.+)\)", out)
        return m.group(1) if m else (out or None)
    except (OSError, subprocess.TimeoutExpired):
        return None


def as_list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def fmt_bytes(n) -> str:
    if n is None:
        return "—"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def fmt_duration(seconds) -> str:
    seconds = int(seconds or 0)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m, _ = divmod(rem, 60)
    parts = []
    if d:
        parts.append(f"{d} ngày")
    if d or h:
        parts.append(f"{h} giờ")
    parts.append(f"{m} phút")
    return " ".join(parts)


# --------------------------------------------------------------------------- #
# Hệ thống chung
# --------------------------------------------------------------------------- #
def get_system(raw=_UNSET) -> dict:
    boot = psutil.boot_time()
    d = {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "version": platform.version(),
        "arch": platform.machine(),
        "maker": None, "model": None, "bios": None, "serial": None,
        "gpus": [],
        "boot_time": datetime.datetime.fromtimestamp(boot).strftime("%H:%M %d/%m/%Y"),
        "uptime_s": time.time() - boot,
    }
    if IS_WINDOWS:
        r = run_ps(r"""
$os=Get-CimInstance Win32_OperatingSystem; $cs=Get-CimInstance Win32_ComputerSystem; $b=Get-CimInstance Win32_BIOS;
$g=@(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,AdapterRAM);
[pscustomobject]@{OS=$os.Caption;Ver=$os.Version;Build=$os.BuildNumber;Maker=$cs.Manufacturer;
 Model=$cs.Model;BIOS=$b.SMBIOSBIOSVersion;Serial=$b.SerialNumber;GPU=$g} | ConvertTo-Json -Depth 4 -Compress
""") if raw is _UNSET else raw
        if isinstance(r, dict):
            if r.get("OS"):
                d["os"] = r["OS"]
            d["version"] = f'{r.get("Ver") or ""} (build {r.get("Build") or "?"})'
            d["maker"], d["model"] = r.get("Maker"), r.get("Model")
            d["bios"], d["serial"] = r.get("BIOS"), r.get("Serial")
            for g in as_list(r.get("GPU")):
                if isinstance(g, dict):
                    d["gpus"].append({"name": g.get("Name"), "driver": g.get("DriverVersion"),
                                      "vram": g.get("AdapterRAM")})
    return d


# --------------------------------------------------------------------------- #
# CPU & RAM
# --------------------------------------------------------------------------- #
def _cpu_name() -> str:
    if IS_WINDOWS:
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                               r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except Exception:
            pass
    elif os.path.exists("/proc/cpuinfo"):
        with open("/proc/cpuinfo", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    return platform.processor() or "Không rõ"


def get_cpu_ram() -> dict:
    per_core = psutil.cpu_percent(interval=0.5, percpu=True)
    freq = psutil.cpu_freq()
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    return {
        "name": _cpu_name(),
        "physical": psutil.cpu_count(logical=False),
        "logical": psutil.cpu_count(logical=True),
        "freq_current": freq.current if freq else None,
        "freq_max": freq.max if freq and freq.max else None,
        "usage_total": sum(per_core) / len(per_core) if per_core else 0,
        "usage_per_core": per_core,
        "ram_total": vm.total, "ram_used": vm.total - vm.available,
        "ram_available": vm.available, "ram_percent": vm.percent,
        "swap_total": sw.total, "swap_used": sw.used, "swap_percent": sw.percent,
    }


# --------------------------------------------------------------------------- #
# Bản quyền Windows
# --------------------------------------------------------------------------- #
WIN_APP_ID = "55c92734-d682-4d71-983e-d6ec3f16059f"
LICENSE_STATUS = {
    0: "Chưa kích hoạt",
    1: "Đã kích hoạt",
    2: "Đang trong thời gian dùng thử",
    3: "Đang được gia hạn tạm (OOT grace)",
    4: "Bị đánh dấu không chính hãng",
    5: "Cần kích hoạt (chế độ thông báo)",
    6: "Gia hạn mở rộng",
}


def get_license(raw=_UNSET) -> dict:
    d = {"items": [], "activated": None, "oem_key_in_bios": None, "notes": []}
    if not IS_WINDOWS:
        d["notes"].append("Chỉ kiểm tra được bản quyền trên Windows.")
        return d
    r = run_ps(rf"""
$p=@(Get-CimInstance SoftwareLicensingProduct -Filter "ApplicationID='{WIN_APP_ID}' AND PartialProductKey IS NOT NULL" |
  Select-Object Name,Description,LicenseStatus,PartialProductKey,GracePeriodRemaining,ProductKeyChannel);
$oa=(Get-CimInstance SoftwareLicensingService).OA3xOriginalProductKey;
[pscustomobject]@{{P=$p;OEM=[bool]$oa}} | ConvertTo-Json -Depth 4 -Compress
""", timeout=60) if raw is _UNSET else raw
    if not isinstance(r, dict):
        d["notes"].append("Không đọc được thông tin bản quyền (WMI không phản hồi).")
        return d
    d["oem_key_in_bios"] = r.get("OEM")
    for p in as_list(r.get("P")):
        if not isinstance(p, dict):
            continue
        desc = (p.get("Description") or "")
        up = (desc + " " + (p.get("ProductKeyChannel") or "")).upper()
        if "KMS" in up:
            channel = "Volume KMS (kích hoạt qua máy chủ KMS)"
        elif "MAK" in up:
            channel = "Volume MAK (key doanh nghiệp)"
        elif "OEM" in up:
            channel = "OEM (bản quyền theo máy)"
        elif "RETAIL" in up:
            channel = "Retail (key mua lẻ)"
        else:
            channel = p.get("ProductKeyChannel") or "Không rõ"
        code = p.get("LicenseStatus")
        grace = p.get("GracePeriodRemaining") or 0
        d["items"].append({
            "name": p.get("Name"), "description": desc, "status_code": code,
            "status_text": LICENSE_STATUS.get(code, f"Mã {code}"),
            "key_tail": p.get("PartialProductKey"), "channel": channel,
            "grace_days": round(grace / 1440, 1) if grace else None,
            "is_kms": "KMS" in up,
        })
    if d["items"]:
        d["activated"] = any(i["status_code"] == 1 for i in d["items"])
        if any(i["is_kms"] for i in d["items"]):
            d["notes"].append(
                "Máy đang kích hoạt qua KMS. Với máy công ty/trường học thì bình thường. "
                "Với máy cá nhân, KMS thường là dấu hiệu dùng tool crack (KMSpico, KMSAuto...), "
                "có rủi ro bảo mật và cần gia hạn định kỳ.")
    else:
        d["activated"] = False
        d["notes"].append("Không tìm thấy key Windows nào được cài.")
    if d["oem_key_in_bios"]:
        d["notes"].append("Máy có key Windows bản quyền gắn sẵn trong BIOS (máy mua kèm Windows).")
    return d


# --------------------------------------------------------------------------- #
# Pin & nguồn điện
# --------------------------------------------------------------------------- #
def get_battery(raw=_UNSET) -> dict:
    d = {"present": False, "percent": None, "plugged": None, "secsleft": None,
         "design_mwh": None, "full_mwh": None, "health": None, "cycle": None,
         "voltage_v": None, "charge_w": None, "discharge_w": None,
         "name": None, "maker": None, "chemistry": None, "power_plan": None, "notes": []}
    b = psutil.sensors_battery()
    if b is not None:
        d.update(present=True, percent=b.percent, plugged=b.power_plugged)
        if b.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) and b.secsleft > 0:
            d["secsleft"] = b.secsleft

    if IS_WINDOWS:
        if raw is _UNSET:
            d["power_plan"] = _get_power_plan()
            r = run_ps(r"""
function One($c,$p){ Get-CimInstance -Namespace root/wmi -ClassName $c | Select-Object -First 1 -Property $p }
[pscustomobject]@{
 S=One 'BatteryStaticData' @('DesignedCapacity','ManufactureName','DeviceName','Chemistry');
 F=One 'BatteryFullChargedCapacity' @('FullChargedCapacity');
 T=One 'BatteryStatus' @('Voltage','ChargeRate','DischargeRate','PowerOnline','Charging');
 C=One 'BatteryCycleCount' @('CycleCount')
} | ConvertTo-Json -Depth 4 -Compress
""") if d["present"] else None
        else:
            r = raw if isinstance(raw, dict) else None
            plan_txt = r.get("Plan") if isinstance(r, dict) else None
            if isinstance(plan_txt, str) and plan_txt.strip():
                m = re.search(r"\((.+)\)", plan_txt)
                d["power_plan"] = m.group(1) if m else plan_txt.strip()
            else:
                d["power_plan"] = _get_power_plan()

        if d["present"]:
            if isinstance(r, dict):
                s, f = r.get("S") or {}, r.get("F") or {}
                t, c = r.get("T") or {}, r.get("C") or {}

                def _valid(v, lo=1, hi=500_000):
                    return v if isinstance(v, (int, float)) and lo <= v <= hi else None

                d["design_mwh"] = _valid(s.get("DesignedCapacity"), 1000, 500_000)
                d["full_mwh"] = _valid(f.get("FullChargedCapacity"), 100, 500_000)
                d["name"] = (str(s.get("DeviceName") or "").replace("\x00", "").strip()) or None
                d["maker"] = (str(s.get("ManufactureName") or "").replace("\x00", "").strip()) or None
                chem_map = {1: "Khác", 2: "Không rõ", 3: "Chì-axit", 4: "NiCd", 5: "NiMH",
                            6: "Li-ion", 7: "Zinc-air", 8: "Li-Polymer",
                            "LION": "Li-ion", "LIP": "Li-Polymer", "LI-P": "Li-Polymer"}
                raw_chem = s.get("Chemistry")
                if isinstance(raw_chem, str):
                    d["chemistry"] = chem_map.get(raw_chem.strip().upper(), raw_chem.strip() or None)
                else:
                    d["chemistry"] = chem_map.get(raw_chem, None)
                d["cycle"] = _valid(c.get("CycleCount"), 1, 50_000)
                volt = _valid(t.get("Voltage"), 1000, 50_000)
                if volt:
                    d["voltage_v"] = volt / 1000
                chg = _valid(t.get("ChargeRate"), 1, 500_000)
                if chg:
                    d["charge_w"] = chg / 1000
                dis = _valid(t.get("DischargeRate"), 1, 500_000)
                if dis:
                    d["discharge_w"] = dis / 1000
                if d["design_mwh"] and d["full_mwh"]:
                    d["health"] = min(100.0, d["full_mwh"] / d["design_mwh"] * 100)
            if d["health"] is None:
                d["notes"].append("Không đọc được độ chai pin. Thử chạy app với quyền Admin, "
                                  "hoặc bấm 'Tạo báo cáo pin' để Windows xuất báo cáo chi tiết.")
    if d["present"]:
        d["notes"].append("Windows chỉ đo được công suất sạc vào pin / xả ra từ pin (W). "
                          "Công suất thật của củ sạc thì xem nhãn trên củ sạc.")
    else:
        d["notes"].append("Không phát hiện pin, có thể đây là máy bàn. Windows không đo được "
                          "công suất nguồn (PSU) của máy bàn, cần đồng hồ đo điện hoặc xem nhãn nguồn.")
    return d


def create_battery_report() -> str | None:
    """Gọi powercfg /batteryreport, trả về đường dẫn file HTML."""
    if not IS_WINDOWS:
        return None
    out = os.path.join(os.path.expanduser("~"), "Documents", "battery-report.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        subprocess.run(["powercfg", "/batteryreport", "/output", out],
                       capture_output=True, timeout=60, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out if os.path.exists(out) else None


# --------------------------------------------------------------------------- #
# Ổ đĩa
# --------------------------------------------------------------------------- #
_MEDIA = {0: "Không rõ", 3: "HDD", 4: "SSD", 5: "SCM"}
_BUS = {1: "SCSI", 3: "ATA", 7: "USB", 8: "RAID", 10: "SAS", 11: "SATA",
        12: "SD", 15: "File-backed", 17: "NVMe"}
_HEALTH = {0: "Healthy", 1: "Warning", 2: "Unhealthy", 5: "Unknown"}


def get_disks(raw=_UNSET) -> dict:
    d = {"partitions": [], "physical": [], "notes": []}
    for p in psutil.disk_partitions(all=False):
        if "cdrom" in p.opts or not p.fstype:
            continue
        if not IS_WINDOWS and "ro" in p.opts.split(","):
            continue
        if p.mountpoint.startswith(("/snap", "/boot/efi", "/var/lib")):
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
        except (PermissionError, OSError):
            continue
        d["partitions"].append({"device": p.device, "mount": p.mountpoint, "fstype": p.fstype,
                                "total": u.total, "used": u.used, "free": u.free,
                                "percent": u.percent})
    if IS_WINDOWS:
        r = run_ps(r"""
@(Get-CimInstance -Namespace root/Microsoft/Windows/Storage -ClassName MSFT_PhysicalDisk | ForEach-Object {
 $c = Get-CimAssociatedInstance -InputObject $_ -Association MSFT_PhysicalDiskToStorageReliabilityCounter -ResultClassName MSFT_StorageReliabilityCounter;
 [pscustomobject]@{Name=$_.FriendlyName;Media=$_.MediaType;Bus=$_.BusType;Health=$_.HealthStatus;
  Size=$_.Size;Temp=$c.Temperature;Wear=$c.Wear;Hours=$c.PowerOnHours} }) | ConvertTo-Json -Depth 3 -Compress
""") if raw is _UNSET else raw
        for x in as_list(r):
            if not isinstance(x, dict):
                continue

            def m(v, table):
                return table.get(v, str(v)) if isinstance(v, int) else (v or "Không rõ")
            temp_raw = x.get("Temp")
            temp_ok = temp_raw if isinstance(temp_raw, (int, float)) and 5 < temp_raw < 120 else None
            d["physical"].append({
                "name": x.get("Name"), "media": m(x.get("Media"), _MEDIA),
                "bus": m(x.get("Bus"), _BUS), "health": m(x.get("Health"), _HEALTH),
                "size": x.get("Size"), "temp": temp_ok,
                "wear": x.get("Wear"), "hours": x.get("Hours") or None,
            })
        if d["physical"] and all(p["hours"] is None for p in d["physical"]) and not is_admin():
            d["notes"].append("Chạy với quyền Admin để xem thêm nhiệt độ, độ hao mòn và số giờ hoạt động của ổ.")
    return d


# --------------------------------------------------------------------------- #
# Tiến trình & khởi động
# --------------------------------------------------------------------------- #
def get_processes() -> dict:
    procs = []
    for p in psutil.process_iter(["pid", "name", "username", "memory_info"]):
        try:
            p.cpu_percent(None)
            procs.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    time.sleep(0.6)
    ncpu = psutil.cpu_count() or 1
    rows = []
    for p in procs:
        try:
            info = p.info
            if info["pid"] == 0:
                continue
            cpu = p.cpu_percent(None) / ncpu
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        mem = info["memory_info"].rss if info.get("memory_info") else 0
        user = (info.get("username") or "").split("\\")[-1]
        rows.append({"pid": info["pid"], "name": info.get("name") or "?", "cpu": cpu,
                     "mem": mem, "user": user or "SYSTEM"})
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["name"], {"name": r["name"], "count": 0, "cpu": 0.0,
                                          "mem": 0, "pids": [], "user": r["user"]})
        g["count"] += 1
        g["cpu"] += r["cpu"]
        g["mem"] += r["mem"]
        g["pids"].append(r["pid"])
    return {"count": len(rows), "list": rows,
            "groups": sorted(groups.values(), key=lambda g: g["mem"], reverse=True)}


PROTECTED = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "services.exe",
             "lsass.exe", "winlogon.exe", "svchost.exe", "dwm.exe", "fontdrvhost.exe",
             "memory compression", "secure system", "lsaiso.exe"}


def kill_pids(pids) -> tuple[int, list[str]]:
    ok, errors = 0, []
    for pid in pids:
        try:
            psutil.Process(pid).terminate()
            ok += 1
        except psutil.NoSuchProcess:
            ok += 1
        except psutil.AccessDenied:
            errors.append(f"PID {pid}: không đủ quyền (cần Admin)")
        except Exception as e:  # noqa: BLE001
            errors.append(f"PID {pid}: {e}")
    return ok, errors


def get_startup(raw=_UNSET) -> dict:
    d = {"items": [], "notes": []}
    if not IS_WINDOWS:
        d["notes"].append("Danh sách ứng dụng khởi động chỉ hỗ trợ Windows.")
        return d
    r = run_ps("@(Get-CimInstance Win32_StartupCommand | Select-Object Name,Command,Location,User)"
               " | ConvertTo-Json -Compress") if raw is _UNSET else raw
    for x in as_list(r):
        if isinstance(x, dict):
            d["items"].append({"name": x.get("Name"), "command": x.get("Command"),
                               "location": x.get("Location"), "user": x.get("User")})
    return d


# --------------------------------------------------------------------------- #
# Nhiệt độ
# --------------------------------------------------------------------------- #
def get_temps(raw=_UNSET) -> dict:
    d = {"sensors": [], "notes": []}
    if IS_WINDOWS:
        r = run_ps(r"""
$o=New-Object System.Collections.ArrayList
foreach($ns in 'root/LibreHardwareMonitor','root/OpenHardwareMonitor'){
 Get-CimInstance -Namespace $ns -ClassName Sensor | Where-Object {$_.SensorType -eq 'Temperature'} |
 ForEach-Object { [void]$o.Add([pscustomobject]@{Src='HWMonitor';Name="$($_.Parent) - $($_.Name)";C=[double]$_.Value}) } }
Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation | ForEach-Object {
 [void]$o.Add([pscustomobject]@{Src='ThermalZone';Name=$_.Name;C=[math]::Round($_.Temperature-273.15,1)}) }
Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature | ForEach-Object {
 [void]$o.Add([pscustomobject]@{Src='ACPI';Name=$_.InstanceName;C=[math]::Round($_.CurrentTemperature/10-273.15,1)}) }
Get-CimInstance -Namespace root/Microsoft/Windows/Storage -ClassName MSFT_PhysicalDisk | ForEach-Object {
 $c = Get-CimAssociatedInstance -InputObject $_ -Association MSFT_PhysicalDiskToStorageReliabilityCounter -ResultClassName MSFT_StorageReliabilityCounter;
 if($c.Temperature){ [void]$o.Add([pscustomobject]@{Src='Disk';Name=$_.FriendlyName;C=[double]$c.Temperature}) } }
ConvertTo-Json -InputObject @($o) -Compress
""", timeout=40) if raw is _UNSET else raw
        items = [x for x in as_list(r) if isinstance(x, dict) and x.get("C") is not None]
        has_tz = any(x["Src"] == "ThermalZone" for x in items)
        label = {"HWMonitor": "Cảm biến phần cứng", "ThermalZone": "Vùng nhiệt (mainboard/CPU)",
                 "ACPI": "ACPI", "Disk": "Ổ đĩa"}
        for x in items:
            if x["Src"] == "ACPI" and has_tz:
                continue  # trùng dữ liệu với ThermalZone
            c = float(x["C"])
            if 5 < c < 125:
                d["sensors"].append({"source": label.get(x["Src"], x["Src"]),
                                     "name": str(x.get("Name") or "").replace("\\_TZ.", ""),
                                     "celsius": c})
        if not any(s["source"] == "Cảm biến phần cứng" for s in d["sensors"]):
            d["notes"].append(
                "Windows không cung cấp sẵn nhiệt độ từng nhân CPU/GPU. Để xem chính xác, hãy mở "
                "LibreHardwareMonitor (miễn phí) rồi bấm 'Quét lại', app sẽ tự đọc cảm biến từ đó.")
        if not is_admin():
            d["notes"].append("Chạy với quyền Admin để đọc thêm cảm biến (ACPI, nhiệt độ ổ đĩa).")
    else:
        try:
            for chip, entries in (psutil.sensors_temperatures() or {}).items():
                for e in entries:
                    if e.current and 5 < e.current < 125:
                        d["sensors"].append({"source": chip, "name": e.label or chip,
                                             "celsius": e.current})
        except AttributeError:
            pass
    if not d["sensors"]:
        d["notes"].insert(0, "Không đọc được cảm biến nhiệt độ nào trên máy này.")
    return d


# --------------------------------------------------------------------------- #
# Tổng hợp (gom 1 phiên PowerShell duy nhất trên Windows để chạy mượt)
# --------------------------------------------------------------------------- #
COLLECTORS = {
    "system": ("Thông tin hệ thống", get_system),
    "cpu": ("CPU & RAM", get_cpu_ram),
    "license": ("Bản quyền Windows", get_license),
    "battery": ("Pin & nguồn", get_battery),
    "disks": ("Ổ đĩa", get_disks),
    "processes": ("Tiến trình", get_processes),
    "startup": ("Ứng dụng khởi động", get_startup),
    "temps": ("Nhiệt độ", get_temps),
}

_BATCH_PS_KEYS = ("system", "disks", "battery", "startup", "temps", "license")


def _stream_windows_batch(has_battery: bool, on_section, timeout: int = 60):
    """Chạy 1 PowerShell duy nhất lấy toàn bộ WMI/CIM, đẩy từng dòng JSON về ngay khi xong."""
    bat_block = (
        "function One($c,$p){ Get-CimInstance -Namespace root/wmi -ClassName $c | Select-Object -First 1 -Property $p }\n"
        "Emit 'battery' @{\n"
        "  Plan=$plan\n"
        "  S=One 'BatteryStaticData' @('DesignedCapacity','ManufactureName','DeviceName','Chemistry')\n"
        "  F=One 'BatteryFullChargedCapacity' @('FullChargedCapacity')\n"
        "  T=One 'BatteryStatus' @('Voltage','ChargeRate','DischargeRate','PowerOnline','Charging')\n"
        "  C=One 'BatteryCycleCount' @('CycleCount')\n"
        "}\n"
        if has_battery else "Emit 'battery' @{ Plan=$plan }\n"
    )
    script = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8\n"
        "$ErrorActionPreference='SilentlyContinue'\n"
        "function Emit($k,$v){ [Console]::Out.WriteLine(([pscustomobject]@{k=$k;v=$v} | ConvertTo-Json -Depth 4 -Compress)) }\n"
        "$os=Get-CimInstance Win32_OperatingSystem; $cs=Get-CimInstance Win32_ComputerSystem; $b=Get-CimInstance Win32_BIOS\n"
        "$g=@(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,AdapterRAM)\n"
        "Emit 'system' @{OS=$os.Caption;Ver=$os.Version;Build=$os.BuildNumber;Maker=$cs.Manufacturer;Model=$cs.Model;BIOS=$b.SMBIOSBIOSVersion;Serial=$b.SerialNumber;GPU=$g}\n"
        "$disks=@(Get-CimInstance -Namespace root/Microsoft/Windows/Storage -ClassName MSFT_PhysicalDisk | ForEach-Object {\n"
        "  $c=Get-CimAssociatedInstance -InputObject $_ -Association MSFT_PhysicalDiskToStorageReliabilityCounter -ResultClassName MSFT_StorageReliabilityCounter\n"
        "  [pscustomobject]@{Name=$_.FriendlyName;Media=$_.MediaType;Bus=$_.BusType;Health=$_.HealthStatus;Size=$_.Size;Temp=$c.Temperature;Wear=$c.Wear;Hours=$c.PowerOnHours}\n"
        "})\n"
        "Emit 'disks' $disks\n"
        "$plan=(powercfg /getactivescheme | Out-String)\n"
        + bat_block +
        "Emit 'startup' @(Get-CimInstance Win32_StartupCommand | Select-Object Name,Command,Location,User)\n"
        "$o=New-Object System.Collections.ArrayList\n"
        "foreach($ns in 'root/LibreHardwareMonitor','root/OpenHardwareMonitor'){\n"
        "  Get-CimInstance -Namespace $ns -ClassName Sensor | Where-Object {$_.SensorType -eq 'Temperature'} |\n"
        "  ForEach-Object { [void]$o.Add([pscustomobject]@{Src='HWMonitor';Name=\"$($_.Parent) - $($_.Name)\";C=[double]$_.Value}) }\n"
        "}\n"
        "Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation | ForEach-Object {\n"
        "  [void]$o.Add([pscustomobject]@{Src='ThermalZone';Name=$_.Name;C=[math]::Round($_.Temperature-273.15,1)})\n"
        "}\n"
        "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature | ForEach-Object {\n"
        "  [void]$o.Add([pscustomobject]@{Src='ACPI';Name=$_.InstanceName;C=[math]::Round($_.CurrentTemperature/10-273.15,1)})\n"
        "}\n"
        "foreach($dk in $disks){ if($dk.Temp){ [void]$o.Add([pscustomobject]@{Src='Disk';Name=$dk.Name;C=[double]$dk.Temp}) } }\n"
        "Emit 'temps' @($o)\n"
        f"$p=@(Get-CimInstance SoftwareLicensingProduct -Filter \"ApplicationID='{WIN_APP_ID}' AND PartialProductKey IS NOT NULL\" | Select-Object Name,Description,LicenseStatus,PartialProductKey,GracePeriodRemaining,ProductKeyChannel)\n"
        "$oa=(Get-CimInstance SoftwareLicensingService).OA3xOriginalProductKey\n"
        "Emit 'license' @{P=$p;OEM=[bool]$oa}\n"
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW,
        )
    except OSError:
        return
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and "k" in msg:
                on_section(msg["k"], msg.get("v"))
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    finally:
        timer.cancel()


def collect_all(progress=None) -> dict:
    """Thu thập toàn bộ thông tin máy. progress(done, total, label) gọi khi xong từng mục."""
    data: dict = {}
    total = len(COLLECTORS)
    done = 0
    lock = threading.Lock()

    def finish(key: str, value: dict):
        nonlocal done
        with lock:
            if key in data:
                return
            data[key] = value
            done += 1
            cur = done
        if progress:
            progress(cur, total, COLLECTORS[key][0])

    # Đo CPU trước khi bật PowerShell để không bị đo nhầm "CPU tải cao"
    try:
        finish("cpu", get_cpu_ram())
    except Exception as e:  # noqa: BLE001
        finish("cpu", {"error": str(e), "notes": [f"Lỗi khi đọc CPU & RAM: {e}"]})

    if IS_WINDOWS:
        has_bat = psutil.sensors_battery() is not None
        parsers = {
            "system": get_system, "disks": get_disks, "battery": get_battery,
            "startup": get_startup, "temps": get_temps, "license": get_license,
        }

        def run_procs():
            try:
                finish("processes", get_processes())
            except Exception as e:  # noqa: BLE001
                finish("processes", {"error": str(e), "notes": [f"Lỗi khi đọc Tiến trình: {e}"]})

        def on_section(key: str, val):
            fn = parsers.get(key)
            if not fn:
                return
            try:
                finish(key, fn(raw=val))
            except Exception as e:  # noqa: BLE001
                finish(key, {"error": str(e), "notes": [f"Lỗi khi đọc {COLLECTORS[key][0]}: {e}"]})

        t_proc = threading.Thread(target=run_procs, daemon=True)
        t_proc.start()
        _stream_windows_batch(has_bat, on_section)
        t_proc.join(timeout=15)

        # Phòng trường hợp PowerShell lỗi/timeout sớm -> điền dữ liệu an toàn cho mục thiếu
        for key in _BATCH_PS_KEYS:
            if key not in data:
                try:
                    finish(key, parsers[key](raw=None))
                except Exception as e:  # noqa: BLE001
                    finish(key, {"error": str(e), "notes": [f"Lỗi khi đọc {COLLECTORS[key][0]}: {e}"]})
    else:
        rest = {k: v for k, v in COLLECTORS.items() if k != "cpu"}
        with ThreadPoolExecutor(max_workers=len(rest)) as ex:
            futures = {ex.submit(fn): (key, label) for key, (label, fn) in rest.items()}
            for fut in as_completed(futures):
                key, label = futures[fut]
                try:
                    finish(key, fut.result())
                except Exception as e:  # noqa: BLE001
                    finish(key, {"error": str(e), "notes": [f"Lỗi khi đọc {label}: {e}"]})

    data["scanned_at"] = datetime.datetime.now().strftime("%H:%M:%S %d/%m/%Y")
    data["admin"] = is_admin()
    return data


def evaluate(data: dict) -> tuple[int, list[tuple[str, str]]]:
    """Chấm điểm sức khỏe 0-100 và trả về danh sách (mức độ, lời nhắn)."""
    score, msgs = 100, []

    def add(level, text, penalty):
        nonlocal score
        score -= penalty
        msgs.append((level, text))

    lic = data.get("license", {})
    if lic.get("activated") is False:
        add("bad", "Windows chưa được kích hoạt bản quyền.", 15)
    elif any(i.get("is_kms") for i in lic.get("items", [])):
        add("warn", "Windows kích hoạt qua KMS, kiểm tra lại nếu đây là máy cá nhân.", 3)

    cpu = data.get("cpu", {})
    if cpu.get("usage_total", 0) >= 85:
        add("warn", f"CPU đang tải rất cao ({cpu['usage_total']:.0f}%).", 8)
    rp = cpu.get("ram_percent", 0)
    if rp >= 90:
        add("bad", f"RAM gần đầy ({rp:.0f}%), máy dễ bị chậm/lag.", 10)
    elif rp >= 80:
        add("warn", f"RAM đang dùng nhiều ({rp:.0f}%).", 5)

    for p in data.get("disks", {}).get("partitions", []):
        if p["percent"] >= 95:
            add("bad", f"Ổ {p['mount']} gần đầy ({p['percent']:.0f}%), còn {fmt_bytes(p['free'])}.", 10)
        elif p["percent"] >= 85:
            add("warn", f"Ổ {p['mount']} sắp đầy ({p['percent']:.0f}%).", 4)
    for p in data.get("disks", {}).get("physical", []):
        if p["health"] not in ("Healthy", "Không rõ", "Unknown"):
            add("bad", f"Ổ cứng {p['name']} báo tình trạng: {p['health']}. Nên sao lưu dữ liệu ngay!", 25)
        if isinstance(p.get("wear"), (int, float)) and p["wear"] >= 80:
            add("warn", f"SSD {p['name']} đã hao mòn {p['wear']}%.", 8)

    bat = data.get("battery", {})
    h = bat.get("health")
    if h is not None:
        if h < 50:
            add("bad", f"Pin đã chai nặng (còn {h:.0f}% dung lượng gốc), nên thay pin.", 12)
        elif h < 75:
            add("warn", f"Pin đã chai (còn {h:.0f}% dung lượng gốc).", 6)

    temps = [s["celsius"] for s in data.get("temps", {}).get("sensors", [])]
    if temps:
        t = max(temps)
        if t >= 90:
            add("bad", f"Nhiệt độ rất cao ({t:.0f}°C), kiểm tra quạt / vệ sinh máy.", 15)
        elif t >= 80:
            add("warn", f"Nhiệt độ hơi cao ({t:.0f}°C).", 6)

    up = data.get("system", {}).get("uptime_s", 0)
    if up > 7 * 86400:
        add("warn", f"Máy đã chạy liên tục {fmt_duration(up)}, nên khởi động lại.", 3)

    n_start = len(data.get("startup", {}).get("items", []))
    if n_start > 15:
        add("warn", f"Có {n_start} ứng dụng tự chạy khi khởi động, có thể làm máy khởi động chậm.", 3)

    if not msgs:
        msgs.append(("ok", "Không phát hiện vấn đề nào. Máy đang khỏe!"))
    return max(0, min(100, score)), msgs


def build_report(data: dict) -> str:
    score, msgs = evaluate(data)
    s, c = data.get("system", {}), data.get("cpu", {})
    L = ["=" * 60, "  PC DOCTOR TH² - BÁO CÁO KHÁM TỔNG QUÁT MÁY TÍNH",
         f"  Thời gian: {data.get('scanned_at')}", "=" * 60, "",
         f"ĐIỂM SỨC KHỎE: {score}/100"]
    L += [f"  [{lv.upper()}] {t}" for lv, t in msgs]
    L += ["", "--- HỆ THỐNG ---", f"Tên máy: {s.get('hostname')}", f"HĐH: {s.get('os')} {s.get('version')}",
          f"Hãng/Model: {s.get('maker')} {s.get('model')}", f"BIOS: {s.get('bios')}",
          f"Bật máy lúc: {s.get('boot_time')} (đã chạy {fmt_duration(s.get('uptime_s'))})"]
    for g in s.get("gpus", []):
        L.append(f"GPU: {g['name']} (driver {g['driver']})")
    L += ["", "--- CPU & RAM ---", f"CPU: {c.get('name')} - {c.get('physical')} nhân / {c.get('logical')} luồng",
          f"Tải CPU: {c.get('usage_total', 0):.0f}%",
          f"RAM: {fmt_bytes(c.get('ram_used'))} / {fmt_bytes(c.get('ram_total'))} ({c.get('ram_percent')}%)"]
    lic = data.get("license", {})
    L += ["", "--- BẢN QUYỀN WINDOWS ---"]
    for i in lic.get("items", []):
        L.append(f"{i['name']}: {i['status_text']} | Kênh: {i['channel']} | Key: *****-{i['key_tail']}")
    L += [f"* {n}" for n in lic.get("notes", [])]
    b = data.get("battery", {})
    L += ["", "--- PIN & NGUỒN ---"]
    if b.get("present"):
        L.append(f"Pin: {b.get('percent')}% - {'đang cắm sạc' if b.get('plugged') else 'dùng pin'}")
        if b.get("health") is not None:
            L.append(f"Độ chai: còn {b['health']:.0f}% ({b['full_mwh']} / {b['design_mwh']} mWh)")
        if b.get("cycle"):
            L.append(f"Số lần sạc: {b['cycle']}")
    else:
        L.append("Không có pin (máy bàn)")
    L.append(f"Chế độ nguồn: {b.get('power_plan') or '—'}")
    L += ["", "--- Ổ ĐĨA ---"]
    for p in data.get("disks", {}).get("partitions", []):
        L.append(f"{p['mount']} ({p['fstype']}): {fmt_bytes(p['used'])} / {fmt_bytes(p['total'])} ({p['percent']}%)")
    for p in data.get("disks", {}).get("physical", []):
        L.append(f"{p['name']} [{p['media']}/{p['bus']}] {fmt_bytes(p['size'])} - {p['health']}")
    L += ["", "--- NHIỆT ĐỘ ---"]
    for t in data.get("temps", {}).get("sensors", []):
        L.append(f"{t['source']} - {t['name']}: {t['celsius']:.0f}°C")
    L += ["", "--- TOP 10 ỨNG DỤNG DÙNG NHIỀU RAM ---"]
    for g in data.get("processes", {}).get("groups", [])[:10]:
        L.append(f"{g['name']} (x{g['count']}): {fmt_bytes(g['mem'])}, CPU {g['cpu']:.1f}%")
    L += ["", "--- ỨNG DỤNG KHỞI ĐỘNG CÙNG MÁY ---"]
    L += [f"{i['name']}  ->  {i['command']}" for i in data.get("startup", {}).get("items", [])]
    return "\n".join(L)


if __name__ == "__main__":
    print(build_report(collect_all(lambda i, n, l: print(f"[{i}/{n}] {l}"))))
