"""Core configuration: size presets, DPI and persistent user settings."""
from __future__ import annotations

import os
import sys

SIZE_PRESETS = {
    "1/4K": (1920, 1080),
    "4K": (3840, 2160),
    "1080p": (1920, 1080),
    "2160p": (3840, 2160),
    "720p": (1280, 720),
    "WXGA": (1280, 800),
}

# figsize = pixels / 120, so 1920x1080 maps to 16x9 inches with sane font ratios.
BASE_DPI = 120.0

CONFIG_NAME = "jmp_dist_config.json"
ERROR_LOG_NAME = "jmp_dist_error.log"


def parse_size(text: str) -> tuple[int, int]:
    """Parse '1920x1080' / '1/4K' / '4K' -> (w, h)."""
    t = str(text).strip()
    if t in SIZE_PRESETS:
        return SIZE_PRESETS[t]
    for sep in ("x", "X", "*", "\u00d7", ","):
        if sep in t:
            a, b = t.split(sep, 1)
            return int(float(a)), int(float(b))
    raise ValueError(f"\u65e0\u6cd5\u8bc6\u522b\u7684\u5c3a\u5bf8: {text}")


def app_dir() -> str:
    """Directory that holds writable app state (config + error log)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def config_path() -> str:
    return os.path.join(app_dir(), CONFIG_NAME)


def error_log_path() -> str:
    return os.path.join(app_dir(), ERROR_LOG_NAME)


def load_config() -> dict:
    try:
        import json
        with open(config_path(), "r", encoding="utf-8") as fh:
            return json.load(fh) or {}
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    """Best effort: silently skip when the app directory is read-only."""
    try:
        import json
        with open(config_path(), "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass
