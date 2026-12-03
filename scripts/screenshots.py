"""Headless end-to-end check + screenshots (Playwright, Chromium).

Usage: python scripts/screenshots.py [base_url]   (default http://127.0.0.1:8765)
Drives the real UI: types places into the autocompletes, submits, waits for
the routes, moves the heatmap slider and opens the checkpoint table.
"""

import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def pick_place(page, label, query, option_text):
    field = page.get_by_role("combobox", name=label)
    field.click()
    field.fill(query)
    page.get_by_role("option", name=option_text).first.click()


with sync_playwright() as p:
    # CHROMIUM_PATH lets you reuse an already-installed Chromium instead of `playwright install`.
    browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
    # Pretend to be a dispatcher in Dallas so the default departure is a sensible local time.
    page = browser.new_page(viewport={"width": 1440, "height": 900}, timezone_id="America/Chicago")
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(BASE)
    page.screenshot(path=OUT / "01-empty.png")

    pick_place(page, "Origin", "Dallas", "Dallas, Texas")
    pick_place(page, "Destination", "Denver", "Denver, Colorado")
    page.get_by_label("Load weight").fill("38000")
    page.get_by_role("button", name="25 miles").click()
    page.get_by_role("button", name="Find safest route").click()

    expect(page.get_by_text("Recommended").first).to_be_visible(timeout=90_000)
    page.wait_for_timeout(1500)  # tiles
    page.screenshot(path=OUT / "02-routes.png")

    slider = page.get_by_role("slider", name="Forecast hour after departure")
    slider.focus()
    for _ in range(12):
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(500)
    print("slider aria-valuetext:", slider.get_attribute("aria-valuetext"))
    page.screenshot(path=OUT / "03-heatmap-12h.png")

    page.get_by_role("button", name="Wind").click()
    page.wait_for_timeout(300)
    page.screenshot(path=OUT / "04-heatmap-wind.png")
    page.get_by_role("button", name="Overall risk").click()

    page.get_by_role("button", name="Show", exact=False).filter(has_text="checkpoints").click()
    page.get_by_role("button", name="show on map").nth(3).click()
    page.wait_for_timeout(1500)
    page.screenshot(path=OUT / "05-checkpoint-popup.png")

    # Select another route by its card button.
    page.get_by_role("button", name="Route B", exact=True).click()
    page.wait_for_timeout(800)
    page.screenshot(path=OUT / "06-route-b-selected.png")

    # A trip through active weather (pick any; the forecast changes daily).
    page.goto(BASE)
    pick_place(page, "Origin", "Dallas", "Dallas, Texas")
    pick_place(page, "Destination", "Atlanta", "Atlanta, Georgia")
    page.get_by_label("Load weight").fill("42000")
    page.get_by_role("button", name="10 miles").click()
    page.get_by_role("button", name="Find safest route").click()
    expect(page.get_by_text("Recommended").first).to_be_visible(timeout=90_000)
    page.wait_for_timeout(1500)
    page.screenshot(path=OUT / "08-storm-trip.png")

    mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, timezone_id="America/Chicago")
    mobile.goto(BASE)
    mobile.get_by_role("button", name="Use example: Dallas → Denver").click()
    mobile.get_by_role("button", name="Find safest route").click()
    expect(mobile.get_by_text("Recommended").first).to_be_visible(timeout=90_000)
    mobile.wait_for_timeout(1000)
    mobile.screenshot(path=OUT / "07-mobile.png", full_page=True)

    print("console errors:", errors)
    browser.close()
print("saved to", OUT)
