"""Visible order approval test. Creates a synthetic account on a disposable local server."""

import argparse
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--disposable-port", type=int, required=True)
parser.add_argument("--output", type=Path, default=Path.home() / "BugNuke-order-review")
args = parser.parse_args()
out = args.output
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    p = b.new_page(viewport={"width": 1440, "height": 960})
    p.set_default_timeout(6000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))

    def click(name):
        p.get_by_role("button", name=name, exact=True).click()

    def label(name):
        return p.get_by_label(name, exact=False).first

    def shot(name):
        p.screenshot(path=out / (name + ".png"), full_page=True)

    def check(name):
        for w in [1440, 768, 390, 320]:
            p.set_viewport_size({"width": w, "height": 920})
            p.wait_for_timeout(170)
            assert p.evaluate("document.documentElement.scrollWidth") <= w
            shot(name + str(w))
        p.set_viewport_size({"width": 1440, "height": 960})

    try:
        p.goto(f"http://127.0.0.1:{args.disposable_port}/")
        click("Create an account")
        for k, v in {
            "name": "Reviewer",
            "organization": "Demo Orders",
            "email": "q" + secrets.token_hex(5) + "@example.com",
            "password": secrets.token_urlsafe(22),
        }.items():
            p.locator("[name=" + k + "]").fill(v)
        click("Create account")
        p.wait_for_selector(".bn-setup, .nav-item")
        if p.locator(".bn-setup").count():
            click("Skip for now")
        click("Project catalog")
        for kind, title in [
            ("module", "Purchasing"),
            ("workflow", "Submit order"),
            ("requirement", "Approval limit"),
        ]:
            click("Create entry")
            label("Entry type").select_option(kind)
            label("Title").fill(title)
            if kind != "module":
                p.locator(".catalog-editor select").last.select_option(index=1)
            if kind == "requirement":
                label("Use an order approval decision table").check()
                label("Submitting role").fill("Clerk")
                label("Net threshold (INR)").fill("50000")
                label("At the threshold").select_option("Released")
                label("Source and revision").fill("Purchasing policy §3, revision 1")
                check("editor")
            label("I reviewed and approve this exact revision.").check()
            click("Save revision")
            p.get_by_text("Revision saved.", exact=True).wait_for()
        click("Test repository")
        p.locator(".bn-decisions summary").click()
        click("Review boundaries")
        p.get_by_text("Below threshold", exact=True).wait_for()
        check("decision")
        boundary = p.locator(".bn-decision-row").nth(1)
        boundary.locator("summary").click()
        boundary.locator("select").select_option("Pending")
        expect(boundary.get_by_role("status")).to_have_text(
            "Mismatch · Expected Released"
        )
        shot("mismatch")
        boundary.locator("select").select_option("Unable to verify")
        expect(boundary.get_by_role("status")).to_have_text("Inconclusive")
        boundary.locator("select").select_option("Released")
        expect(boundary.get_by_role("status")).to_have_text("Status matches")
        click("Save 4 drafts")
        p.get_by_text("Drafts saved.", exact=False).first.wait_for()
        p.get_by_role("button", name="Edit draft", exact=True).first.click()
        expect(label("Expected outcome to verify")).to_be_disabled()
        label("I confirmed the expected").check()
        click("Approve case")
        p.locator("dialog").wait_for(state="hidden")
        p.reload()
        p.wait_for_selector(".nav-item")
        click("Test repository")
        p.locator(".bn-decisions summary").click()
        click("Review boundaries")
        p.get_by_text("0 new · 4 saved · 0 blocked").wait_for()
        expect(p.locator(".bn-decision-row b", has_text="Approved")).to_have_count(1)
        print("Verified approval, reload, boundary mismatch and deduplication")
        assert not errors, errors
    finally:
        b.close()
