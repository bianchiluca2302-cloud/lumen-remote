# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller packaging/lumen.spec --noconfirm
# Produce dist/lumen.exe (con console) e dist/lumenw.exe (senza console, per l'avvio automatico).
from pathlib import Path

root = Path(SPECPATH).parent

a = Analysis(
    [str(root / "packaging" / "entry.py")],
    pathex=[str(root / "src")],
    datas=[(str(root / "src" / "lumen_remote" / "web"), "lumen_remote/web")],
    hiddenimports=["pyaudiowpatch"],
    excludes=["tkinter", "unittest", "pydoc"],
)
pyz = PYZ(a.pure)

exe_console = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="lumen", console=True, upx=False)
exe_windowless = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="lumenw", console=False, upx=False)
