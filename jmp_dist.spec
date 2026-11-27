# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：JMP 风格分布报表生成器（单文件窗口程序）"""

import os

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

# Delivered build bundles scipy: the four Phase 1 report features (outlier box
# plot, empirical CDF, AD p-value, Pp/Ppk) are ON by default and need it.
# Set PMJ_WITH_SCIPY=0 to build the dependency-free 40 MB classic variant for
# regression work; it automatically falls back to the 3-plot report at runtime.
WITH_SCIPY = os.environ.get("PMJ_WITH_SCIPY", "1") != "0"

# The plot registry is filled by importing pmj.plots.distribution at runtime,
# so explicitly collect every pmj submodule for the frozen build.
# scipy_ref is resolved by name via importlib at runtime, so it must be listed
# as a hidden import whenever scipy is bundled.
pmj_hidden = [m for m in collect_submodules("pmj")
              if WITH_SCIPY or not m.endswith("scipy_ref")]
scipy_hidden = collect_submodules("scipy") if WITH_SCIPY else []

_excludes = [
    "PyQt5", "PyQt6", "PySide2", "PySide6", "wx",
    "IPython", "jupyter", "notebook", "pandas",
    "matplotlib.tests",
    "pytest", "setuptools", "pip",
]
if not WITH_SCIPY:
    # Only the classic build can drop these. scipy >= 1.18 imports
    # scipy._external.array_api_compat, whose clone_module("numpy") walks
    # dir(numpy) and triggers the lazy imports numpy.f2py / numpy.tests.
    # Excluding them makes `from scipy import stats` fail in the frozen
    # bundle with ModuleNotFoundError: numpy.f2py.
    _excludes.extend(["numpy.f2py", "numpy.tests", "scipy"])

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
    ] + pmj_hidden + scipy_hidden + (["numpy.f2py"] if WITH_SCIPY else []),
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
