"""Run a visible, path-restricted Playwright MCP explorer on a paired workstation."""

import argparse
import asyncio
import base64
import json
from itertools import count
import re
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from playwright.async_api import async_playwright

from backend.mcp_bridge import MCPBridge, Tool, ToolCall

from .__main__ import call, load_config, origin


class Transport:
    """Run the synchronous policy bridge in an AnyIO worker with a local MCP session."""

    def __init__(self, session):
        self.session = session

    def list_tools(self):
        result = anyio.from_thread.run(self.session.list_tools)
        return [
            Tool(
                name=t.name, description=t.description or "", input_schema=t.inputSchema
            )
            for t in result.tools
        ]

    def call_tool(self, call, timeout):
        result = anyio.from_thread.run(
            self.session.call_tool,
            call.name,
            call.arguments,
            timedelta(seconds=timeout),
        )
        if result.isError:
            raise RuntimeError("Browser operation failed.")
        return json.loads(result.content[0].text)


def safe_path(path):
    if not re.fullmatch(r"/[A-Za-z0-9_/-]*", path) or "//" in path:
        raise ValueError("Use an exact local path without a query or fragment.")
    return path


def label(text, secrets):
    value = " ".join(text.split())
    if (
        not value
        or len(value) > 60
        or not any(c.isalpha() for c in value)
        or any(not c.isalpha() and c not in " &()-" for c in value)
        or any(len(word) > 24 for word in value.split())
        or any(secret and secret.casefold() in value.casefold() for secret in secrets)
    ):
        return ""
    return value


async def capture(page, allowed, labels):
    # Only paint approved labels over the actual page geometry. Never preview login.
    if page.url not in allowed or await page.locator("input[type=password]:visible").count():
        return {}
    await page.evaluate("""labels => {
        document.querySelectorAll('[data-bn-preview]').forEach(e=>e.removeAttribute('data-bn-preview'));
        for (const e of document.querySelectorAll('h1,h2,label,button,a[href]')) {
            if (!e.children.length && labels.includes(e.textContent.trim())) e.setAttribute('data-bn-preview','');
        }
    }""", labels)
    image = await page.screenshot(type="jpeg", quality=50, scale="css", timeout=2500,
        style="""* { -webkit-text-fill-color:transparent!important; text-shadow:none!important;
                     background-image:none!important; transition:none!important }
                 *::before,*::after { content:none!important }
                 [data-bn-preview] { -webkit-text-fill-color:currentColor!important }
                 input,textarea,select,[contenteditable],iframe,canvas,video,img,svg,object,embed {
                     visibility:hidden!important }""")
    if len(image) > 180000 or page.url not in allowed:
        return {}
    return {"frame": base64.b64encode(image).decode(), "path": urlsplit(page.url).path or "/"}


