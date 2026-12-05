"""Browser acceptance against a isolated synthetic acceptance stack."""

import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

pytestmark = pytest.mark.browser


@pytest.fixture
def browser():
    if not os.environ.get("ARBEDGE_TEST_APP_URL"):
        pytest.skip("Set ARBEDGE_TEST_APP_URL for running-stack browser acceptance")
    with sync_playwright() as playwright:
        options = {"headless": True}
        if os.environ.get("ARBEDGE_CHROMIUM"):
            options["executable_path"] = os.environ["ARBEDGE_CHROMIUM"]
        instance = playwright.chromium.launch(**options)
        yield instance
        instance.close()


@pytest.mark.parametrize("label,width,height", [
    ("desktop", 1440, 1000), ("tablet", 768, 1024), ("mobile", 390, 844),
])
def test_dashboard(browser, label, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(os.environ["ARBEDGE_TEST_APP_URL"])
    page.wait_for_load_state("networkidle")
    expect(page.locator("#connection")).to_have_text("Connected", timeout=20000)
    expect(page.locator("[data-inspect]").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("document.fonts.check('14px Public Sans')")
    expect(page.locator("[data-inspect]").first).to_have_attribute("aria-expanded", "true")
    expect(page.get_by_role("heading", name="Paper stake preview")).to_be_visible()
    totals = page.evaluate("""() => ({
        stakes: [...document.querySelectorAll('.leg-stake strong')].map(x => Number(x.textContent.replace(' u','').replaceAll(',',''))),
        cost: Number(document.querySelector('.preview-totals dd').textContent.replace(' u','').replaceAll(',',''))
    })""")
    assert abs(sum(totals["stakes"]) - totals["cost"]) < 1e-8
    root = Path(os.environ.get("ARBEDGE_SCREENSHOTS", "/private/tmp/arbedge-browser-acceptance"))
    root.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(root / f"{label}.png"), full_page=True)
    page.locator("#search").focus()
    page.keyboard.press("Tab")
    expect(page.locator("#market-filter")).to_be_focused()
    page.locator("#market-filter").select_option("3")
    expect(page.locator(".market-meta").first).to_contain_text("3-way")
    page.locator("#min-return").fill("999")
    expect(page.get_by_role("heading", name="No opportunities match these filters")).to_be_visible()
    if label == "desktop":
        page.screenshot(path=str(root / "empty-filter.png"), full_page=True)
    page.get_by_role("button", name="Clear filters", exact=True).click()
    expect(page.locator("[data-inspect]").first).to_be_visible()
    page.locator("[data-inspect]").first.click()
    expect(page.locator("[data-inspect]").first).to_have_attribute("aria-expanded", "false")
    page.locator("[data-inspect]").first.click()
    expect(page.get_by_role("heading", name="Paper stake preview")).to_be_visible()
    page.get_by_text("Limits, fees and settlement", exact=True).click()
    expect(page.locator(".stake-panel details")).to_have_attribute("open", "")
    page.get_by_role("button", name="Snapshot history", exact=True).click()
    expect(page.locator("#history-rows tr").first).to_be_visible()
    page.get_by_role("button", name="Opportunities", exact=True).click()
    page.get_by_role("button", name="Reconnect", exact=True).click()
    expect(page.locator("#connection")).to_have_text("Connected", timeout=20000)
    assert not errors
    if label == "desktop":
        (root / "browser-results.json").write_text(json.dumps({
            "desktop": "passed", "keyboard": "passed", "filters": "passed",
            "stake_totals": "matched", "history": "passed", "reconnect": "passed",
        }, indent=2))
    context.close()


def test_stream_outage_and_stale_recovery(browser):
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    gate = {"blocked": False}
    proxies = []

    def route(connection):
        if gate["blocked"]:
            connection.close(code=1013, reason="Acceptance reconnect hold")
            return
        server = connection.connect_to_server()
        proxies.append((connection, server))

    page.route_web_socket("**/ws/opportunities*", route)
    page.goto(os.environ["ARBEDGE_TEST_APP_URL"])
    page.wait_for_load_state("networkidle")
    expect(page.locator("#connection")).to_have_text("Connected", timeout=20000)
    gate["blocked"] = True
    for client, server in proxies:
        client.close(code=1012, reason="Acceptance network interruption")
        server.close()
    expect(page.locator("#connection")).to_contain_text("Reconnecting", timeout=10000)
    root = Path(os.environ.get("ARBEDGE_SCREENSHOTS", "/private/tmp/arbedge-browser-acceptance"))
    root.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(root / "reconnecting.png"), full_page=True)
    expect(page.get_by_role("heading", name="Quotes have expired")).to_be_visible(timeout=20000)
    expect(page.locator("#opportunity-count")).to_have_text("0")
    expect(page.locator("#quote-count")).to_have_text("0")
    page.screenshot(path=str(root / "stale.png"), full_page=True)
    gate["blocked"] = False
    page.get_by_role("button", name="Reconnect", exact=True).click()
    expect(page.locator("#connection")).to_have_text("Connected", timeout=20000)
    expect(page.locator("[data-inspect]").first).to_be_visible()
    context.close()


def test_missing_provider_key_shows_setup_and_never_fabricates_odds(browser):
    from types import SimpleNamespace

    from app.feed import DEFAULT_CONFIG
    from app.service import OpportunityService
    from app.sources import LiveConfig

    config = LiveConfig.model_validate_json(DEFAULT_CONFIG.read_text())
    metadata = {
        "mode": "live", "label": "The Odds API · NBA", "configured": False,
        "setup_message": "Add ODDS_API_KEY to .env and restart the API and worker.",
        "configured_books": [{"id": key, "name": rule.display_name} for key, rule in config.books.items()],
    }
    view = OpportunityService(SimpleNamespace(expire=lambda *a, **k: None), None,
                              runtime_metadata=metadata).current()
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    page.route_web_socket("**/ws/opportunities*", lambda route: route.send(json.dumps({**view, "type": "snapshot"})))
    page.goto(os.environ["ARBEDGE_TEST_APP_URL"])
    page.wait_for_load_state("networkidle")
    expect(page.get_by_role("heading", name="Connect your sportsbook odds feed")).to_be_visible()
    expect(page.locator("#connection")).to_have_text("API key required")
    expect(page.locator("#quote-count")).to_have_text("0")
    expect(page.locator("#book-count")).to_have_text("0")
    expect(page.locator("#empty-state")).to_contain_text("DraftKings, FanDuel, BetMGM, BetRivers")
    assert page.locator("[data-inspect]").count() == 0
    context.close()
