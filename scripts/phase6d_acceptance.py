"""Visible authoring and paired MCP test on a disposable local BUGNUKE instance."""

import argparse
import io
import json
import zipfile
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from uuid import uuid4

ORDER_RULE = "Orders above 5000 must stay Pending approval after submission."


class Portal(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def html(self, content, cookie=False):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        if cookie:
            self.send_header("Set-Cookie", f"access={cookie}; HttpOnly; Path=/")
        self.end_headers()
        self.wfile.write(
            ("<style>body{margin:6%;font:22px system-ui}</style>" + content).encode()
        )

    def do_GET(self):
        self.server.seen.append(self.path)
        if self.path == "/login":
            self.html(
                '<form method="post"><input type=text name=username><input type=password name=password>'
                "<button type=submit>Sign in</button></form>"
            )
        elif self.path == "/public":
            assert not self.headers.get("Cookie")
            self.html("<h1>Public catalog</h1>")
        elif self.headers.get("Cookie") not in ("access=fixture", "access=buyer"):
            self.send_error(403)
        elif self.path == "/":
            self.html(
                '<h1>Warehouse</h1><a href="/orders">Orders</a>'
                '<a href="/delete">Delete</a><a href="https://example.invalid">External</a>'
                '<h2>hidden@example.com</h2><input value="private">'
            )
        elif self.path == "/orders":
            link = '<a href="/invoice">Invoice</a>' if self.headers["Cookie"] == "access=buyer" else ""
            self.html("<h1>Order approvals</h1><button>Review order</button>" + link)
        elif self.path == "/invoice":
            self.html('<h1>Invoice</h1><a href="/report">Report</a>')
        elif self.path == "/report":
            self.html('<h1>Sales report</h1><a href="/orders">Orders</a>')
        else:
            self.send_error(404)

    def do_POST(self):
        fields = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        if self.path == "/login" and fields.get("username") in (["lead@example.com"], ["qa.buyer"]) and fields == {
            "username": fields["username"],
            "password": [self.server.password],
        }:
            self.html("<h1>Welcome</h1>", "buyer" if fields["username"] == ["qa.buyer"] else "fixture")
        else:
            self.send_error(403)


class FixtureModel(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][0]["content"]
        assert all(
            v not in prompt
            for v in ("@example.com", "qa.buyer", "base64", "/delete", "External", "private", "http://")
        )
        if "one-based" in prompt:
            assert "Orders" in prompt
            if "Purchaser" in prompt:
                assert ORDER_RULE in prompt and "Find approvals" in prompt
                time.sleep(3 if "Invoice" not in prompt else 0)
            result = {"link": 1}
        elif prompt.startswith("Plan complete"):
            context = json.loads(prompt.split("\n", 1)[1])
            size = 7 if context.get("workflow_roles") else 2 if context["rules"] else 1
            result = {"scenarios": [f"Order workflow {i}" for i in range(size)]}
        elif prompt.startswith("Map requested"):
            context = json.loads(prompt.split("\n", 1)[1])
            roles = context.get("workflow_roles", [context["role"]])
            if len(roles) > 1:
                assert roles == ["Purchaser", "Dispatch lead"]
                assert context["author_guidance"][0]["name"] == "rules.md"
                assert [p["role"] for p in context["browser_observations"]] == ["Purchaser"]*4 + ["Dispatch lead"]*2
                assert context["reviewer_focus"] == "Check pending approval"
            else:
                assert context["unreviewed_requirement"] == "A lead reviews dispatch orders."
                assert context["business_module"] == "Dispatch"
                assert context["category"] == "Permissions"
                assert "Warehouse" not in str(context["browser_observations"])
                assert context["reviewer_focus"] == "Check the saved order status"
            steps = []
            for actor in roles:
                control = next(t for t in context["targets"] if t["actor"] == actor
                               and t["kind"] == "button" and t["label"] == "Review order")
                steps.append({"actor": actor, "task": "Review order", "target": control["id"],
                              "label": control["label"], "checks": [c["id"] for c in context["checklist"]]})
            titles = context["planned_cases"] if len(roles) > 1 else ["Review order approval"]
            result = {"cases": [{"title": title, "priority": "High", "scenario": "Orders",
                                 "category": "Happy path", "steps": steps} for title in titles]}
        else:
            context = json.loads(prompt.split("\n", 1)[1])
            more = context["avoid_repeating_titles"]
            if more:
                assert more == ["Review order approval"]
                assert context["reviewer_focus"] == "Include a rejected order"
                assert "browser_observations" not in context
            elif context.get("role") == "Purchaser":
                assert "Review order" in str(context["browser_observations"])
                assert context["reviewer_focus"] == "Check pending approval"
            elif "browser_observations" in context:
                assert context["unreviewed_requirement"] == "A lead reviews dispatch orders."
                assert context["business_module"] == "Dispatch"
                assert context["category"] == "Permissions"
                observations = json.dumps(context["browser_observations"])
                assert "Review order" in observations and "Warehouse" not in observations
                assert context["reviewer_focus"] == "Check the saved status"
            result = {
                "cases": [
                    {
                        "title": "Review rejected order" if more else "Review order approval",
                        "given": "An order was rejected" if more else "An order awaits review",
                        "when": "Select Review order",
                        "then": "Approval details appear",
                        "question": "Which fields require review?",
                        "rule_number": 0,
                        "steps": [
                            {
                                "action": "Select Review order",
                                "expected": "View approval details",
                            }
                        ],
                    }
                ]
            }
            if context.get("repository_cases"):
                assert context["author_guidance"][0]["content"] == "Cover fulfillment."
                assert len(context["repository_cases"]) == 2
                assert all("then" not in c and "expected" not in c for c in context["repository_cases"])
                result["cases"] = [
                    {**result["cases"][0], "case_number": c["number"], "scenario": "Order review",
                     "priority": "High", "title": "Refine " + c["title"]}
                    for c in context["repository_cases"]
                ]
            elif context["rules"]:
                assert context["rules"] == [{"number": 1, "content": ORDER_RULE}]
                result["cases"] = [
                    {
                        "title": f"Submit an order for {amount}",
                        "given": f"The order total is {amount}",
                        "when": "Submit and reload the order",
                        "then": "Pending approval",
                        "question": "",
                        "rule_number": 1,
                        # The second citation deliberately drops the threshold.
                        "rule_excerpt": ORDER_RULE if amount == 5001 else "Pending approval",
                        "steps": [{"action": "Reload the submitted order", "expected": "Pending approval"}],
                    }
                    for amount in ((5001,) if context.get("role") == "Purchaser" else (5001, 5000))
                ]
                if context.get("workflow_roles"):
                    assert context["workflow_roles"] == ["Purchaser", "Dispatch lead"]
                    assert context["author_guidance"][0]["name"] == "rules.md"
                    assert [p["role"] for p in context["browser_observations"]] == ["Purchaser"]*4 + ["Dispatch lead"]*2
                    result["cases"] = [
                        {**result["cases"][0], "title": title, "given": title, "steps": [
                            {"actor": actor, "action": f"Review order as {actor}", "expected": "Pending approval"}
                            for actor in context["workflow_roles"]]}
                        for title in context["planned_cases"]
                    ]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(
            json.dumps(
                {"choices": [{"message": {"content": json.dumps(result)}}]}
            ).encode()
        )


def verify(args, folder, portal):
    from playwright.sync_api import expect, sync_playwright

    origin = f"http://127.0.0.1:{portal.server_port}"
    base = f"http://127.0.0.1:{args.disposable_port}"
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            slow_mo=110,
            args=["--disable-gpu"],
        )
        page = browser.new_context(viewport={"width": 1440, "height": 950}).new_page()
        page.set_default_timeout(15000)
        api = page.request
        auth = api.post(
            base + "/api/v1/auth/register",
            data={
                "email": f"{uuid4()}@example.com",
                "password": secrets.token_urlsafe(20),
                "name": "Case reviewer",
                "organization": "Warehouse " + secrets.token_hex(4),
            },
        ).json()
        csrf = {"x-csrf-token": auth["csrf"]}
        project = api.get(base + "/api/v1/auth/session").json()["projects"][0]["id"]
        prefix = base + "/api/v1/projects/" + project

        def put(path, data):
            response = api.put(prefix + path, headers=csrf, data=data)
            assert response.ok, (path, response.status)
            return response.json()

        put(
            "/environments",
            {
                "name": "QA",
                "base_url": origin,
                "profile": {
                    "project_type": "Warehouse",
                    "description": "Dispatch approvals",
                    "login_url": origin + "/login",
                    "accounts": [
                        {
                            "id": str(uuid4()),
                            "email": "lead@example.com",
                            "password": portal.password,
                            "role": "Dispatch lead",
                        }
                    ],
                },
            },
        )
        model = {"provider": "ollama", "model": "fixture"}
        if args.gemini_key_file:
            model = {
                "provider": "gemini",
                "model": args.model,
                "credential": args.gemini_key_file.read_text(
                    encoding="utf-8-sig"
                ).strip(),
            }
        provider = put("/ai/providers/configure", model)
        put(
            "/ai/policies/configure",
            {
                "agent": "bugnuke",
                "provider_config_id": provider["id"],
                "allowed_tools": [
                    "browser_login",
                    "browser_snapshot",
                    "browser_navigate",
                ],
            },
        )
        token = api.post(prefix + "/runners/pairing-tokens", headers=csrf).json()[
            "token"
        ]
        paired = api.post(
            prefix + "/runners/pair",
            data={
                "token": token,
                "instance_id": str(uuid4()),
                "name": "QA workstation",
                "protocol": 1,
                "platform": "windows" if sys.platform == "win32" else "linux",
            },
        ).json()
        identity = folder / "identity.json"
        identity.touch(mode=0o600)
        identity.write_text(json.dumps({**paired, "project": project, "server": base}))
        worker = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "runner.explore",
                "--state-dir",
                str(folder),
                "--origin",
                origin,
                "--path",
                "/",
                "--path",
                "/orders",
                "--path", "/public", "--path", "/invoice", "--path", "/report",
                "--login-path",
                "/login",
                "--once",
            ]
        )
        try:
            page.goto(base)

            def click(name):
                page.get_by_role("button", name=name, exact=True).click()

            click("Test repository")
            page.locator("select[aria-label=Environment]").select_option(label="QA")
            click("Generate with AI")
            q = page.locator
            explore = page.get_by_role("button", name="Explore URL", exact=True)
            explore.focus()
            explore.press("Space")
            expect(explore).to_have_attribute("aria-pressed", "true")
            if not args.gemini_key_file:
                public = page.get_by_role("button", name="Without sign-in", exact=True)
                expect(public).to_have_attribute("aria-pressed", "true")
                page.get_by_label("Application URL").fill(origin + "/public")
                q(".bn-generation [name=instructions]").fill("Inspect the public catalog.")
                page.route("**/runners", lambda route: route.fulfill(json=[]))
                click("Generate exploration summary")
                expect(q(".bn-generation [role=alert]")).to_contain_text("No Playwright runner")
                page.unroute("**/runners")
                click("With sign-in")
                page.get_by_label("Sign in as").select_option(index=1)
                public.focus()
                public.press("Space")
                expect(page.get_by_label("Sign in as")).to_have_count(0)
                expect(q(".bn-generation [name=role]")).to_have_value("Guest")
                expect(page.get_by_label("Paired runner")).to_be_visible(timeout=30000)
                for width in (1440, 768, 390, 320):
                    page.set_viewport_size({"width": width, "height": 850})
                    public.scroll_into_view_if_needed()
                    assert public.evaluate("e=>getComputedStyle(e).height") == "44px"
                    assert q(".bn-access").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if args.output:
                        page.screenshot(path=str(args.output / f"guest-{width}.png"))
                page.set_viewport_size({"width": 1440, "height": 950})
                with page.expect_request("**/ai/explorations") as sent:
                    click("Generate exploration summary")
                assert sent.value.post_data_json["account_id"] is None
                assert sent.value.post_data_json["additional_accounts"] == []
                expect(q(".bn-review")).to_contain_text("Public catalog", timeout=30000)
                assert worker.wait(timeout=15) == 0 and portal.seen == ["/public"]
                portal.seen.clear()
                click("Edit brief")
                page.get_by_label("Application URL").fill(origin)
                worker = subprocess.Popen(worker.args)
            click("With sign-in")
            q(".bn-tools summary").last.click()
            q(".bn-generation [name=feature]").fill("Orders approval")
            q(".bn-generation [name=instructions]").fill(
                "Draft one case to review an order from the Orders page."
            )
            if not args.gemini_key_file:
                q(".bn-generation [name=business_module]").fill("Dispatch")
                q(".bn-generation [name=category]").fill("Permissions")
                q(".bn-document summary").click()
                upload = page.get_by_label("Import requirements file")
                upload.set_input_files({"name": "empty.md", "mimeType": "text/markdown", "buffer": b""})
                expect(q(".bn-document [role=alert]")).to_be_visible()
                upload.set_input_files({
                    "name": "orders.md", "mimeType": "text/markdown",
                    "buffer": b"A lead reviews dispatch orders.",
                })
                expect(page.get_by_label("Requirement excerpt")).to_have_value("A lead reviews dispatch orders.")
                q(".bn-document summary").click()
            page.get_by_label("Paired runner").select_option(label="QA workstation")
            page.get_by_label("Sign in as").select_option(index=1)
            for width in (1440, 768, 390, 320, 390):
                page.set_viewport_size({"width": width, "height": 950})
                page.wait_for_timeout(180)
                assert page.evaluate("""() => [document.documentElement, ...document.querySelectorAll(
                  'dialog[open],.bn-generation,.bn-explore')].every(e=>e.scrollWidth<=e.clientWidth+1)"""), (
                    width
                )
                if args.output:
                    page.screenshot(path=str(args.output / f"explore-{width}.png"))
            drafts = []
            page.on("request", lambda r: drafts.append(r.url) if r.url.endswith("/case-drafts") else None)
            page.get_by_role("button", name="Generate exploration summary").hover()
            click("Generate exploration summary")
            expect(q(".bn-history h3")).to_have_text("Exploring")
            expect(page.get_by_role("button", name="Stop exploration")).to_be_enabled()
            q(".bn-review h3, .bn-generation [role=alert]").first.wait_for(
                timeout=150000
            )
            if q(".bn-generation [role=alert]").count():
                raise AssertionError(q(".bn-generation [role=alert]").inner_text())
            expect(q(".bn-review")).to_contain_text("Warehouse")
            expect(q(".bn-review")).to_contain_text("Review order")
            expect(q(".bn-review h3")).to_be_focused()
            q(".bn-review .bn-pick input").first.uncheck()
            expect(q(".bn-review textarea")).not_to_have_value("Dispatch lead · Warehouse → Order approvals")
            expect(q(".bn-review textarea")).to_have_value("Dispatch lead · Order approvals")
            q(".bn-review textarea").fill("Check the saved order status")

            def widths(stage):
                for width in (1440, 768, 390, 320, 390):
                    page.set_viewport_size({"width": width, "height": 950})
                    page.wait_for_timeout(180)
                    assert page.evaluate("""() => [document.documentElement, ...document.querySelectorAll(
                      'dialog[open],.bn-generation,.bn-pick,.bn-review,.bn-preview,.bn-more,.bn-methods,.bn-case-picker,.bn-case-detail')
                      ].every(e=>e.scrollWidth<=e.clientWidth+1)"""), (stage, width)
                    if args.output:
                        page.screenshot(path=str(args.output / f"{stage}-{width}.png"))

            widths("scope")
            assert not drafts
            click("Generate test cases")
            q(".bn-preview h3, .bn-generation [role=alert]").first.wait_for(timeout=65000)
            if q(".bn-generation [role=alert]").count():
                raise AssertionError(q(".bn-generation [role=alert]").inner_text())
            q(".bn-preview .bn-explore summary").click()
            expect(q(".bn-preview .bn-explore")).to_contain_text("Review order")
            expect(q(".bn-preview .bn-explore")).not_to_contain_text("Warehouse")
            expect(q(".bn-preview .bn-explore")).not_to_contain_text(
                "hidden@example.com"
            )
            expect(q(".bn-question")).to_be_visible()
            expect(q(".bn-preview article")).to_contain_text("Awaiting a reviewed rule")
            assert portal.seen == ["/login", "/", "/orders"], portal.seen
            assert worker.wait(timeout=10) == 0
            title = q(".bn-preview article label").first.inner_text().strip()
            q(".bn-preview .bn-explore summary").click()
            widths("preview")
            page.set_viewport_size({"width": 1440, "height": 950})
            if not args.gemini_key_file:
                page.reload()
                click("Test repository")
                page.locator("select[aria-label=Environment]").select_option(label="QA")
                click("Generate with AI")
                q(".bn-scope button").click()
                expect(page.get_by_role("button", name="Resume Orders approval")).to_be_visible()
                widths("sessions")
                page.set_viewport_size({"width": 1440, "height": 950})
                click("Resume Orders approval")
                expect(q(".bn-preview article")).to_have_count(1)
                expect(q(".bn-preview article")).to_contain_text("Permissions")
                assert len(drafts) == 1
                q(".bn-more summary").click()
                q(".bn-more textarea").fill("Include a rejected order")
                click("Add text-only scenarios")
                expect(q(".bn-preview article")).to_have_count(2)
                expect(q(".bn-preview article").last).to_contain_text("Review rejected order")
                assert len(drafts) == 2
                q(".bn-preview article input").last.uncheck()
            click("Save selected drafts (1)")
            expect(q(".bn-library")).to_be_visible()
            expect(q(".bn-generation")).to_have_count(0)
            page.reload()
            click("Test repository")
            expect(q(".bn-library")).to_contain_text(title)
            expect(q(".bn-table tbody tr")).to_have_count(1)
            if not args.gemini_key_file:
                expect(q(".bn-table h3")).to_contain_text("Dispatch")
                expect(q(".bn-table h3")).to_contain_text("Permissions")
            click(title)
            expect(q(".bn-author input[type=checkbox]").last).to_be_disabled()
            if not args.gemini_key_file:
                page.keyboard.press("Escape")
                click("Generate with AI")
                q(".bn-scope button").click()
                click("Resume Orders approval")
                expect(q(".bn-preview article")).to_have_count(2)
                expect(q(".bn-preview article input").first).to_be_disabled()
                expect(q(".bn-preview article input").last).to_be_enabled()
                page.keyboard.press("Escape")
                click("Generate with AI")
                q(".bn-scope button").click()
                click("Delete session Orders approval")
                click("Delete")
                expect(q(".bn-session-list button")).to_have_count(0)
                click("Back to brief")
                page.get_by_label("Explore with Playwright").uncheck()
                widths("objective")
                page.set_viewport_size({"width": 1440, "height": 950})
                q(".bn-tools summary").last.click()
                q(".bn-generation [name=feature]").fill("Orders approval")
                q(".bn-generation [name=instructions]").fill("Review an order")
                click("Review scope")
                click("Generate drafts")
                expect(q(".bn-preview article")).to_contain_text("Possible duplicate")
                expect(q(".bn-preview article input")).not_to_be_checked()
                expect(page.get_by_role("button", name="Save selected drafts (0)")).to_be_disabled()
                page.keyboard.press("Escape")

                def catalog(kind, **values):
                    item = str(uuid4())
                    put("/catalog/" + item, {"kind": kind, "title": "Order " + kind, "approved": True, **values})
                    return {"id": item, "revision": 1}

                workflow = catalog("workflow", module_ref=catalog("module"))
                catalog("requirement", workflow_ref=workflow, content=ORDER_RULE, source="Policy v1")
                page.reload()
                click("Test repository")
                click("Generate with AI")
                click("Requirements")
                excerpt = page.get_by_label("Requirement excerpt")
                expect(page.get_by_role("button", name="Review scope")).to_be_disabled()
                with io.BytesIO() as buf:
                    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
                        archive.writestr("word/document.xml", '<w:document xmlns:w="urn:word">'
                                         '<w:p><w:t>Review orders.</w:t></w:p></w:document>')
                    upload.set_input_files({"name": "orders.docx", "mimeType": "application/zip",
                                            "buffer": buf.getvalue()})
                expect(excerpt).to_have_value("Review orders.")
                document = page.context.new_page()
                document.set_content("<p>Order approvals require review.</p>")
                pdf = document.pdf()
                document.close()
                upload.set_input_files({"name": "approvals.pdf", "mimeType": "application/pdf",
                                        "buffer": pdf})
                expect(excerpt).to_have_value("Order approvals require review.", timeout=10000)
                click("Describe a test")
                expect(q(".bn-generation [name=instructions]")).to_have_value("")
                click("Requirements")
                expect(excerpt).to_have_value("Order approvals require review.")
                widths("requirements")
                page.set_viewport_size({"width": 1440, "height": 950})
                q(".bn-tools summary").last.click()
                q(".bn-generation [name=feature]").fill("Orders approval")
                q(".bn-generation [name=instructions]").fill("Check totals of 5001 and 5000.")
                q(".bn-generation [name=requirement]").select_option(index=1)
                click("Review scope")
                expect(q(".bn-review")).to_contain_text(ORDER_RULE)
                source = q(".bn-review .bn-pick input")
                source.uncheck()
                expect(q(".bn-warning")).to_contain_text("No rules selected")
                source.check()
                click("Generate drafts")
                cases = q(".bn-preview article")
                expect(cases).to_have_count(2)
                expect(cases.first.locator("blockquote")).to_contain_text(ORDER_RULE)
                expect(cases.first.locator("cite")).to_contain_text("Requirement ")
                expect(cases.last).to_contain_text("Needs clarification")
                expect(cases.last).to_contain_text("Awaiting a reviewed rule")
                expect(cases.last).not_to_contain_text("Pending approval")
                widths("boundary")
                cases.last.locator("input").uncheck()
                click("Save selected drafts (1)")
                expect(q(".bn-table tbody tr")).to_have_count(2)
                expect(q(".bn-table")).to_contain_text("Submit an order for 5001")
                expect(q(".bn-table")).not_to_contain_text("Submit an order for 5000")
                page.set_viewport_size({"width": 1440, "height": 950})
                click("Generate with AI")
                click("Import cases")
                page.get_by_label("Module or suite").select_option(label="Dispatch")
                picker = q(".bn-case-picker input")
                expect(picker).to_have_count(1)
                picker.check()
                page.get_by_label("Module or suite").select_option(label="All cases")
                page.get_by_label("Search cases").fill("5001")
                picker.check()
                page.get_by_label("Search cases").fill("")
                widths("import")
                page.set_viewport_size({"width": 1440, "height": 950})
                q(".bn-tools summary").first.click()
                click("New instruction")
                page.get_by_label("Instruction name").fill("Dispatch notes")
                page.get_by_label("Guidance").fill("Cover fulfillment.")
                click("Save instruction")
                expect(page.get_by_label("Dispatch notes", exact=True)).to_be_checked()
                click("Review import (2)")
                q(".bn-history summary").first.click()
                expect(q(".bn-history")).to_contain_text("Cover fulfillment.")
                expect(q(".bn-review")).to_contain_text("Submit an order for 5001")
                expect(q(".bn-review")).to_contain_text("Order module")
                click("Generate drafts")
                expect(cases).to_have_count(2)
                expect(q(".bn-scenario")).to_have_count(1)
                cases.first.locator("summary").click()
                expect(cases.first).to_contain_text("High priority")
                expect(cases.first).to_contain_text("Based on")
                widths("grouped")
                page.set_viewport_size({"width": 1440, "height": 950})
                cases.first.locator("input").check()
                cases.last.locator("input").uncheck()
                click("Save selected drafts (1)")
                expect(q(".bn-table tbody tr")).to_have_count(3)
                click("Generate with AI")
                q(".bn-tools summary").first.click()
                expect(page.get_by_label("Dispatch notes", exact=True)).to_be_checked()
                click("Edit Dispatch notes")
                page.get_by_label("Guidance").fill("Cover shipping.")
                click("Save instruction")
                expect(page.get_by_label("Dispatch notes", exact=True)).to_be_checked()
                click("Delete Dispatch notes")
                click("Confirm delete")
                expect(q(".bn-guidance .bn-guide-row")).to_have_count(0)
                page.get_by_label("Import rules file").set_input_files({
                    "name":"rules.md", "mimeType":"text/markdown", "buffer":b"Check order status across roles."
                })
                click("Save instruction")
                expect(page.get_by_label("rules.md", exact=True)).to_be_checked()
                page.get_by_label("rules.md", exact=True).uncheck()
                expect(page.get_by_label("rules.md", exact=True)).not_to_be_checked()
                page.get_by_label("rules.md", exact=True).check()
                expect(page.get_by_label("rules.md", exact=True)).to_be_checked()
                expect(page.get_by_label("rules.md", exact=True)).to_be_enabled()
                widths("rules")
                page.set_viewport_size({"width": 1440, "height": 950})
                click("With sign-in")
                click("Add test account")
                q(".bn-compose:visible [name=role]").fill("Purchaser")
                page.get_by_label("Username or email").fill("qa.buyer")
                page.get_by_label("Password", exact=True).fill(portal.password)
                click("Save and select")
                expect(page.get_by_role("button", name="With sign-in", exact=True)).to_have_attribute("aria-pressed", "true")
                page.reload()
                click("Test repository")
                page.locator("select[aria-label=Environment]").select_option(label="QA")
                click("Generate with AI")
                expect(page.get_by_label("Explore with Playwright")).to_be_checked()
                click("With sign-in")
                page.get_by_label("Sign in as").select_option(index=2)
                click("Without sign-in")
                click("With sign-in")
                expect(q(".bn-generation [name=role]")).to_have_value("Purchaser")
                expect(page.get_by_label("rules.md", exact=True)).to_be_checked()
                page.get_by_role("checkbox", name="Dispatch lead").check()
                q(".bn-generation [name=instructions]").fill("Find approvals under Orders.")
                q(".bn-tools summary").last.click()
                q(".bn-generation [name=requirement]").select_option(index=1)
                for stop in (True,False):
                    worker = subprocess.Popen(worker.args)
                    page.get_by_label("Paired runner").select_option(label="QA workstation",timeout=30000)
                    click("Generate exploration summary")
                    expect(q(".bn-screen img:visible")).to_be_visible(timeout=20000)
                    assert q(".bn-screen img:visible").evaluate("e=>e.naturalWidth>0")
                    if stop:
                        if args.output:
                            page.screenshot(path=str(args.output / "live.png"))
                        click("Stop exploration")
                        expect(q(".bn-generation")).to_contain_text("Exploration stopped")
                        assert worker.wait(timeout=15) == 0
                        assert portal.seen[-2:] == ["/login", "/"]
                expect(q(".bn-review")).to_contain_text("/orders",timeout=45000)
                expect(q(".bn-review")).to_contain_text(ORDER_RULE)
                q(".bn-review textarea").fill("Check pending approval")
                click("Generate test cases")
                expect(q(".bn-preview article")).to_have_count(7, timeout=15000)
                expect(q(".bn-preview article blockquote").first).to_contain_text(ORDER_RULE)
                expect(cases.first.locator("ol strong")).to_have_text(["Purchaser ·", "Dispatch lead ·"])
                assert worker.wait(timeout=10) == 0
                assert portal.seen[-8:] == ["/login", "/", "/orders", "/invoice", "/report", "/login", "/", "/orders"]
                with page.expect_response(lambda r: "/cases/" in r.url and r.request.method == "PUT") as saved:
                    click("Save selected drafts (7)")
                assert [step["actor"] for step in saved.value.json()["steps"]] == ["Purchaser", "Dispatch lead"]
                expect(q(".bn-table tbody tr")).to_have_count(10)
            print(
                "PASS",
                model["provider"],
                "visible login, MCP navigation, review and save",
                portal.seen,
            )
        finally:
            portal.shutdown()
            print("Requested paths", portal.seen)
            if worker.poll() is None:
                worker.terminate()
                worker.wait()
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve-fixture-model", action="store_true")
    parser.add_argument("--disposable-port", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--gemini-key-file", type=Path)
    parser.add_argument("--model", default="gemini-3.1-flash-lite")
    args = parser.parse_args()
    if args.serve_fixture_model:
        ThreadingHTTPServer(("127.0.0.1", 11434), FixtureModel).serve_forever()
    if not args.disposable_port:
        parser.error("Specify a disposable local instance.")
    with (
        tempfile.TemporaryDirectory() as state,
        ThreadingHTTPServer(("127.0.0.1", 0), Portal) as portal,
    ):
        portal.password = secrets.token_urlsafe(18)
        portal.seen = []
        threading.Thread(target=portal.serve_forever, daemon=True).start()
        verify(args, Path(state), portal)
