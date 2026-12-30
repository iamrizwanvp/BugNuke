"""Visible authoring smoke test. Creates synthetic data on a disposable local server only."""

import argparse
import secrets
from pathlib import Path

from playwright.sync_api import Error, expect, sync_playwright

args = argparse.ArgumentParser(description=__doc__)
args.add_argument(
    "--disposable-port",
    type=int,
    required=True,
    help="Local port of a disposable BugNuke instance",
)
args.add_argument("--output", type=Path, default=Path.home() / "BugNuke-review")
args.add_argument(
    "--gemini-key-file",
    type=Path,
    help="Enable a live Gemini draft test with a disposable project.",
)
args.add_argument("--model", default="gemini-3.1-flash-lite")
config = args.parse_args()
out = config.output
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(headless=False, slow_mo=85)
    page = b.new_page(viewport={"width": 1440, "height": 960})
    page.set_default_timeout(15000)

    q = page.locator

    def click(n):
        page.get_by_role("button", name=n, exact=True).click()

    def field(n):
        return page.get_by_label(n, exact=True)

    def size(w):
        page.set_viewport_size({"width": w, "height": 960})
        page.wait_for_timeout(250)

    def shot(name):
        page.screenshot(
            path=str(out / (name + ".png")),
            mask=[q("input[type=password]")],
            mask_color="#dce3ec",
        )

    def widths(name):
        for w in (1440, 768, 390, 320):
            size(w)
            result = page.evaluate(
                "() => [document.documentElement.scrollWidth, ...Array.from(document.querySelectorAll('dialog[open], .bn-form, .bn-library'),e => [e.clientWidth,e.scrollWidth])]"
            )
            assert result[0] <= w and all(
                scroll <= width + 1 for width, scroll in result[1:]
            ), (name, w, result)
            if name in ("repository", "selection") and w <= 390:
                assert q(".bn-case-name").first.evaluate(
                    "el => el.offsetWidth >= el.closest('tr').clientWidth - 1"
                ), (name, w, "stacked title should fill the row")
            print(name, w, "fits")
            shot(name + str(w))
        size(1440)

    try:
        page.goto(f"http://127.0.0.1:{config.disposable_port}/")
        click("Create an account")
        for key, value in {
            "name": "Case reviewer",
            "organization": "Demo Logistics",
            "email": "qa" + secrets.token_hex(5) + "@example.com",
            "password": secrets.token_urlsafe(22),
        }.items():
            q("[name=" + key + "]").fill(value)
        click("Create account")
        page.wait_for_selector(".bn-setup, .nav-item")
        if q(".bn-setup").count():
            click("Skip for now")
        click("Settings")
        field("New project name").fill("Order approvals")
        click("Create project")
        q(".bn-setup").wait_for()
        print("created")
        q(".bn-config select").first.select_option(label="Custom")
        field("Custom project type").fill("Warehouse portal")
        field("Application URL").fill("https://qa.example.com")
        field("Login URL (optional)").fill("https://qa.example.com/login")
        field("Project description").fill(
            "Supervisors review orders that exceed the dispatch limit."
        )
        for i, name in enumerate(["Dispatch lead", "Shift supervisor"]):
            click("Add account")
            q(".bn-account input[name^=email-]").nth(i).fill(
                "role" + str(i) + "@example.com"
            )
            q(".bn-account input[name^=role]").nth(i).fill(name)
            q(".bn-account input[type=password]").nth(i).fill(secrets.token_urlsafe(21))
        page.evaluate("window.scrollTo(0,0)")
        widths("setup")
        click("Save and create tests")
        q(".bn-library").wait_for()
        print("onboarding advanced")
        page.reload()
        click("Settings")
        expect(field("Custom project type")).to_have_value("Warehouse portal")
        expect(q(".bn-account")).to_have_count(2)
        expect(q(".bn-account input[type=password]").first).to_have_value("")
        expect(q(".bn-account input[type=password]").first).to_have_attribute(
            "placeholder", "Leave blank to keep"
        )
        field("Project description").fill("Supervisors review orders above the limit.")
        click("Save configuration")
        page.get_by_text("QA configuration saved.", exact=True).wait_for()
        q(".bn-config select[name=environment]").select_option(label="Sandbox")
        expect(q(".bn-account")).to_have_count(0)
        q("select[aria-label=Environment]").select_option(label="QA")
        expect(q(".bn-account")).to_have_count(2)
        expect(field("Project description")).to_have_value(
            "Supervisors review orders above the limit."
        )
        print("configuration and environment switch")
        if q('button[aria-label="Dismiss message"]').count():
            click("Dismiss message")
        click("Test repository")
        click("Create case")
        q(".bn-author [name=business_module]").fill("Dispatch")
        q(".bn-author [name=category]").fill("Boundary")
        expect(field("Case title")).to_have_value("")
        assert q("#bn-roles option").count() == 2
        for label, value in [
            ("Case title", "Hold high-value orders"),
            ("Test role", "Dispatch lead"),
            ("Business rule", "Orders above 5000 require supervisor approval."),
            ("Rule source and revision", "Dispatch policy v3"),
            ("Starting state and test data", "An order for 5001 is ready."),
            ("Business action", "Submit the order"),
            ("Expected outcome to verify", "Pending approval"),
            ("Unresolved question", "Is a supervisor assigned?"),
        ]:
            field(label).fill(value)
        click("Add verification step")
        click("Add verification step")
        field("Action for step 2").fill("Open the order")
        field("Expected outcome for step 2").fill("The total is 5001")
        page.get_by_role("button", name="Move up").last.click()
        expect(field("Action for step 1")).to_have_value("Open the order")
        click("Add column")
        field("Column name").fill("Priority")
        field("Value").fill("High")
        click("Add column")
        field("Column name").last.fill("priority")
        expect(page.get_by_role("button", name="Save draft")).to_be_disabled()
        page.get_by_role("button", name="Remove column").last.click()
        expect(q(".bn-author input[type=checkbox]").last).to_be_disabled()
        click("Save draft")
        q(".bn-table").wait_for()
        print("draft saved")
        page.reload()
        click("Test repository")
        expect(q(".bn-table")).to_contain_text("High")
        expect(q(".bn-table")).to_contain_text("Needs clarification")
        click("Edit draft")
        expect(field("Action for step 1")).to_have_value("Open the order")
        field("Unresolved question").fill("")
        q("dialog").evaluate("el=>el.scrollTop=0")
        widths("editor")
        expect(page.get_by_role("button", name="Close dialog")).to_be_visible()
        q(".bn-author input[type=checkbox]").last.check()
        click("Approve case")
        expect(q(".bn-table")).to_contain_text("Approved")
        expect(q(".bn-table")).to_contain_text("v2")
        click("Dismiss message")
        widths("repository")
        if not config.gemini_key_file:
            expect(q(".bn-table h3")).to_contain_text("Dispatch")
            expect(q(".bn-table h3")).to_contain_text("Boundary")
            group = q(".bn-table h3 button")
            group.click()
            expect(q(".bn-table table")).to_be_hidden()
            group.press("Enter")
            expect(q(".bn-table table")).to_be_visible()
            size(320)
            click("Case filters")
            module = q(".bn-case-filters").get_by_label("Business module")
            expect(module).to_be_visible()
            module.hover()
            module.click()
            assert module.evaluate("el=>getComputedStyle(el).outlineStyle") == "none"
            page.keyboard.press("Escape")
            module.press("Tab")
            keyboard = q(".bn-case-filters").get_by_label("Category")
            expect(keyboard).to_be_focused()
            assert keyboard.evaluate("el=>getComputedStyle(el).outlineStyle") != "none"
            click("Case filters")
            expect(module).to_be_hidden()
            size(1440)
            click("Copy Hold high-value orders as new draft")
            field("Case title").fill("Hold warehouse returns")
            q(".bn-author [name=business_module]").fill("Warehouse")
            q(".bn-author [name=category]").fill("Regression")
            expect(q(".bn-author input[type=checkbox]").last).not_to_be_checked()
            # Keep the copied scenario as a draft until its own review.
            click("Save draft")
            expect(q(".bn-table tbody tr")).to_have_count(2)
            expect(q(".bn-case-name input")).to_have_count(1)
            click("Edit draft")
            q(".bn-author input[type=checkbox]").last.check()
            click("Approve case")
            expect(q(".bn-case-name input")).to_have_count(2)
            filters = q(".bn-case-filters")
            query = filters.get_by_role("searchbox")
            query.fill("no such case")
            expect(page.get_by_text("No matching cases")).to_be_visible()
            query.fill("high-value")
            expect(q(".bn-table tbody tr")).to_have_count(1)
            page.get_by_label("Select approved (1)").check()
            query.fill("")
            filters.get_by_label("Business module").select_option(label="Warehouse")
            filters.get_by_label("Category").select_option(label="Regression")
            expect(q(".bn-table tbody tr")).to_have_count(1)
            page.get_by_label("Select approved (1)").check()
            click("View selected (2)")
            click("Save as suite")
            field("Suite name").fill("Release checks")
            click("Save suite")
            expect(q(".bn-case-tools")).to_contain_text("Release checks")
            widths("selection")
            page.evaluate("document.documentElement.style.zoom='1.5'")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.evaluate("document.documentElement.style.zoom=''")
            click("Clear selection")
        size(390)
        click("Hold high-value orders")
        expect(field("Column name")).to_have_value("Priority")
        field("Value").fill("Critical")
        click("Save draft")
        expect(q(".bn-table")).to_contain_text("v3")
        size(1440)
        page.reload()
        click("Test repository")
        expect(q(".bn-table")).to_contain_text("Critical")
        if not config.gemini_key_file:
            saved = q(".bn-case-filters").get_by_label("Saved suites")
            saved.focus()
            saved.press("ArrowDown")
            expect(q(".bn-selection")).to_contain_text("Retest selected (2)")
            expect(q(".bn-table")).to_contain_text("Historical")
            expect(q(".bn-table")).not_to_contain_text("Critical")
            click("Hold high-value orders")
            expect(field("Case title")).to_be_disabled()
            page.keyboard.press("Escape")
            click("Retest selected (2)")
            expect(q("#dialog-title")).to_contain_text("1 of 2")
            expect(q(".case-context")).to_contain_text("v2")
            field("Build under test").fill("Acceptance 6E")
            widths("manual")
            for n in range(2):
                expect(field("Build under test")).to_have_value("Acceptance 6E")
                for i in [1, 2]:
                    result = field(f"Observed result for step {i}")
                    outcome = page.get_by_role("combobox", name=f"Outcome for step {i}", exact=True)
                    expect(result).to_have_value("")
                    expect(outcome).to_have_value("")
                    result.fill("Total 5001" if i == 1 else "Pending approval")
                    outcome.select_option("Passed")
                if n == 0:
                    click("Save and continue")
                    expect(q("#dialog-title")).to_contain_text("2 of 2")
                    expect(q(".case-context")).to_contain_text("Hold warehouse returns")
                else:
                    click("Save result")
            expect(q("#dialog-title")).to_have_text("Hold warehouse returns")
            page.keyboard.press("Escape")
            page.reload()
            expect(q(".recent .run-row")).to_have_count(2)
            click("Test repository")
            print("verified selection across filters, saved v2 after v3, manual queue and reload")
        q("select[aria-label=Project]").select_option(label="ERP workspace")
        expect(q("select[aria-label=Project] option:checked")).to_have_text(
            "ERP workspace"
        )
        click("Test repository")
        expect(q(".bn-table")).to_have_count(0)
        q("select[aria-label=Project]").select_option(label="Order approvals")
        expect(q("select[aria-label=Project] option:checked")).to_have_text(
            "Order approvals"
        )
        click("Test repository")
        expect(q(".bn-table")).to_contain_text("Critical")
        print("verified edit, approval, revision, project switch")
        if config.gemini_key_file:
            click("Generate with AI")
            click("Requirements")
            field("Requirement excerpt").fill("A dispatch order needs approval above a limit.")
            q(".bn-tools summary").last.click()
            field("Feature or workflow").fill("Order approvals")
            field("Coverage focus (optional)").fill(
                "Draft one scenario above the dispatch limit and one at the limit. Ask for any missing rule."
            )
            q(".bn-generation select[name=count]").select_option("2")
            click("Review scope")
            click("Generate drafts")
            expect(q(".bn-generation [role=alert]")).to_contain_text("agent policy")
            click("Open settings")
            credential = q(".ai-provider-form [name=credential]")
            credential.wait_for(state="visible")
            try:
                credential.fill(
                    config.gemini_key_file.read_text(encoding="utf-8-sig").strip()
                )
            except (Error, OSError, UnicodeError):
                raise RuntimeError("Could not enter the test credential.") from None
            click("Load models")
            q(".ai-provider-form [name=model]").select_option(config.model, timeout=20000)
            click("Save provider")
            expect(q(".ai-provider-form [name=credential_id]")).to_have_count(1)
            expect(credential).to_have_count(0)
            selector = q(".ai-provider-form select[name=provider]")
            selector.select_option("openai")
            expect(credential).to_have_value("")
            expect(q(".ai-provider-form [name=model]")).to_have_value("")
            selector.select_option("gemini")
            q(".ai-provider-form [name=model]").select_option(config.model, timeout=20000)
            click("Test connection")
            expect(q(".ai-provider-row:has(button)")).to_contain_text(
                "Generation access has not been tested", timeout=20000
            )
            policy = q(".ai-settings form:has([name=provider_config_id])")
            policy.locator("[name=provider_config_id]").select_option(index=1)
            policy.locator("[name=monthly_budget_units]").fill("1")
            click("Save policy")
            expect(q(".ai-policy-list")).to_contain_text("Budget 1 units")
            click("Test repository")
            click("Generate with AI")
            page.get_by_label("Explore with Playwright").uncheck()
            field("What should the test verify?").fill("Verify dispatch approval.")
            click("Review scope")
            click("Generate drafts")
            expect(q(".bn-generation [role=alert]")).to_contain_text("budget")
            print("missing policy and budget handled")
            click("Open settings")
            policy.locator("[name=provider_config_id]").select_option(index=1)
            policy.locator("[name=monthly_budget_units]").fill("12000")
            click("Save policy")
            expect(q(".ai-policy-list")).to_contain_text("Budget 12000 units")
            click("Test repository")
            page.get_by_role("button", name="Generate with AI").hover()
            click("Generate with AI")
            click("Requirements")
            field("Requirement excerpt").fill("A dispatch order needs approval above a limit.")
            q(".bn-tools summary").last.click()
            field("Feature or workflow").fill("Order approvals")
            field("Coverage focus (optional)").fill(
                "Draft one scenario above the dispatch limit and one at the limit. Ask for any missing rule."
            )
            q(".bn-generation select[name=count]").select_option("2")
            widths("ai-form")
            click("Review scope")
            click("Generate drafts")
            q(".bn-preview, .bn-generation [role=alert]").first.wait_for(timeout=65000)
            if q(".bn-generation [role=alert]").count():
                raise RuntimeError(q(".bn-generation [role=alert]").inner_text())
            expect(q(".bn-preview article")).to_have_count(2)
            expect(q(".bn-preview")).to_contain_text("Needs clarification")
            widths("ai-review")
            q(".bn-preview input").last.uncheck()
            title = q(".bn-preview label").first.inner_text().strip()
            click("Save selected drafts (1)")
            expect(q(".bn-table tbody tr")).to_have_count(2)
            page.reload()
            click("Test repository")
            expect(q(".bn-table")).to_contain_text(title)
            click(title)
            expect(q(".bn-author input[type=checkbox]").last).to_be_disabled()
            print("Live Gemini draft, selection, persistence and approval guard passed")
            page.keyboard.press("Escape")
            click("Project catalog")
            rule = "When a Dispatch lead submits an order over 5000, its status must become Pending approval."
            for kind in ("module", "workflow", "requirement"):
                click("Create entry")
                q(".catalog-editor select").first.select_option(kind)
                field("Title").fill("Dispatch " + kind)
                field("Rule or description").fill(rule)
                field("Source and revision").fill("Dispatch policy v1")
                if kind != "module":
                    q(".catalog-editor select").last.select_option(index=1)
                q(".catalog-editor .review-confirm input").check()
                click("Save revision")
                q(".catalog-editor").wait_for(state="hidden")
            click("Test repository")
            click("Generate with AI")
            click("Requirements")
            q(".bn-tools summary").last.click()
            field("Feature or workflow").fill("Dispatch")
            q(".bn-generation select[name=count]").select_option("1")
            q(".bn-generation select[name=requirement]").select_option(index=1)
            field("Coverage focus (optional)").fill(
                "Test a Dispatch lead submitting an order for 5001. Use the approved rule to check the resulting status."
            )
            click("Review scope")
            expect(q(".bn-review")).to_contain_text(rule)
            click("Generate drafts")
            q(".bn-preview").wait_for(timeout=65000)
            q(".bn-preview .bn-explore summary").click()
            expect(q(".bn-preview")).to_contain_text(rule)
            expect(q(".bn-preview")).to_contain_text("Requirement ")
            shot("ai-sourced")
            click("Save selected drafts (1)")
            expect(q(".bn-table tbody tr")).to_have_count(3)
            print("Live Gemini pinned requirement and draft save passed")
    except Exception:
        shot("failure")
        raise
