"""Local Playwright capability discovery for the Phase 6 desktop runner."""
from __future__ import annotations
import importlib.util
import platform
import shutil
import json
import urllib.request
from pathlib import Path

def discover() -> dict:
    installed = importlib.util.find_spec("playwright") is not None
    browsers = {name: shutil.which(name) is not None for name in ("chromium", "chrome", "msedge", "firefox")}
    # Playwright-managed browsers are not normally on PATH. Inspect installed
    # bundles so runner check-in reflects what can actually be launched.
    if installed:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                browsers["chromium"] = browsers["chromium"] or Path(playwright.chromium.executable_path).exists()
                browsers["firefox"] = browsers["firefox"] or Path(playwright.firefox.executable_path).exists()
        except Exception:
            pass
    return {"platform": platform.system().lower(), "playwright_installed": installed, "browsers": browsers, "headed_supported": installed and platform.system() in {"Windows", "Darwin", "Linux"}}

def validate_target(url: str, allowed_hosts: list[str]) -> None:
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.hostname not in allowed_hosts:
        raise ValueError("Browser target is outside the configured host allowlist.")

def run_visible(url: str, allowed_hosts: list[str], artifact_dir: str, *, steps: list[dict] | None = None, role_alias: str | None = None, credential_injector=None) -> dict:
    validate_target(url, allowed_hosts)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError("Playwright is not installed on this local runner.") from error
    destination = Path(artifact_dir); destination.mkdir(parents=True, exist_ok=True)
    observations = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False); context = browser.new_context(); context.tracing.start(screenshots=True, snapshots=True, sources=False); page = context.new_page()
        if role_alias and credential_injector:
            credential_injector(context, role_alias)
        page.goto(url, wait_until="domcontentloaded"); page.screenshot(path=str(destination / "step-001.png"), full_page=True); observations.append({"step": 1, "action": "navigate", "url": page.url, "title": page.title()})
        for index, step in enumerate(steps or [], start=2):
            action, locator = step.get("action"), step.get("locator")
            if action == "click": page.locator(locator).click()
            elif action == "fill": page.locator(locator).fill(str(step.get("value", "")))
            elif action == "wait_for_url": page.wait_for_url(str(step.get("value", "**")), timeout=int(step.get("timeout_ms", 15000)))
            elif action == "wait": page.wait_for_timeout(min(int(step.get("timeout_ms", 500)), 30000))
            elif action == "assert_text" and str(step.get("value", "")) not in page.locator(locator).inner_text(): raise AssertionError("Browser text assertion failed.")
            elif action not in {"click", "fill", "wait_for_url", "wait", "assert_text"}: raise ValueError("Unsupported browser action.")
            page.screenshot(path=str(destination / f"step-{index:03d}.png"), full_page=True); observations.append({"step": index, "action": action, "url": page.url})
        context.tracing.stop(path=str(destination / "trace.zip")); browser.close()
    return {"status": "passed", "observations": observations, "artifacts": [path.name for path in destination.iterdir()]}

def inject_role(context, role_alias: str, credential_broker):
    """Resolve only a configured role alias; raw credentials never enter job payloads."""
    if not role_alias or not credential_broker:
        raise ValueError("A configured role alias is required.")
    state = credential_broker(role_alias)
    if not isinstance(state, dict) or "storage_state" not in state:
        raise ValueError("Credential broker returned no browser storage state.")
    context.add_init_script("window.__bugnuke_role=" + json.dumps(role_alias))
    return {"role_alias": role_alias, "injected": True}

def upload_artifacts(server: str, project: str, runner_id: str, session_id: str, credential: str, files: list[str], request):
    """Upload browser evidence through the Phase 4B resumable runner API."""
    import hashlib
    uploaded = []
    for filename in files:
        payload = Path(filename).read_bytes(); digest = hashlib.sha256(payload).hexdigest()
        base = f"/api/v1/projects/{project}/runners/{runner_id}/artifacts/{session_id}"
        headers = {"Authorization": "Bearer " + credential, "X-Upload-Size": str(len(payload)), "X-Upload-Digest": digest, "Content-Type": "application/octet-stream"}
        request(server + base, headers, b"", "POST")
        request(server + base + "/chunks", {**headers, "X-Upload-Offset": "0"}, payload, "PUT")
        result = request(server + base + "/complete", headers, b"", "POST")
        uploaded.append({"filename": Path(filename).name, "digest": digest, "session": result.get("session_id", session_id)})
    return uploaded
