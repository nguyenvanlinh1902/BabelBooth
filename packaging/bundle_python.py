"""Tạo một bản Python riêng kèm đủ thư viện để đặt vào trong app, người dùng không phải cài gì.

python packaging/bundle_python.py <thư mục mới> <requirements.txt>   (cần uv)
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

VERSION = "3.12.14"
CORE = Path(__file__).resolve().parent.parent / "core"
# Phần của Python và của thư viện mà app không bao giờ chạy tới.
UNUSED = """
    test idlelib tkinter turtledemo turtle.py ensurepip lib2to3 pydoc_data site-packages/pip site-packages/pip-*
    site-packages/hf_xet site-packages/hf_xet-* site-packages/examples site-packages/mlx/include site-packages/mlx/share
    site-packages/*/tests site-packages/numpy/*/tests
""".split()

# Giao diện Windows chỉ dùng QtCore, QtGui và QtWidgets.
UNUSED += [f"site-packages/PySide6/{name}" for name in (
    "qml", "translations", "metatypes", "include", "typesystems", "glue", "doc", "scripts", "*.exe", "*.lib", "*.pyi", "opengl32sw.dll",
    "Qt6Quick*", "Qt6Qml*", "Qt6Designer*", "Qt6ShaderTools*", "Qt6Labs*", "QtQuick*", "QtQml*", "QtDesigner*",
)]

destination, requirements = Path(sys.argv[1]), sys.argv[2]
shutil.rmtree(destination, ignore_errors=True)
subprocess.run(["uv", "python", "install", "-q", VERSION], check=True)
source = subprocess.run(["uv", "python", "find", "--managed-python", VERSION], check=True, capture_output=True, text=True).stdout.strip()
is_windows = os.name == "nt"
home = Path(source).resolve().parent if is_windows else Path(source).resolve().parent.parent
shutil.copytree(home, destination, symlinks=True)
python = destination / ("python.exe" if is_windows else "bin/python3")
subprocess.run(["uv", "pip", "install", "-q", "--python", python, "--break-system-packages", "--link-mode", "copy",
                "--overrides", CORE / "unused.txt", "-r", requirements], check=True)

library = destination / ("Lib" if is_windows else "lib/python3.12")
extra = ["include", "libs", "tcl", "DLLs/tcl*", "DLLs/tk*", "DLLs/_tkinter*", "Scripts"] if is_windows else [
    "include", "share", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*", "lib/libtcl*", "lib/libtk*", "lib/libpython*", "lib/pkgconfig",
    "lib/python3.12/config-*", "lib/python3.12/lib-dynload/_tkinter*"]
for folder, patterns in ((library, UNUSED), (destination, extra)):
    for pattern in patterns:
        for path in folder.glob(pattern):
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
if not is_windows:
    for path in (destination / "bin").iterdir():
        if not path.name.startswith("python3") or "config" in path.name:
            path.unlink()
# App chạy Python với -B nên không tự tạo .pyc được; tạo sẵn để mở nhanh.
subprocess.run([python, "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", library],
               stdout=subprocess.DEVNULL)  # vài file mẫu của thư viện cố tình viết sai cú pháp
size = sum(path.stat().st_size for path in destination.rglob("*") if path.is_file() and not path.is_symlink())
print(f"{destination}: {size >> 20} MB")
