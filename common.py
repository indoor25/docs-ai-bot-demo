import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text("utf-8"))


def env(name: str) -> str | None:
    """Переменная окружения; на Windows — ещё и из реестра (если задана после запуска терминала)."""
    v = os.environ.get(name)
    if v:
        return v.strip()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, name)[0]).strip()
    except Exception:
        return None
