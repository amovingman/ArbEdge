"""Capture the real running fictional replay dashboard for the portfolio video."""

import json
import os
from pathlib import Path
from time import monotonic

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public/capture"
OUT.mkdir(parents=True, exist_ok=True)
url = os.environ.get("ARBEDGE_TEST_APP_URL", "http://127.0.0.1:8088")
with sync_playwright() as p:
    options = {"headless": True}
    if os.environ.get("ARBEDGE_CHROMIUM"):
        options["executable_path"] = os.environ["ARBEDGE_CHROMIUM"]
    browser = p.chromium.launch(**options)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1,
                                  record_video_dir=str(OUT), record_video_size={"width": 1440, "height": 900})
    page = context.new_page()
    began = monotonic()
    messages = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("websocket", lambda ws: ws.on("framereceived", lambda value: messages.append({
        "seconds": monotonic() - began, "payload": json.loads(value),
    })))
    page.goto(url)
    page.wait_for_load_state("networkidle")
    expect(page.locator("#connection")).to_have_text("Connected", timeout=20000)
    expect(page.locator("[data-inspect]").first).to_be_visible()
    page.wait_for_timeout(2000)
    page.screenshot(path=str(OUT / "desktop.png"), full_page=True)
    page.locator("#market-filter").select_option("3")
    page.locator("[data-inspect]").first.click()
    if page.locator("[data-inspect]").first.get_attribute("aria-expanded") != "true":
        page.locator("[data-inspect]").first.click()
    page.wait_for_timeout(3000)
    page.screenshot(path=str(OUT / "three-way.png"), full_page=True)
    panel = page.locator(".stake-panel")
    panel.screenshot(path=str(OUT / "stakes.png"))
    three_way_text = panel.inner_text()
    page.wait_for_timeout(6000)
    page.locator("#market-filter").select_option("all")
    page.locator("#search").fill("Northbridge")
    page.locator("[data-inspect]").first.click()
    if page.locator("[data-inspect]").first.get_attribute("aria-expanded") != "true":
        page.locator("[data-inspect]").first.click()
    page.wait_for_timeout(3000)
    page.screenshot(path=str(OUT / "two-way.png"), full_page=True)
    page.locator("#search").fill("")
    page.get_by_role("button", name="Snapshot history", exact=True).click()
    page.wait_for_timeout(3000)
    page.screenshot(path=str(OUT / "history.png"), full_page=True)
    page.get_by_role("button", name="Opportunities", exact=True).click()
    page.wait_for_timeout(4000)
    video = page.video
    context.close()
    video.save_as(str(OUT / "dashboard.webm"))
    original = video.path()
    if Path(original) != OUT / "dashboard.webm":
        Path(original).unlink()
    browser.close()
    assert not errors, errors
    (OUT / "capture-evidence.json").write_text(json.dumps({
        "source_url": url, "mode": "recorded fictional demo; no real bets",
        "seconds": monotonic() - began, "viewport": [1440, 900], "three_way_panel": three_way_text,
        "websocket_messages": messages, "page_errors": errors,
    }, indent=2) + "\n")
