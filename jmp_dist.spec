# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：JMP 风格分布报表生成器（单文件窗口程序）"""

import os

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

# scipy is currently a development/verification dependency (tests/golden).
# It is NOT bundled by default: the delivered exe stays ~40 MB and the
# report numbers still come from the dependency-free pmj/stats/* core.
# Set PMJ_WITH_SCIPY=1 to build a scipy-enabled variant for Phase 1 trials.
WITH_SCIPY = os.environ.get("PMJ_WITH_SCIPY") == "1"

# The plot registry is filled by importing pmj.plots.distribution at runtime,
# so explicitly collect every pmj submodule for the frozen build.
# scipy_ref is a development-only reference module: keep it out of the frozen
# package unless the scipy-enabled build was requested.
pmj_hidden = [m for m in collect_submodules("pmj")
              if WITH_SCIPY or not m.endswith("scipy_ref")]
scipy_hidden = collect_submodules("scipy") if WITH_SCIPY else []

_excludes = [
    "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
    "IPython", "jupyter", "notebook", "pandas",
    "matplotlib.tests", "numpy.tests", "numpy.f2py",
    "pytest", "setuptools", "pip",
]
if not WITH_SCIPY:
    _excludes.append("scipy")

a = Analysis(
    ["jmp_dist.py"],
    pathex=[SPECPATH],
    binaries=[],
    datas=[],
    hiddenimports=[
        "matplotlib.backends.backend_tkagg",
        "matplotlib.backends.backend_agg",
        "matplotlib.backends._backend_tk",
        "PIL._tkinter_finder",
    ] + pmj_hidden + scipy_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=_excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="分布报表生成器",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="app.ico",
    version="file_version_info.txt",
)