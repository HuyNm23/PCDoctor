"""
PC Doctor TH² - Khám tổng quát máy tính.
Giao diện viết bằng customtkinter. Chạy: python main.py hoặc PCDoctor.exe
"""
from __future__ import annotations

import ctypes
import os
import sys


def _auto_elevate() -> bool:
    """Bản .exe: xin quyền Admin ngay trước khi nạp thư viện nặng để mở nhanh hơn.
    Nếu người dùng bấm 'No' thì vẫn chạy bình thường với quyền hiện tại."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    if "--no-elevate" in sys.argv:
        return False
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return False
        r = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, "--no-elevate",
            os.path.dirname(sys.executable), 1,
        )
        return r > 32
    except Exception:
        return False


if __name__ == "__main__" and _auto_elevate():
    sys.exit(0)

import datetime
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
import psutil

import collectors as C


def resource(*parts) -> str:
    """Đường dẫn tới file đi kèm (chạy được cả khi đóng gói .exe bằng PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


ICON_ICO = resource("assets", "logo.ico")
ICON_PNG = resource("assets", "logo.png")

if C.IS_WINDOWS:
    try:  # để taskbar hiện đúng logo TH² thay vì logo Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TH2.PCDoctor")
    except Exception:
        pass

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG, SIDEBAR, CARD = "#1b1c20", "#141518", "#23252a"
TEXT, MUTED, ACCENT = "#f0f2f5", "#9aa0a6", "#3b82f6"
GREEN, ORANGE, RED = "#2fb35a", "#e3a008", "#e5484d"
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
        super().__init__(fg_color=BG)
        self.title("PC Doctor TH² – Khám tổng quát máy tính")
        self._scale = ctk.ScalingTracker.get_window_scaling(self)
        self._font = ("Segoe UI", -self._px(13))
        self._font_sm = ("Segoe UI", -self._px(12))
        self._fit_window()
        self._set_icon()
        self._load_logos()

        self.data: dict = {}
        self.current = "overview"
        self.live: dict = {}
        self.page = None
        self.pages: dict = {}  # cache: key -> (frame, live) để chuyển trang tức thì
        self.scanning = False
        self.proc_mode = "Theo ứng dụng"
        self.proc_sort = ("mem", True)
        self._search_job = None
        self._last_cpu_t = 0.0
        self._last_cpu_cores: list[float] = []

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._style_tree()
        self._build_sidebar()
        self.content = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew", padx=16, pady=14)

        self.scan()
        self.after(1500, self._tick)

    def _px(self, n: float) -> int:
        return max(1, int(round(n * self._scale)))

    def _bg(self, widget) -> str:
        return getattr(widget, "_th2_bg", BG)

    def _fit_window(self):
        """Tự canh kích thước và căn giữa để không bị tràn màn hình laptop (kể cả DPI 125-150%)."""
        s = self._scale or 1.0
        if C.IS_WINDOWS:
            try:
                sw = int(ctypes.windll.user32.GetSystemMetrics(0) / s)
                sh = int(ctypes.windll.user32.GetSystemMetrics(1) / s)
            except Exception:
                sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        else:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(1120, max(860, sw - 80))
        h = min(650, max(540, sh - 80))
        x = max(0, int((sw - w) * s / 2))
        y = max(0, int((sh - h) * s / 2) - 18)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(820, 500)

    def _load_logos(self):
        self._logo_sm = None
        self._logo_lg = None
        if not os.path.exists(ICON_PNG):
            return
        try:
            from PIL import Image
            img = Image.open(ICON_PNG)
            self._logo_sm = ctk.CTkImage(light_image=img, dark_image=img, size=(44, 44))
            self._logo_lg = ctk.CTkImage(light_image=img, dark_image=img, size=(72, 72))
        except Exception:
            pass

    # ------------------------------------------------------------------ UI cơ bản
    def _set_icon(self):
        if not os.path.exists(ICON_ICO):
            return
        try:
            self.iconbitmap(ICON_ICO)
            # customtkinter tự đặt lại icon mặc định sau ~200ms, nên đặt lại lần nữa
            self.after(300, lambda: self.iconbitmap(ICON_ICO))
        except Exception:
            pass

    def _style_tree(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("Treeview", background="#1b1c20", foreground="#e8e8e8",
                     fieldbackground="#1b1c20", rowheight=self._px(24), borderwidth=0,
                     bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, font=self._font)
        st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.configure("Treeview.Heading", background="#2c2e34", foreground="#ffffff",
                     relief="flat", font=("Segoe UI", -self._px(13), "bold"))
        st.map("Treeview", background=[("selected", "#1f5fbf")])
        st.map("Treeview.Heading", background=[("active", "#3a3d45")])

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=232, corner_radius=0, fg_color=SIDEBAR)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.grid_propagate(False)

        head = ctk.CTkFrame(sb, fg_color="transparent")
        head.pack(anchor="w", padx=16, pady=(16, 0))
        if self._logo_sm is not None:
            ctk.CTkLabel(head, text="", image=self._logo_sm).pack(side="left", padx=(0, 10))
        txt = ctk.CTkFrame(head, fg_color="transparent")
        txt.pack(side="left")
        ctk.CTkLabel(txt, text="PC Doctor", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(txt, text="by TH²  •  Khám máy", text_color=MUTED,
                     font=ctk.CTkFont(size=12)).pack(anchor="w")

        self.nav = {}
        navf = ctk.CTkFrame(sb, fg_color="transparent")
        navf.pack(fill="x", padx=10, pady=(12, 6))
        for key, label in self.PAGES:
            b = ctk.CTkButton(navf, text=label, anchor="w", height=34, corner_radius=8,
                              fg_color="transparent", hover_color="#26282e",
                              font=ctk.CTkFont(size=13), command=lambda k=key: self.show(k))
            b.pack(fill="x", pady=1)
            self.nav[key] = b

        bottom = ctk.CTkFrame(sb, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=12, pady=(6, 12))
        admin = C.is_admin()
        ctk.CTkLabel(bottom, text=("🛡 Quyền Admin" if admin else "👤 Quyền thường"),
                     text_color=GREEN if admin else MUTED,
                     font=ctk.CTkFont(size=12)).pack(anchor="w", pady=(0, 4))
        if C.IS_WINDOWS and not admin:
            ctk.CTkButton(bottom, text="🛡 Chạy quyền Admin", height=30, fg_color="#6d4aff",
                          hover_color="#5a3be0", command=self.relaunch_admin).pack(fill="x", pady=2)
        self.btn_scan = ctk.CTkButton(bottom, text="🔄  Quét lại", height=32, command=self.scan)
        self.btn_scan.pack(fill="x", pady=2)
        self.btn_export = ctk.CTkButton(bottom, text="📄  Xuất báo cáo", height=32,
                                        fg_color="#2c2e34", hover_color="#3a3d45", command=self.export)
        self.btn_export.pack(fill="x", pady=2)

    def _new_page(self, title: str, subtitle: str = "", scroll: bool = True):
        self.live = {}
        wrap = ctk.CTkFrame(self.content, fg_color=BG, corner_radius=0)
        self.page = wrap
        head = tk.Frame(wrap, bg=BG, bd=0, highlightthickness=0)
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head, text=title, bg=BG, fg=TEXT,
                 font=("Segoe UI", -self._px(22), "bold")).pack(side="left")
        if self.data.get("scanned_at"):
            tk.Label(head, text=f"Quét lúc {self.data['scanned_at']}", bg=BG, fg=MUTED,
                     font=self._font_sm).pack(side="right", pady=(6, 0))
        if subtitle:
            tk.Label(wrap, text=subtitle, bg=BG, fg=MUTED, font=self._font,
                     anchor="w", justify="left", wraplength=self._px(780)).pack(fill="x", pady=(0, 8))
        if scroll:
            body = ctk.CTkScrollableFrame(wrap, fg_color=BG, corner_radius=0)
        else:
            body = ctk.CTkFrame(wrap, fg_color=BG, corner_radius=0)
        body._th2_bg = BG
        body.pack(fill="both", expand=True)
        return body

    def _clear_pages(self):
        for frame, _ in self.pages.values():
            frame.destroy()
        self.pages.clear()
        if self.page is not None and self.page.winfo_exists():
            self.page.destroy()
        self.page = None
        self.live = {}

    def card(self, parent, title=None, side=None):
        f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        if side:
            f.pack(side=side, fill="both", expand=True, padx=(0, 12) if side == "left" else 0, pady=(0, 10))
        else:
            f.pack(fill="x", pady=(0, 10), padx=(0, 6))
        if title:
            tk.Label(f, text=title, bg=CARD, fg=TEXT,
                     font=("Segoe UI", -self._px(14), "bold"), anchor="w").pack(
                anchor="w", padx=16, pady=(11, 5))
        body = tk.Frame(f, bg=CARD, bd=0, highlightthickness=0)
        body._th2_bg = CARD
        body.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        return body

    def kv(self, parent, key, value, color=None):
        bg = self._bg(parent)
        row = tk.Frame(parent, bg=bg, bd=0, highlightthickness=0)
        row.pack(fill="x", pady=2)
        row.grid_columnconfigure(0, minsize=self._px(185))
        row.grid_columnconfigure(1, weight=1)
        tk.Label(row, text=key, bg=bg, fg=MUTED, font=self._font, anchor="w").grid(
            row=0, column=0, sticky="nw", padx=(0, 8))
        txt = "—" if value in (None, "", []) else str(value)
        lbl = tk.Label(row, text=txt, bg=bg, fg=color or TEXT, font=self._font,
                       anchor="w", justify="left", wraplength=self._px(540))
        lbl.grid(row=0, column=1, sticky="ew")
        return lbl

    def bar(self, parent, label, frac, text, color=None, label_w=145, val_w=185):
        bg = self._bg(parent)
        row = tk.Frame(parent, bg=bg, bd=0, highlightthickness=0)
        row.pack(fill="x", pady=3)
        row.grid_columnconfigure(0, minsize=self._px(label_w))
        row.grid_columnconfigure(1, weight=1)
        row.grid_columnconfigure(2, minsize=self._px(val_w))
        tk.Label(row, text=label, bg=bg, fg=TEXT, font=self._font, anchor="w").grid(
            row=0, column=0, sticky="w")
        pb = ctk.CTkProgressBar(row, height=13, corner_radius=7, bg_color=bg, fg_color="#343740")
        pb.grid(row=0, column=1, sticky="ew", padx=10)
        t = tk.Label(row, text=text, bg=bg, fg=TEXT, font=self._font, anchor="e")
        t.grid(row=0, column=2, sticky="e")
        frac = round(max(0.0, min(1.0, frac)), 2)
        color = color or frac_color(frac)
        pb.configure(progress_color=color)
        pb.set(frac)
        pb._th2_last = (frac, color, text)
        return pb, t

    def notes(self, parent, notes):
        bg = self._bg(parent)
        for n in notes or []:
            tk.Label(parent, text=f"ℹ  {n}", bg=bg, fg=MUTED, font=self._font_sm,
                     anchor="w", justify="left", wraplength=self._px(760)).pack(fill="x", pady=2)

    def tree(self, parent, columns, height=12):
        """columns: list of (id, heading, width, anchor)."""
        f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        f.pack(fill="both", expand=True, pady=(0, 10))
        tv = ttk.Treeview(f, columns=[c[0] for c in columns], show="headings", height=height)
        for cid, head, w, anchor in columns:
            tv.heading(cid, text=head)
            tv.column(cid, width=self._px(w), anchor=anchor, stretch=cid == columns[1][0] or w > 300)
        sb = ctk.CTkScrollbar(f, command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        sb.pack(side="right", fill="y", padx=4, pady=10)
        return tv

    def buttons(self, parent, items):
        bg = self._bg(parent)
        row = tk.Frame(parent, bg=bg, bd=0, highlightthickness=0)
        row.pack(fill="x", pady=(0, 10))
        for text, cmd in items:
            ctk.CTkButton(row, text=text, command=cmd, height=32, fg_color="#2c2e34",
                          hover_color="#3a3d45", bg_color=bg).pack(side="left", padx=(0, 8))
        return row

    # ------------------------------------------------------------------ Quét
    def scan(self):
        if self.scanning:
            return
        self.scanning = True
        self.btn_scan.configure(state="disabled")
        self.btn_export.configure(state="disabled")
        self._clear_pages()
        body = self._new_page("Đang khám máy...", scroll=False)
        self.page.pack(fill="both", expand=True)
        box = ctk.CTkFrame(body, fg_color=CARD, corner_radius=14)
        box.pack(fill="x", pady=40, padx=70)
        if self._logo_lg is not None:
            ctk.CTkLabel(box, text="", image=self._logo_lg).pack(pady=(26, 8))
        else:
            ctk.CTkLabel(box, text="🩺", font=ctk.CTkFont(size=52)).pack(pady=(24, 4))
        status = tk.Label(box, text="Đang thu thập thông tin phần cứng...", bg=CARD, fg=TEXT,
                          font=("Segoe UI", -self._px(14)))
        status.pack(pady=6)
        pb = ctk.CTkProgressBar(box, width=380, bg_color=CARD, fg_color="#343740")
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
        self._last_cpu_cores = list(data.get("cpu", {}).get("usage_per_core") or [])
        self._last_cpu_t = time.monotonic()
        self.scanning = False
        self._clear_pages()  # bỏ màn hình "Đang khám máy"
        self.btn_scan.configure(state="normal")
        self.btn_export.configure(state="normal")
        self.show(self.current)

    def show(self, key):
        if self.scanning:
            return
        self.current = key
        for k, b in self.nav.items():
            want = ACCENT if k == key else "transparent"
            if b.cget("fg_color") != want:
                b.configure(fg_color=want)
        if self.page is not None and self.page.winfo_exists():
            self.page.pack_forget()
        if key in self.pages:  # đã dựng rồi -> chỉ hiện lại, gần như tức thì
            self.page, self.live = self.pages[key]
        else:
            getattr(self, f"page_{key}")()
            self.pages[key] = (self.page, self.live)
        self.page.pack(fill="both", expand=True)
        if self.live:
            self.after(40, self._tick_once)

    # ------------------------------------------------------------------ Cập nhật trực tiếp
    def _tick(self):
        self._tick_once()
        self.after(1500, self._tick)

    def _tick_once(self):
        # chỉ đọc cảm biến mà trang hiện tại đang hiển thị; bỏ qua khi thu nhỏ
        if not self.live or self.state() == "iconic":
            return
        try:
            if "cpu_total" in self.live or "core0" in self.live:
                now = time.monotonic()
                if now - self._last_cpu_t >= 0.5 or not self._last_cpu_cores:
                    self._last_cpu_cores = psutil.cpu_percent(percpu=True)
                    self._last_cpu_t = now
                cores = self._last_cpu_cores
                total = sum(cores) / len(cores) if cores else 0
                self._set_bar("cpu_total", total / 100, f"{total:.0f}%")
                if "core0" in self.live:
                    for i, v in enumerate(cores):
                        self._set_bar(f"core{i}", v / 100, f"{v:.0f}%")
            if "ram" in self.live:
                vm = psutil.virtual_memory()
                self._set_bar("ram", vm.percent / 100,
                              f"{C.fmt_bytes(vm.total - vm.available)} / {C.fmt_bytes(vm.total)}")
            if "bat" in self.live:
                b = psutil.sensors_battery()
                if b is not None:
                    self._set_bar("bat", b.percent / 100, f"{b.percent:.0f}%",
                                  color=RED if b.percent < 20 else GREEN)
        except Exception:
            pass

    def _set_bar(self, key, frac, text, color=None):
        """Chỉ vẽ lại khi giá trị thật sự đổi (customtkinter vẽ lại khá tốn)."""
        w = self.live.get(key)
        if not w or not w[0].winfo_exists():
            return
        pb, lbl = w[0], w[1]
        frac = round(max(0.0, min(1.0, frac)), 2)
        color = color or frac_color(frac)
        last = getattr(pb, "_th2_last", None)
        if last and last[0] == frac and last[1] == color and last[2] == text:
            return
        if not last or last[0] != frac:
            pb.set(frac)
        if not last or last[1] != color:
            pb.configure(progress_color=color)
        if not last or last[2] != text:
            lbl.configure(text=text)
        pb._th2_last = (frac, color, text)

    # ------------------------------------------------------------------ Trang: Tổng quan
    def page_overview(self):
        d = self.data
        body = self._new_page("Tổng quan sức khỏe máy")
        score, msgs = C.evaluate(d)
        top = tk.Frame(body, bg=BG, bd=0, highlightthickness=0)
        top.pack(fill="x")

        sc = ctk.CTkFrame(top, fg_color=CARD, corner_radius=12, width=230)
        sc.pack(side="left", fill="y", padx=(0, 12), pady=(0, 10))
        sc.pack_propagate(False)
        col = GREEN if score >= 80 else ORANGE if score >= 55 else RED
        verdict = "Khỏe mạnh" if score >= 80 else "Cần chú ý" if score >= 55 else "Có vấn đề"
        tk.Label(sc, text="ĐIỂM SỨC KHỎE", bg=CARD, fg=MUTED, font=self._font_sm).pack(pady=(16, 0))
        tk.Label(sc, text=str(score), bg=CARD, fg=col,
                 font=("Segoe UI", -self._px(62), "bold")).pack()
        tk.Label(sc, text=f"/100 • {verdict}", bg=CARD, fg=col,
                 font=("Segoe UI", -self._px(14))).pack(pady=(0, 16))

        wc = self.card(top, "Kết luận của bác sĩ", side="right")
        for lv, txt in msgs:
            tk.Label(wc, text=f"{LEVEL_ICON[lv]}  {txt}", bg=CARD, fg=LEVEL_COLOR[lv],
                     font=self._font, anchor="w", justify="left",
                     wraplength=self._px(480)).pack(fill="x", pady=3)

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
                     f"trống {C.fmt_bytes(p['free'])}")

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
                     f"{C.fmt_bytes(g['mem'])} • {g['count']} tiến trình", color=ACCENT, label_w=175)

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
        grid = tk.Frame(cores, bg=CARD, bd=0, highlightthickness=0)
        grid.pack(fill="x")
        per = c.get("usage_per_core", [])
        ncol = 2 if len(per) > 4 else 1
        for i, v in enumerate(per):
            cell = tk.Frame(grid, bg=CARD, bd=0, highlightthickness=0)
            cell._th2_bg = CARD
            cell.grid(row=i // ncol, column=i % ncol, sticky="ew", padx=(0, 14))
            grid.grid_columnconfigure(i % ncol, weight=1)
            self.live[f"core{i}"] = self.bar(cell, f"Luồng {i + 1}", v / 100, f"{v:.0f}%",
                                             label_w=68, val_w=46)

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
                     f"{C.fmt_bytes(p['used'])} / {C.fmt_bytes(p['total'])}", label_w=155)
            tk.Label(pc, text=f"      Còn trống {C.fmt_bytes(p['free'])}  •  đã dùng {p['percent']:.0f}%",
                     bg=CARD, fg=MUTED, font=self._font_sm, anchor="w").pack(fill="x", pady=(0, 6))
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
        bar = tk.Frame(body, bg=BG, bd=0, highlightthickness=0)
        bar.pack(fill="x", pady=(0, 8))
        seg = ctk.CTkSegmentedButton(bar, values=["Theo ứng dụng", "Từng tiến trình"],
                                     command=self._proc_mode, bg_color=BG)
        seg.set(self.proc_mode)
        seg.pack(side="left")
        self.proc_search = ctk.CTkEntry(bar, placeholder_text="🔍 Tìm theo tên...", width=200, bg_color=BG)
        self.proc_search.pack(side="left", padx=10)
        self.proc_search.bind("<KeyRelease>", self._search_later)
        ctk.CTkButton(bar, text="⛔ Kết thúc", fg_color=RED, hover_color="#c23a3e", width=105,
                      bg_color=BG, command=self._kill_selected).pack(side="right")
        ctk.CTkButton(bar, text="🔄 Làm mới", width=105, bg_color=BG,
                      command=self._refresh_proc).pack(side="right", padx=8)
        self.proc_count = tk.Label(bar, text="", bg=BG, fg=MUTED, font=self._font_sm)
        self.proc_count.pack(side="right", padx=8)

        self.proc_tv = self.tree(body, [("name", "Tên", 280, "w"), ("id", "Số tiến trình", 105, "center"),
                                        ("cpu", "CPU %", 85, "e"), ("mem", "RAM", 105, "e"),
                                        ("user", "Người dùng", 130, "w")], height=16)
        for col in ("name", "id", "cpu", "mem", "user"):
            self.proc_tv.heading(col, command=lambda c=col: self._sort_proc(c))
        self._fill_proc()

    def _search_later(self, _event=None):
        # đợi gõ xong 250ms mới lọc, tránh vẽ lại bảng sau từng phím
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(250, self._fill_proc)

    def _proc_mode(self, mode):
        self.proc_mode = mode
        self._fill_proc()

    def _sort_proc(self, col):
        cur, desc = self.proc_sort
        self.proc_sort = (col, not desc if cur == col else col in ("cpu", "mem", "id"))
        self._fill_proc()

    def _fill_proc(self):
        self._search_job = None
        tv = getattr(self, "proc_tv", None)
        if tv is None or not tv.winfo_exists():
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
        tv = self.tree(body, [("name", "Tên", 190, "w"), ("cmd", "Lệnh chạy", 380, "w"),
                              ("loc", "Vị trí", 200, "w"), ("user", "Người dùng", 110, "w")], height=14)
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
                         color=RED if c >= 85 else ORANGE if c >= 70 else GREEN, label_w=270, val_w=60)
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
        tk.Label(st, text=txt, bg=CARD, fg=col,
                 font=("Segoe UI", -self._px(19), "bold"), anchor="w").pack(anchor="w", pady=(10, 4))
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
            exe, params, cwd = sys.executable, "--no-elevate", os.path.dirname(sys.executable)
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
