"""Browser smoke test of the section 15 demo path (Playwright, Chromium).

Runs only when LIVEQUOTE_UI is set, against running servers (make dev, then make e2e).
The backend must run with APP_ENV=demo and DEMO_PASSWORD set; the test signs in as the demo
owner (LIVEQUOTE_PASSWORD, defaults to DEMO_PASSWORD). It resets the demo first, so never point
it at real data.
"""

import os
import re
from pathlib import Path

import pytest

BASE = os.environ.get("LIVEQUOTE_UI", "")
PASSWORD = os.environ.get("LIVEQUOTE_PASSWORD") or os.environ.get("DEMO_PASSWORD", "")
SHOTS = Path(os.environ.get("LIVEQUOTE_SHOTS", "reports/screens"))
TRANSCRIPT = Path(__file__).resolve().parents[1] / "data/seed/transcripts/cafe_lindner.vtt"

pytestmark = pytest.mark.skipif(not BASE, reason="set LIVEQUOTE_UI to run the browser test")


def test_demo_path() -> None:  # noqa: PLR0915 - one story, in order
    from playwright.sync_api import expect, sync_playwright

    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        # v3: every staff page needs a session
        page.goto(f"{BASE}/quotes")
        page.wait_for_url(re.compile(r"/login"))
        page.get_by_label("E-mail").fill("owner@demo.livequote.app")
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_url(re.compile(r"/quotes$"))
        csrf = next(c["value"] for c in page.context.cookies() if c["name"] == "lq_csrf")
        r = page.request.post(f"{BASE}/api/demo/reset", headers={"X-CSRF-Token": csrf})
        assert r.ok, r.status

        page.goto(f"{BASE}/enquiries/E-001")
        page.get_by_role("tab", name="Meeting transcript").click()
        page.set_input_files("#file", str(TRANSCRIPT))
        page.get_by_role("button", name="Import transcript").click()
        expect(page.get_by_text("customer changed mind").first).to_be_visible()
        page.get_by_role("button", name="Analyse").click()
        expect(page.get_by_text("display_case")).to_be_visible(timeout=15000)
        page.screenshot(path=str(SHOTS / "1_enquiry.png"), full_page=True)

        page.get_by_role("button", name="Price all items").click()
        page.wait_for_url(re.compile(r"/quotes/Q-"), timeout=20000)
        expect(page.get_by_text("1 item open.")).to_be_visible()
        panel = page.get_by_role("group", name=re.compile("Complete item"))
        panel.get_by_label("Description", exact=True).fill("Display case, custom size, toughened glass")
        panel.get_by_label("Quantity", exact=True).fill("2")
        panel.get_by_label("Unit", exact=True).fill("pc")
        panel.get_by_label("Unit price net").fill("2450")
        panel.get_by_label("Reason", exact=True).fill("glazier quote, depth measured on site")
        panel.get_by_role("button", name="Add manual line").click()
        expect(page.get_by_text("Display case, custom size")).to_be_visible()
        page.get_by_label("Resolution note").fill("custom size confirmed with customer")
        page.get_by_role("button", name="Resolve item").click()
        expect(page.get_by_text("resolved: custom size")).to_be_visible()
        page.get_by_role("button", name="Add", exact=True).first.click()
        expect(page.get_by_role("button", name="Approve and freeze")).to_be_enabled()
        page.screenshot(path=str(SHOTS / "2_quote_editor.png"), full_page=True)
        page.get_by_role("button", name="Approve and freeze").click()
        page.get_by_role("button", name="Send to customer").click()
        link = page.get_by_role("link", name="Customer link").get_attribute("href")

        mobile = browser.new_page(viewport={"width": 375, "height": 800})
        mobile.goto(f"{BASE}{link}")
        mobile.get_by_label("Your name").fill("Anna Lindner")
        mobile.get_by_role("checkbox").check()
        mobile.get_by_role("button", name="Accept quote").click()
        expect(mobile.get_by_text("Accepted.")).to_be_visible()
        mobile.screenshot(path=str(SHOTS / "3_customer_accept.png"), full_page=True)

        page.goto(f"{BASE}/site/P-001")
        page.get_by_label("Site note").fill(
            "One more shelf like the others, counter in oak instead of laminate, "
            "move the counter 50 cm to the left, add a mezzanine level")
        page.get_by_role("button", name="Add note").click()
        expect(page.get_by_text("Already in your quote")).to_be_visible()
        page.get_by_role("button", name="Approve and send to client").first.click()
        change_link = page.get_by_role("link", name="Client approval link").first.get_attribute(
            "href")
        page.screenshot(path=str(SHOTS / "4_site_changes.png"), full_page=True)
        mobile.goto(f"{BASE}{change_link}")
        mobile.get_by_label("Your name").fill("Anna Lindner")
        mobile.get_by_role("button", name="Approve").click()
        expect(mobile.get_by_text("Approved.")).to_be_visible()

        page.reload()
        page.get_by_role("button", name="Generate invoice").click()
        page.wait_for_url(re.compile(r"/invoices/"))
        expect(page.get_by_text("Reconciles to the cent.")).to_be_visible()
        page.screenshot(path=str(SHOTS / "5_invoice.png"), full_page=True)

        for path in ("/", "/capacity", "/impact", "/proof", "/templates"):
            page.goto(f"{BASE}{path}")
            page.wait_for_load_state("networkidle")
            page.screenshot(path=str(SHOTS / f"6{path.strip('/') or 'home'}.png"), full_page=True)
        browser.close()
