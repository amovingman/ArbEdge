"""Browser acceptance against a real, immutable historical archive (no keys)."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("label,width,height", [
    ("desktop", 1440, 1000), ("tablet", 768, 1024), ("mobile", 390, 844),
])
def test_keyless_archive_seeking_prices_and_paper_stakes(label, width, height):
    url = os.environ.get("ARBEDGE_ARCHIVE_APP_URL")
    if not url:
        pytest.skip("Set ARBEDGE_ARCHIVE_APP_URL for the historical viewer")
    with sync_playwright() as p:
        options = {"headless": True}
        if os.environ.get("ARBEDGE_CHROMIUM"):
            options["executable_path"] = os.environ["ARBEDGE_CHROMIUM"]
        browser = p.chromium.launch(**options)
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.wait_for_load_state("networkidle")
        expect(page.locator("#connection")).to_have_text("Historical archive")
        expect(page.locator("#archive-time")).to_have_text("2026-07-13 01:46:00 UTC")
        expect(page.locator("#book-count")).to_have_text("9")
        expect(page.locator("#quote-count")).to_have_text("48")
        expect(page.locator("#opportunity-count")).to_have_text("52")
        expect(page.get_by_role("heading", name="Paper stake preview")).to_be_visible()
        expect(page.locator(".leg-book").first).to_contain_text("UTC")
        expect(page.locator("#archive-controls")).to_contain_text("Not current prices")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        root = Path(os.environ.get("ARBEDGE_ARCHIVE_SCREENSHOTS", "artifacts/historical-viewer"))
        root.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(root / f"{label}-fold.png"))
        page.screenshot(path=str(root / f"{label}.png"), full_page=True)
        slider = page.get_by_role("slider", name="Replay time")
        slider.focus()
        page.keyboard.press("Home")
        expect(page.locator("#archive-position")).to_have_text("1 / 13")
        expect(page.locator("#quote-count")).to_have_text("0")
        expect(page.locator("#archive-previous")).to_be_disabled()
        page.get_by_role("button", name="Next", exact=True).click()
        expect(page.locator("#archive-position")).to_have_text("2 / 13")
        page.get_by_role("button", name="Previous", exact=True).click()
        expect(page.locator("#archive-position")).to_have_text("1 / 13")
        slider.focus()
        page.keyboard.press("End")
        expect(page.locator("#archive-position")).to_have_text("13 / 13")
        expect(page.locator("#archive-next")).to_be_disabled()
        expect(page.locator("#opportunity-count")).to_have_text("0")
        slider.evaluate("el => { el.value = 9; el.dispatchEvent(new Event('change', {bubbles: true})); }")
        expect(page.locator("#archive-position")).to_have_text("10 / 13")
        page.evaluate("() => { const now = Date.now; Date.now = () => now() + 86400000; }")
        page.locator("#search").dispatch_event("input")
        page.wait_for_timeout(1100)
        expect(page.locator("#archive-time")).to_have_text("2026-07-13 01:46:00 UTC")
        expect(page.locator("#opportunity-count")).to_have_text("52")
        page.get_by_role("button", name="Sportsbook prices", exact=True).click()
        expect(page.locator("#quote-rows tr")).to_have_count(16)
        expect(page.get_by_role("columnheader", name="Draw", exact=True)).to_be_visible()
        expect(page.locator("#quotes-view")).to_contain_text("FanDuel")
        expect(page.locator("#quotes-view")).to_contain_text("DraftKings")
        page.screenshot(path=str(root / f"{label}-prices.png"), full_page=True)
        page.get_by_role("button", name="Snapshot history", exact=True).click()
        expect(page.locator("#history-rows tr")).to_have_count(13)
        page.get_by_role("button", name="Opportunities", exact=True).click()
        page.get_by_role("button", name="Reload archive", exact=True).click()
        expect(page.locator("#archive-position")).to_have_text("10 / 13")
        assert not errors
        browser.close()
