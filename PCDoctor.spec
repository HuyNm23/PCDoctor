# -*- mode: python ; coding: utf-8 -*-
# Đóng gói PC Doctor TH² thành 1 file .exe chạy độc lập (portable, chạy từ USB được).
# Dùng: python -m PyInstaller --noconfirm --clean PCDoctor.spec
from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("customtkinter") + [
    ("assets/logo.ico", "assets"),
    ("assets/logo.png", "assets"),
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["numpy", "pandas", "matplotlib", "scipy", "IPython", "pytest", "unittest",
              "pydoc", "doctest", "xmlrpc", "lib2to3", "test"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="PCDoctor",
    debug=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    icon="assets/logo.ico",
)
