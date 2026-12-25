"""
PC Doctor - Khám tổng quát máy tính.
Giao diện viết bằng customtkinter. Chạy: python main.py
"""
from __future__ import annotations

import ctypes
import datetime
import os
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
import psutil

import collectors as C

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

GREEN, ORANGE, RED = "#2fb35a", "#e3a008", "#e5484d"
MUTED, CARD, ACCENT = "#9aa0a6", "#232428", "#3b82f6"
LEVEL_COLOR = {"ok": GREEN, "warn": ORANGE, "bad": RED}
LEVEL_ICON = {"ok": "✔", "warn": "⚠", "bad": "✖"}


def frac_color(frac: float, warn=0.75, bad=0.9) -> str:
    return RED if frac >= bad else ORANGE if frac >= warn else GREEN


def open_target(target: str):
    try:
        if C.IS_WINDOWS:
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            webbrowser.open(target)
    except OSError as e:
        messagebox.showerror("Lỗi", f"Không mở được {target}\n{e}")


class App(ctk.CTk):
    PAGES = [
        ("overview", "🩺  Tổng quan"),
        ("cpu", "🧠  CPU & RAM"),
        ("battery", "🔋  Pin & Nguồn"),
        ("disk", "💾  Ổ đĩa"),
        ("proc", "⚙  Ứng dụng chạy ngầm"),
        ("startup", "🚀  Khởi động cùng máy"),
        ("temp", "🌡  Nhiệt độ"),
        ("license", "🪪  Bản quyền Windows"),
    ]

    def __init__(self):
        super().__init__()
        self.title("PC Doctor – Khám tổng quát máy tính")
        self.geometry("1180x740")
        self.minsize(980, 620)
        self.data: dict = {}
        self.current = "overview"
        self.live: dict = {}
        self.page = None
        self.scanning = False
        self.proc_mode = "Theo ứng dụng"
        self.proc_sort = ("mem", True)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._style_tree()
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=0, column=1, sticky="nsew", padx=18, pady=18)

        self.scan()
        self.after(1500, self._tick)

    # ------------------------------------------------------------------ UI cơ bản
    def _style_tree(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("Treeview", background="#1b1c1f", foreground="#e8e8e8",
                     fieldbackground="#1b1c1f", rowheight=28, borderwidth=0, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background="#2c2d31", foreground="#ffffff",
                     relief="flat", font=("Segoe UI", 10, "bold"))
        st.map("Treeview", background=[("selected", "#1f5fbf")])
        st.map("Treeview.Heading", background=[("active", "#3a3b40")])

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=240, corner_radius=0, fg_color="#18191c")
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)
        ctk.CTkLabel(sb, text="🩺 PC Doctor", font=ctk.CTkFont(size=22, weight="bold")).pack(
            anchor="w", padx=20, pady=(22, 0))
        ctk.CTkLabel(sb, text="Khám tổng quát máy tính", text_color=MUTED).pack(anchor="w", padx=20)

        self.nav = {}
        navf = ctk.CTkFrame(sb, fg_color="transparent")
        navf.pack(fill="x", padx=10, pady=18)
        for key, label in self.PAGES:
            b = ctk.CTkButton(navf, text=label, anchor="w", height=38, corner_radius=8,
                              fg_color="transparent", hover_color="#2a2b30",
                              font=ctk.CTkFont(size=14), command=lambda k=key: self.show(k))
            b.pack(fill="x", pady=2)
            self.nav[key] = b

        bottom = ctk.CTkFrame(sb, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=14, pady=16)
        admin = C.is_admin()
        ctk.CTkLabel(bottom, text=("🛡 Đang chạy quyền Admin" if admin else "👤 Quyền người dùng thường"),
                     text_color=GREEN if admin else MUTED).pack(anchor="w", pady=(0, 6))
        if C.IS_WINDOWS and not admin:
            ctk.CTkButton(bottom, text="Chạy lại với quyền Admin", fg_color="#6d4aff",
                          hover_color="#5a3be0", command=self.relaunch_admin).pack(fill="x", pady=3)
        self.btn_scan = ctk.CTkButton(bottom, text="🔄  Quét lại", command=self.scan)
        self.btn_scan.pack(fill="x", pady=3)
        self.btn_export = ctk.CTkButton(bottom, text="📄  Xuất báo cáo", fg_color="#2c2d31",
                                        hover_color="#3a3b40", command=self.export)
        self.btn_export.pack(fill="x", pady=3)

    def _new_page(self, title: str, subtitle: str = "", scroll: bool = True):
        if self.page is not None:
            self.page.destroy()
        self.live = {}
        wrap = ctk.CTkFrame(self.content, fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        self.page = wrap
        head = ctk.CTkFrame(wrap, fg_color="transparent")
        head.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(head, text=title, font=ctk.CTkFont(size=24, weight="bold")).pack(side="left")
        if self.data.get("scanned_at"):
            ctk.CTkLabel(head, text=f"Quét lúc {self.data['scanned_at']}", text_color=MUTED).pack(side="right")
        if subtitle:
            ctk.CTkLabel(wrap, text=subtitle, text_color=MUTED, anchor="w", justify="left",
                         wraplength=850).pack(fill="x", pady=(0, 10))
        if scroll:
            body = ctk.CTkScrollableFrame(wrap, fg_color="transparent")
        else:
            body = ctk.CTkFrame(wrap, fg_color="transparent")
        body.pack(fill="both", expand=True)
        return body

    def card(self, parent, title=None, side=None):
        f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        if side:
            f.pack(side=side, fill="both", expand=True, padx=(0, 12) if side == "left" else 0, pady=(0, 12))
        else:
            f.pack(fill="x", pady=(0, 12), padx=(0, 6))
        if title:
            ctk.CTkLabel(f, text=title, font=ctk.CTkFont(size=15, weight="bold")).pack(
                anchor="w", padx=16, pady=(12, 6))
        body = ctk.CTkFrame(f, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        return body

    def kv(self, parent, key, value, color=None):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(row, text=key, text_color=MUTED, width=190, anchor="w").pack(side="left")
        txt = "—" if value in (None, "", []) else str(value)
        lbl = ctk.CTkLabel(row, text=txt, anchor="w", justify="left", wraplength=620,
                           **({"text_color": color} if color else {}))
        lbl.pack(side="left", fill="x")
        return lbl

    def bar(self, parent, label, frac, text, color=None, label_w=150):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=label, width=label_w, anchor="w").pack(side="left")
        t = ctk.CTkLabel(row, text=text, width=200, anchor="e")
        t.pack(side="right")
        pb = ctk.CTkProgressBar(row, height=14, corner_radius=7)
        pb.pack(side="left", fill="x", expand=True, padx=10)
        frac = max(0.0, min(1.0, frac))
        pb.set(frac)
        pb.configure(progress_color=color or frac_color(frac))
        return pb, t

    def notes(self, parent, notes):
        for n in notes or []:
            ctk.CTkLabel(parent, text=f"ℹ  {n}", text_color=MUTED, anchor="w", justify="left",
                         wraplength=820).pack(fill="x", pady=2)

    def tree(self, parent, columns, height=12):
        """columns: list of (id, heading, width, anchor)."""
        f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        f.pack(fill="both", expand=True, pady=(0, 12))
        tv = ttk.Treeview(f, columns=[c[0] for c in columns], show="headings", height=height)
        for cid, head, w, anchor in columns:
            tv.heading(cid, text=head)
            tv.column(cid, width=w, anchor=anchor, stretch=cid == columns[1][0] or w > 300)
        sb = ctk.CTkScrollbar(f, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        sb.pack(side="right", fill="y", padx=4, pady=10)
        return tv

    def buttons(self, parent, items):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, 12))
        for text, cmd in items:
            ctk.CTkButton(row, text=text, command=cmd, fg_color="#2c2d31",
                          hover_color="#3a3b40").pack(side="left", padx=(0, 8))
        return row

    # ------------------------------------------------------------------ Quét
    def scan(self):
        if self.scanning:
            return
        self.scanning = True
        self.btn_scan.configure(state="disabled")
        self.btn_export.configure(state="disabled")
        body = self._new_page("Đang khám máy...", scroll=False)
        box = ctk.CTkFrame(body, fg_color=CARD, corner_radius=12)
        box.pack(fill="x", pady=40, padx=80)
        ctk.CTkLabel(box, text="🩺", font=ctk.CTkFont(size=56)).pack(pady=(24, 4))
        status = ctk.CTkLabel(box, text="Đang thu thập thông tin phần cứng...", font=ctk.CTkFont(size=15))
        status.pack(pady=6)
        pb = ctk.CTkProgressBar(box, width=420)
        pb.pack(pady=(6, 28))
        pb.set(0)

        def progress(i, n, label):
            def ui():
                if status.winfo_exists():
                    status.configure(text=f"Đã xong: {label}  ({i}/{n})")
                    pb.set(i / n)
            self.after(0, ui)

        def worker():
            data = C.collect_all(progress)
            self.after(0, lambda: self._scan_done(data))

        threading.Thread(target=worker, daemon=True).start()

    def _scan_done(self, data):
        self.data = data
        self.scanning = False
        self.btn_scan.configure(state="normal")
        self.btn_export.configure(state="normal")
        self.show(self.current)

    def show(self, key):
        if self.scanning:
            return
        self.current = key
        for k, b in self.nav.items():
            b.configure(fg_color=ACCENT if k == key else "transparent")
        getattr(self, f"page_{key}")()

    # ------------------------------------------------------------------ Cập nhật trực tiếp
    def _tick(self):
        try:
            if self.live:
                cores = psutil.cpu_percent(percpu=True)
                total = sum(cores) / len(cores) if cores else 0
                vm = psutil.virtual_memory()
                self._set_bar("cpu_total", total / 100, f"{total:.0f}%")
                self._set_bar("ram", vm.percent / 100,
                              f"{C.fmt_bytes(vm.total - vm.available)} / {C.fmt_bytes(vm.total)}")
                for i, v in enumerate(cores):
                    self._set_bar(f"core{i}", v / 100, f"{v:.0f}%")
                b = psutil.sensors_battery()
                if b is not None:
                    self._set_bar("bat", b.percent / 100, f"{b.percent:.0f}%",
                                  color=RED if b.percent < 20 else GREEN)
        except Exception:
            pass
        self.after(1500, self._tick)

    def _set_bar(self, key, frac, text, color=None):
        w = self.live.get(key)
        if not w or not w[0].winfo_exists():
            return
        frac = max(0.0, min(1.0, frac))
        w[0].set(frac)
        w[0].configure(progress_color=color or frac_color(frac))
        w[1].configure(text=text)

    # ------------------------------------------------------------------ Trang: Tổng quan
    def page_overview(self):
        d = self.data
        body = self._new_page("Tổng quan sức khỏe máy")
        score, msgs = C.evaluate(d)
        top = ctk.CTkFrame(body, fg_color="transparent")
        top.pack(fill="x")

        sc = ctk.CTkFrame(top, fg_color=CARD, corner_radius=12, width=260)
        sc.pack(side="left", fill="y", padx=(0, 12), pady=(0, 12))
        sc.pack_propagate(False)
        col = GREEN if score >= 80 else ORANGE if score >= 55 else RED
        verdict = "Khỏe mạnh" if score >= 80 else "Cần chú ý" if score >= 55 else "Có vấn đề"
        ctk.CTkLabel(sc, text="ĐIỂM SỨC KHỎE", text_color=MUTED).pack(pady=(20, 0))
        ctk.CTkLabel(sc, text=str(score), font=ctk.CTkFont(size=72, weight="bold"),
                     text_color=col).pack()
        ctk.CTkLabel(sc, text=f"/100 • {verdict}", font=ctk.CTkFont(size=15), text_color=col).pack(pady=(0, 20))

        wc = self.card(top, "Kết luận của bác sĩ", side="right")
        for lv, txt in msgs:
            ctk.CTkLabel(wc, text=f"{LEVEL_ICON[lv]}  {txt}", text_color=LEVEL_COLOR[lv], anchor="w",
                         justify="left", wraplength=560).pack(fill="x", pady=3)

        live = self.card(body, "Đang hoạt động (cập nhật trực tiếp)")
        cpu = d.get("cpu", {})
        self.live["cpu_total"] = self.bar(live, "CPU", cpu.get("usage_total", 0) / 100,
                                          f"{cpu.get('usage_total', 0):.0f}%")
        self.live["ram"] = self.bar(live, "RAM", cpu.get("ram_percent", 0) / 100,
                                    f"{C.fmt_bytes(cpu.get('ram_used'))} / {C.fmt_bytes(cpu.get('ram_total'))}")
        bat = d.get("battery", {})
        if bat.get("present"):
            self.live["bat"] = self.bar(live, "Pin", (bat.get("percent") or 0) / 100,
                                        f"{bat.get('percent', 0):.0f}%", color=GREEN)
        for p in d.get("disks", {}).get("partitions", [])[:4]:
            self.bar(live, f"Ổ {p['mount']}", p["percent"] / 100,
                     f"trống {C.fmt_bytes(p['free'])}", )

        s = d.get("system", {})
        info = self.card(body, "Thông tin máy")
        self.kv(info, "Tên máy", s.get("hostname"))
        self.kv(info, "Hệ điều hành", f"{s.get('os')}  {s.get('version') or ''}")
        if s.get("maker"):
            self.kv(info, "Hãng / Model", f"{s.get('maker')}  {s.get('model') or ''}")
        self.kv(info, "CPU", f"{cpu.get('name')}  ({cpu.get('physical')} nhân / {cpu.get('logical')} luồng)")
        self.kv(info, "RAM", C.fmt_bytes(cpu.get("ram_total")))
        for g in s.get("gpus", []):
            self.kv(info, "Card đồ họa", g.get("name"))
        lic = d.get("license", {})
        if lic.get("activated") is not None:
            self.kv(info, "Bản quyền Windows", "Đã kích hoạt ✔" if lic["activated"] else "Chưa kích hoạt ✖",
                    GREEN if lic["activated"] else RED)
        self.kv(info, "Bật máy lúc", f"{s.get('boot_time')}  (đã chạy {C.fmt_duration(s.get('uptime_s'))})")
        self.kv(info, "Ứng dụng đang chạy", f"{d.get('processes', {}).get('count', 0)} tiến trình")

        top5 = self.card(body, "Top 5 ứng dụng ngốn RAM")
        groups = d.get("processes", {}).get("groups", [])[:5]
        biggest = (groups[0]["mem"] if groups else 0) or 1
        for g in groups:
            self.bar(top5, g["name"][:22], g["mem"] / biggest,
                     f"{C.fmt_bytes(g['mem'])} • {g['count']} tiến trình", color=ACCENT, label_w=190)

    # ------------------------------------------------------------------ Trang: CPU & RAM
    def page_cpu(self):
        c = self.data.get("cpu", {})
        body = self._new_page("CPU & RAM")
        info = self.card(body, "Bộ xử lý")
        self.kv(info, "Tên CPU", c.get("name"))
        self.kv(info, "Số nhân / luồng", f"{c.get('physical')} nhân / {c.get('logical')} luồng")
        if c.get("freq_current"):
            f = f"{c['freq_current'] / 1000:.2f} GHz"
            if c.get("freq_max"):
                f += f"  (tối đa {c['freq_max'] / 1000:.2f} GHz)"
            self.kv(info, "Xung nhịp", f)
        self.live["cpu_total"] = self.bar(info, "Tải tổng", c.get("usage_total", 0) / 100,
                                          f"{c.get('usage_total', 0):.0f}%")

        cores = self.card(body, "Tải từng luồng CPU (trực tiếp)")
        grid = ctk.CTkFrame(cores, fg_color="transparent")
        grid.pack(fill="x")
        per = c.get("usage_per_core", [])
        ncol = 2 if len(per) > 4 else 1
        for i, v in enumerate(per):
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=i // ncol, column=i % ncol, sticky="ew", padx=(0, 16))
            grid.grid_columnconfigure(i % ncol, weight=1)
            self.live[f"core{i}"] = self.bar(cell, f"Luồng {i + 1}", v / 100, f"{v:.0f}%", label_w=70)

        ram = self.card(body, "Bộ nhớ RAM")
        self.live["ram"] = self.bar(ram, "RAM đang dùng", c.get("ram_percent", 0) / 100,
                                    f"{C.fmt_bytes(c.get('ram_used'))} / {C.fmt_bytes(c.get('ram_total'))}")
        self.kv(ram, "Còn trống", C.fmt_bytes(c.get("ram_available")))
        if c.get("swap_total"):
            self.bar(ram, "Bộ nhớ ảo", c.get("swap_percent", 0) / 100,
                     f"{C.fmt_bytes(c.get('swap_used'))} / {C.fmt_bytes(c.get('swap_total'))}")
        self.notes(ram, ["Nếu RAM thường xuyên trên 85%, hãy tắt bớt ứng dụng (xem mục 'Ứng dụng chạy ngầm') "
                         "hoặc cân nhắc nâng cấp RAM."])

    # ------------------------------------------------------------------ Trang: Pin
    def page_battery(self):
        b = self.data.get("battery", {})
        body = self._new_page("Pin & Nguồn điện")
        if b.get("present"):
            st = self.card(body, "Trạng thái pin")
            self.live["bat"] = self.bar(st, "Mức pin", (b.get("percent") or 0) / 100,
                                        f"{b.get('percent', 0):.0f}%", color=GREEN)
            if b.get("plugged"):
                state = "🔌 Đang cắm sạc" + (" (đang sạc)" if b.get("charge_w") else "")
            else:
                state = "🔋 Đang dùng pin"
            self.kv(st, "Nguồn điện", state)
            if b.get("secsleft"):
                self.kv(st, "Thời gian còn lại", C.fmt_duration(b["secsleft"]))
            if b.get("charge_w"):
                self.kv(st, "Công suất sạc vào pin", f"{b['charge_w']:.1f} W", GREEN)
            if b.get("discharge_w"):
                self.kv(st, "Công suất máy đang tiêu thụ", f"{b['discharge_w']:.1f} W", ORANGE)
            if b.get("voltage_v"):
                self.kv(st, "Điện áp pin", f"{b['voltage_v']:.2f} V")

            hc = self.card(body, "Độ chai pin")
            if b.get("health") is not None:
                h = b["health"]
                self.bar(hc, "Sức khỏe pin", h / 100, f"{h:.0f}%",
                         color=GREEN if h >= 75 else ORANGE if h >= 50 else RED)
                self.kv(hc, "Dung lượng thiết kế", f"{b['design_mwh']:,} mWh")
                self.kv(hc, "Dung lượng sạc đầy", f"{b['full_mwh']:,} mWh")
                self.kv(hc, "Mức độ chai", f"{100 - h:.0f}%")
            self.kv(hc, "Số lần sạc (cycle)", b.get("cycle"))
            self.kv(hc, "Loại pin", b.get("chemistry"))
            self.kv(hc, "Tên / Hãng pin", " • ".join(x for x in (b.get("name"), b.get("maker")) if x) or None)
        else:
            st = self.card(body, "Nguồn điện")
            self.kv(st, "Pin", "Không có (máy bàn hoặc pin bị tháo)")
        pc = self.card(body, "Chế độ nguồn & ghi chú")
        self.kv(pc, "Chế độ nguồn hiện tại", b.get("power_plan"))
        self.notes(pc, b.get("notes"))
        if C.IS_WINDOWS:
            btns = [("⚡  Mở cài đặt nguồn", lambda: open_target("ms-settings:powersleep"))]
            if b.get("present"):
                btns.insert(0, ("📑  Tạo báo cáo pin chi tiết", self.battery_report))
            self.buttons(body, btns)

    def battery_report(self):
        def worker():
            path = C.create_battery_report()
            self.after(0, lambda: open_target(path) if path else
                       messagebox.showerror("Lỗi", "Không tạo được báo cáo pin."))
        threading.Thread(target=worker, daemon=True).start()
        messagebox.showinfo("Đang tạo", "Windows đang tạo báo cáo pin, file sẽ tự mở sau vài giây.\n"
                                        "(Lưu tại Documents\\battery-report.html)")

    # ------------------------------------------------------------------ Trang: Ổ đĩa
    def page_disk(self):
        d = self.data.get("disks", {})
        body = self._new_page("Ổ đĩa & dung lượng")
        pc = self.card(body, "Phân vùng")
        for p in d.get("partitions", []):
            self.bar(pc, f"{p['mount']}  ({p['fstype']})", p["percent"] / 100,
                     f"{C.fmt_bytes(p['used'])} / {C.fmt_bytes(p['total'])}", label_w=170)
            ctk.CTkLabel(pc, text=f"      Còn trống {C.fmt_bytes(p['free'])}  •  đã dùng {p['percent']:.0f}%",
                         text_color=MUTED, anchor="w").pack(fill="x", pady=(0, 6))
        for x in d.get("physical", []):
            hc = self.card(body, f"Ổ cứng vật lý: {x['name']}")
            good = x["health"] == "Healthy"
            self.kv(hc, "Tình trạng", "Tốt ✔" if good else x["health"], GREEN if good else ORANGE)
            self.kv(hc, "Loại / Chuẩn kết nối", f"{x['media']} • {x['bus']}")
            self.kv(hc, "Dung lượng", C.fmt_bytes(x.get("size")))
            if x.get("temp"):
                self.kv(hc, "Nhiệt độ", f"{x['temp']}°C")
            if x.get("wear") is not None:
                self.kv(hc, "Độ hao mòn (SSD)", f"{x['wear']}%")
            if x.get("hours"):
                self.kv(hc, "Số giờ đã chạy", f"{x['hours']:,} giờ")
        self.notes(body, d.get("notes"))
        if C.IS_WINDOWS:
            self.buttons(body, [
                ("🧹  Dọn dẹp ổ đĩa (Disk Cleanup)", lambda: open_target("cleanmgr")),
                ("📂  Cài đặt lưu trữ", lambda: open_target("ms-settings:storagesense")),
            ])

    # ------------------------------------------------------------------ Trang: Tiến trình
    def page_proc(self):
        body = self._new_page("Ứng dụng chạy ngầm",
                              "Bấm vào tiêu đề cột để sắp xếp. Chọn một dòng rồi bấm 'Kết thúc' để tắt ứng dụng.",
                              scroll=False)
        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 10))
        seg = ctk.CTkSegmentedButton(bar, values=["Theo ứng dụng", "Từng tiến trình"],
                                     command=self._proc_mode)
        seg.set(self.proc_mode)
        seg.pack(side="left")
        self.proc_search = ctk.CTkEntry(bar, placeholder_text="🔍 Tìm theo tên...", width=220)
        self.proc_search.pack(side="left", padx=10)
        self.proc_search.bind("<KeyRelease>", lambda e: self._fill_proc())
        ctk.CTkButton(bar, text="⛔ Kết thúc", fg_color=RED, hover_color="#c23a3e", width=110,
                      command=self._kill_selected).pack(side="right")
        ctk.CTkButton(bar, text="🔄 Làm mới", width=110, command=self._refresh_proc).pack(side="right", padx=8)
        self.proc_count = ctk.CTkLabel(bar, text="", text_color=MUTED)
        self.proc_count.pack(side="right", padx=8)

        self.proc_tv = self.tree(body, [("name", "Tên", 300, "w"), ("id", "Số tiến trình", 110, "center"),
                                        ("cpu", "CPU %", 90, "e"), ("mem", "RAM", 110, "e"),
                                        ("user", "Người dùng", 140, "w")], height=18)
        for col in ("name", "id", "cpu", "mem", "user"):
            self.proc_tv.heading(col, command=lambda c=col: self._sort_proc(c))
        self._fill_proc()

    def _proc_mode(self, mode):
        self.proc_mode = mode
        self._fill_proc()

    def _sort_proc(self, col):
        cur, desc = self.proc_sort
        self.proc_sort = (col, not desc if cur == col else col in ("cpu", "mem", "id"))
        self._fill_proc()

    def _fill_proc(self):
        tv = self.proc_tv
        if not tv.winfo_exists():
            return
        tv.delete(*tv.get_children())
        p = self.data.get("processes", {})
        grouped = self.proc_mode == "Theo ứng dụng"
        tv.heading("id", text="Số tiến trình" if grouped else "PID")
        rows = p.get("groups", []) if grouped else p.get("list", [])
        q = self.proc_search.get().strip().lower() if self.proc_search.winfo_exists() else ""
        if q:
            rows = [r for r in rows if q in r["name"].lower()]
        col, desc = self.proc_sort
        key = {"name": lambda r: r["name"].lower(), "cpu": lambda r: r["cpu"], "mem": lambda r: r["mem"],
               "user": lambda r: r["user"].lower(),
               "id": (lambda r: r["count"]) if grouped else (lambda r: r["pid"])}[col]
        for r in sorted(rows, key=key, reverse=desc):
            iid = f"g:{r['name']}" if grouped else f"p:{r['pid']}"
            tv.insert("", "end", iid=iid, values=(
                r["name"], r["count"] if grouped else r["pid"], f"{r['cpu']:.1f}",
                C.fmt_bytes(r["mem"]), r["user"]))
        self.proc_count.configure(text=f"{len(rows)} mục • {p.get('count', 0)} tiến trình")

    def _refresh_proc(self):
        self.proc_count.configure(text="Đang làm mới...")

        def worker():
            data = C.get_processes()

            def ui():
                self.data["processes"] = data
                if self.current == "proc":
                    self._fill_proc()
            self.after(0, ui)
        threading.Thread(target=worker, daemon=True).start()

    def _kill_selected(self):
        sel = self.proc_tv.selection()
        if not sel:
            messagebox.showinfo("Chưa chọn", "Hãy chọn một ứng dụng trong danh sách trước.")
            return
        p = self.data.get("processes", {})
        pids, names = [], set()
        for iid in sel:
            kind, val = iid.split(":", 1)
            if kind == "g":
                g = next((g for g in p.get("groups", []) if g["name"] == val), None)
                if g:
                    pids += g["pids"]
                    names.add(g["name"])
            else:
                r = next((r for r in p.get("list", []) if str(r["pid"]) == val), None)
                if r:
                    pids.append(r["pid"])
                    names.add(r["name"])
        bad = [n for n in names if n.lower() in C.PROTECTED]
        if bad:
            messagebox.showwarning("Không thể tắt", f"{', '.join(bad)} là tiến trình hệ thống quan trọng. "
                                                    "Tắt nó có thể làm treo hoặc khởi động lại máy.")
            return
        if not messagebox.askyesno("Xác nhận", f"Kết thúc {len(pids)} tiến trình của:\n{', '.join(sorted(names))}?\n\n"
                                               "Dữ liệu chưa lưu trong ứng dụng đó sẽ bị mất."):
            return
        ok, errors = C.kill_pids(pids)
        if errors:
            messagebox.showwarning("Một số tiến trình chưa tắt được", "\n".join(errors[:10]))
        self._refresh_proc()

    # ------------------------------------------------------------------ Trang: Khởi động
    def page_startup(self):
        s = self.data.get("startup", {})
        body = self._new_page("Ứng dụng khởi động cùng máy",
                              "Các ứng dụng này tự chạy mỗi khi bật máy. Càng nhiều thì máy khởi động càng chậm.",
                              scroll=False)
        if C.IS_WINDOWS:
            self.buttons(body, [
                ("⚙  Quản lý trong Cài đặt", lambda: open_target("ms-settings:startupapps")),
                ("📊  Mở Task Manager", lambda: open_target("taskmgr")),
            ])
        tv = self.tree(body, [("name", "Tên", 200, "w"), ("cmd", "Lệnh chạy", 420, "w"),
                              ("loc", "Vị trí", 220, "w"), ("user", "Người dùng", 120, "w")], height=16)
        for i in s.get("items", []):
            tv.insert("", "end", values=(i["name"], i["command"], i["location"], i["user"]))
        self.notes(body, s.get("notes") or [f"Tổng cộng {len(s.get('items', []))} ứng dụng."])

    # ------------------------------------------------------------------ Trang: Nhiệt độ
    def page_temp(self):
        t = self.data.get("temps", {})
        body = self._new_page("Nhiệt độ")
        sensors = t.get("sensors", [])
        if sensors:
            cc = self.card(body, "Cảm biến")
            for s in sorted(sensors, key=lambda s: -s["celsius"]):
                c = s["celsius"]
                self.bar(cc, f"{s['source']}: {s['name']}"[:40], c / 100, f"{c:.0f} °C",
                         color=RED if c >= 85 else ORANGE if c >= 70 else GREEN, label_w=300)
        guide = self.card(body, "Đọc chỉ số thế nào?")
        self.kv(guide, "Dưới 70°C", "Mát, bình thường", GREEN)
        self.kv(guide, "70 – 85°C", "Ấm, chấp nhận được khi chơi game / render", ORANGE)
        self.kv(guide, "Trên 85°C", "Nóng, nên vệ sinh quạt, thay keo tản nhiệt", RED)
        self.notes(body, t.get("notes"))
        self.buttons(body, [("⬇  Tải LibreHardwareMonitor", lambda: webbrowser.open(
            "https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases"))])

    # ------------------------------------------------------------------ Trang: Bản quyền
    def page_license(self):
        lic = self.data.get("license", {})
        body = self._new_page("Bản quyền Windows")
        st = self.card(body)
        act = lic.get("activated")
        if act is True:
            txt, col = "✔  Windows đã được kích hoạt", GREEN
        elif act is False:
            txt, col = "✖  Windows chưa được kích hoạt", RED
        else:
            txt, col = "?  Không xác định được", MUTED
        ctk.CTkLabel(st, text=txt, text_color=col, font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", pady=(12, 4))
        for i in lic.get("items", []):
            c = self.card(body, i["name"])
            self.kv(c, "Trạng thái", i["status_text"], GREEN if i["status_code"] == 1 else ORANGE)
            self.kv(c, "Kiểu bản quyền", i["channel"])
            self.kv(c, "Product key", f"XXXXX-XXXXX-XXXXX-XXXXX-{i['key_tail']}")
            if i.get("grace_days"):
                self.kv(c, "Hết hạn sau", f"{i['grace_days']:.0f} ngày")
            self.kv(c, "Mô tả", i["description"])
        if lic.get("oem_key_in_bios") is not None:
            o = self.card(body, "Key gắn trong BIOS")
            self.kv(o, "Có key OEM", "Có ✔" if lic["oem_key_in_bios"] else "Không")
        self.notes(body, lic.get("notes"))
        if C.IS_WINDOWS:
            self.buttons(body, [("🪪  Mở cài đặt kích hoạt", lambda: open_target("ms-settings:activation"))])

    # ------------------------------------------------------------------ Khác
    def export(self):
        if not self.data:
            return
        name = f"PCDoctor_{self.data.get('system', {}).get('hostname', 'pc')}_" \
               f"{datetime.datetime.now():%Y%m%d_%H%M}.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile=name,
                                            filetypes=[("Text", "*.txt")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(C.build_report(self.data))
        messagebox.showinfo("Đã lưu", f"Đã lưu báo cáo:\n{path}")

    def relaunch_admin(self):
        if getattr(sys, "frozen", False):
            exe, params, cwd = sys.executable, "", os.path.dirname(sys.executable)
        else:
            script = os.path.abspath(sys.argv[0])
            exe, params, cwd = sys.executable, f'"{script}"', os.path.dirname(script)
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, cwd, 1)
        if r > 32:
            self.destroy()


if __name__ == "__main__":
    try:
        App().mainloop()
    except Exception as exc:  # noqa: BLE001
        import traceback
        err = traceback.format_exc()
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("PC Doctor gặp lỗi", f"Không thể khởi chạy PC Doctor:\n\n{exc}\n\n{err}")
        except Exception:
            print(err, file=sys.stderr)
            raise
