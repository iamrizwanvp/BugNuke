"""Local Playwright capability discovery for the Phase 6 desktop runner."""
from __future__ import annotations
import importlib.util
import platform
import shutil

def discover() -> dict:
    installed = importlib.util.find_spec("playwright") is not None
    return {"platform": platform.system().lower(), "playwright_installed": installed, "browsers": {name: shutil.which(name) is not None for name in ("chromium", "chrome", "msedge", "firefox")}, "headed_supported": installed and platform.system() in {"Windows", "Darwin", "Linux"}}

def validate_target(url: str, allowed_hosts: list[str]) -> None:
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.hostname not in allowed_hosts:
        raise ValueError("Browser target is outside the configured host allowlist.")