async def explore(job, site, paths, login_path, report, heartbeat=None):
    """URLs stay on this workstation. The remote planner can only select a visible link index."""
    allowed = {site + safe_path(p) for p in paths}
    base = job["base_url"]
    if base == site:
        base += "/"
    login = job.get("login")
    if base not in allowed or (
        login and (not login_path or login["url"] != site + safe_path(login_path))
    ):
        raise ValueError("Unapproved application or login path.")
    secrets = tuple(login.values()) if login else ()
    remaining = set(allowed)
    links = []
    # Keep approved sibling routes reachable even on a page without a Back link.
    discovered = {}
    server = FastMCP("BUGNUKE Playwright", log_level="ERROR")
    permit_login = False
    signed_in = False

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            headless=False, args=["--disable-gpu"]
        )
        context = await browser.new_context(
            service_workers="block", accept_downloads=False
        )
        page = await context.new_page()
        page.set_default_timeout(9000)
        current = {}
        labels = []

        async def monitor():
            while True:
                await asyncio.sleep(0.8)
                try:
                    frame = await capture(page, allowed, labels) if labels else {}
                    if not await asyncio.to_thread(heartbeat, frame):
                        break
                except Exception:
                    break
            await browser.close()

        async def intercept(route):
            nonlocal permit_login, signed_in
            req = route.request
            url = req.url
            is_login = bool(login and url == login["url"])
            posting = is_login and permit_login and req.method == "POST"
            asset = (
                url.startswith(site + "/")
                and req.resource_type in {"stylesheet", "script", "font", "image"}
                and re.fullmatch(r"/(?:assets|static)/[\w./-]+", urlsplit(url).path)
            )
            if not posting and not (
                req.method == "GET" and (url in allowed or is_login or asset)
            ):
                return await route.abort()
            if posting:
                permit_login = False
            # Playwright routing alone would miss redirect hops. Never follow Location here.
            response = await route.fetch(max_redirects=0, timeout=9000)
            if (
                posting
                and response.status in (302, 303)
                and response.headers.get("location")
                in (
                    base,
                    urlsplit(base).path,
                )
            ):
                # Keep the login cookie but let browser_navigate open the approved base itself.
                signed_in = True
                return await route.fulfill(response=response, status=200, body="")
            if 300 <= response.status < 400:
                return await route.abort()
            if posting:
                signed_in = response.ok
            await route.fulfill(response=response)

        await context.route("**/*", intercept)
        await context.route_web_socket("**/*", lambda socket: socket.close())
        context.on("page", lambda popup: asyncio.create_task(popup.close()))

        async def visit(url):
            response = await page.goto(url, wait_until="domcontentloaded")
            if not response or not response.ok or page.url != url:
                raise RuntimeError("Could not open the approved page.")
            remaining.discard(url)

        @server.tool()
        async def browser_login() -> str:
            nonlocal permit_login
            if not login or signed_in:
                raise RuntimeError("No approved sign-in.")
            await visit(login["url"])
            await page.locator(
                "input[type=email]:visible, input[name=username]:visible, input[name=email]:visible, input[autocomplete=username]:visible"
            ).fill(login["email"])
            await page.locator("input[type=password]:visible").fill(login["password"])
            permit_login = True
            async with page.expect_response(
                lambda r: r.url == login["url"] and r.request.method == "POST"
            ):
                await page.locator(
                    "button[type=submit]:visible, input[type=submit]:visible, form button:not([type]):visible"
                ).click()
            await page.locator("input[type=password]:visible").wait_for(state="hidden")
            if not signed_in:
                raise RuntimeError("Sign-in failed.")
            return '{"ok":true}'

        @server.tool()
        async def browser_navigate(index: int) -> str:
            if index == 0 and not links:
                await visit(base)
            elif 1 <= index <= len(links):
                await visit(links[index - 1])
            else:
                raise ValueError("Invalid link.")
            return '{"ok":true}'

        @server.tool()
        async def browser_snapshot() -> str:
            links.clear()
            selector = (
                "h1:visible,h2:visible,button:visible,label:visible,a[href]:visible"
            )
            await page.locator(selector).first.wait_for()
            if (
                page.url not in allowed
                or await page.locator("input[type=password]:visible").count()
            ):
                raise RuntimeError("Unexpected page or sign-in required.")
            items = await page.locator(selector).evaluate_all("""els => els.map(e => [
                e.innerText.slice(0,100), e.href || '',
                e.matches('button:enabled') ? 'button' :
                e.matches('label') && e.control?.matches('input:enabled:not([type=password]),textarea:enabled,select:enabled')
                    ? 'field' : 'text'
            ])""")
            titles, controls, buttons, fields = [], [], [], []
            limited = False
            visible = {}
            for text, href, kind in items:
                title = label(text, secrets)
                if not title:
                    continue
                if href:
                    if href in remaining:
                        visible[href] = title
                elif title not in controls:
                    if len(controls) >= 24:
                        limited = True
                        continue
                    controls.append(title)
                if title in controls and kind in ('button', 'field'):
                    group = buttons if kind == 'button' else fields
                    if title not in group:
                        group.append(title)
            earlier = []
            if job.get('typed_controls'):
                discovered.update(visible)
                earlier = [k for k in discovered if k in remaining and k not in visible]
                visible.update({k:discovered[k] for k in earlier})
            for href, title in visible.items():
                if len(links) >= 12:
                    limited = True
                    break
                links.append(href)
                titles.append(title)
            result = {"controls": controls, "links": titles}
            if job.get('typed_controls'):
                result.update(buttons=buttons, fields=fields, limited=limited,
                              earlier_links=[i for i, href in enumerate(links, 1) if href in earlier])
                current["path"] = urlsplit(page.url).path or "/"
            if job.get("live_preview"):
                labels[:] = controls + titles
                current.pop("frame", None)
                current.update(await capture(page, allowed, labels))
            return json.dumps(result)

        def run(session):
            bridge = MCPBridge(Transport(session), allowed_tools=set(job["tools"]))
            bridge.discover()
            if login:
                bridge.call(ToolCall(name="browser_login"), timeout=30)
            choice = 0
            for index in count(job.get("offset", 0)):
                bridge.call(
                    ToolCall(name="browser_navigate", arguments={"index": choice}),
                    timeout=15,
                )
                observation = bridge.call(ToolCall(name="browser_snapshot"))
                choice = report(index, observation, **current)
                labels.clear()
                if not choice:
                    break
                if type(choice) is not int or not 1 <= choice <= len(
                    observation["links"]
                ):
                    raise ValueError("Invalid link choice.")

        watch = asyncio.create_task(monitor()) if job.get("live_preview") and heartbeat else None
        try:
            async with create_connected_server_and_client_session(server) as session:
                await anyio.to_thread.run_sync(run, session)
        finally:
            if watch:
                watch.cancel()
                await asyncio.gather(watch, return_exceptions=True)
            await browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--origin", required=True, type=origin)
    parser.add_argument("--path", type=safe_path, action="append", required=True)
    parser.add_argument("--login-path", type=safe_path)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    identity = load_config(args.state_dir)
    for url in (identity["server"], args.origin):
        parts = urlsplit(url)
        if parts.scheme != "https" and parts.hostname not in (
            "127.0.0.1",
            "localhost",
            "::1",
        ):
            parser.error("Use HTTPS or loopback for exploration.")
    path = f"/api/v1/projects/{identity['project']}/runners/{identity['runner_id']}/explore"

    def post(suffix, data):
        return call(
            identity["server"], path + suffix, data, identity["credential"], timeout=120
        )

    print("Ready for visible Playwright exploration.", flush=True)
    while True:
        job = post("", {"origin": args.origin, "login_path": args.login_path})
        if not job:
            time.sleep(2)
            continue
        next_step = job.get("offset", 0)
        next_role = False

        def report(index, observation, identifier=job["id"], **preview):
            nonlocal next_step, next_role
            result = post(
                "/" + identifier, {"index": index, "observation": observation, **preview}
            )
            next_role = bool(result.get("next_role"))
            next_step = index + 1
            return result["link"]

        try:
            def heartbeat(frame, identifier=job["id"]):
                return post("/" + identifier + "/preview", frame)["active"]

            asyncio.run(explore(job, args.origin, args.path, args.login_path, report, heartbeat))
        except Exception:  # noqa: BLE001 - isolate a failed job and never log sensitive browser errors
            print(
                "Exploration stopped. Check the allowed paths, account and workspace status."
            )
            try:
                report(next_step, None)
            except RuntimeError:
                pass  # A cancelled or expired session no longer accepts results.
            if args.once:
                raise SystemExit(1) from None
        finally:
            job.clear()
        if args.once and not next_role:
            return


if __name__ == "__main__":
    main()
