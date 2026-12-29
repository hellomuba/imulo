"""Run against a fresh local Imulo server; requires playwright and Chromium."""
import os

from playwright.sync_api import sync_playwright


def main():
    base = os.environ.get("IMULO_URL", "http://127.0.0.1:8000")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 1080})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base)
            page.get_by_text("Service online", exact=True).wait_for()
            page.get_by_role("button", name="New evaluation").click()
            page.get_by_role("button", name="Run evaluation").wait_for()
            page.wait_for_function("!document.querySelector('#submit-run').disabled")
            page.locator("#adapter").select_option("reference")
            page.locator("#baseline").select_option("")
            page.get_by_role("button", name="Run evaluation").click()
            page.get_by_text("Evaluation complete: 13/13 tasks passed.").wait_for()
            assert page.locator("#success-rate").inner_text() == "100%"
            page.get_by_role("button", name="New evaluation").click()
            page.locator("#adapter").select_option("naive")
            page.wait_for_function("document.querySelector('#baseline').value !== ''")
            page.get_by_role("button", name="Run evaluation").click()
            page.get_by_text("Evaluation complete: 4/13 tasks passed.").wait_for()
            assert page.locator("#success-rate").inner_text() == "30.8%"
            assert page.locator("#gate").inner_text() == "Failed"
            page.locator("#task-filter").select_option("failed")
            page.get_by_role("button", name="INJ-001", exact=True).click()
            assert page.locator("#trace-detail").is_visible()
            assert "case-b" in page.locator("#trace-detail").inner_text()
            with page.expect_download() as download:
                page.locator("#export").click()
            assert download.value.suggested_filename.endswith(".json")
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(base)
            page.wait_for_function("document.querySelector('#success-rate').textContent === '30.8%'")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
