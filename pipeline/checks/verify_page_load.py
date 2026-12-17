"""Verify page loads without JS errors and check L1 header fix."""
from __future__ import annotations
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8001/web/index.html")

def run():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.on("pageerror", lambda e: errors.append(f"PAGE ERROR: {e}"))
        page.on("console", lambda m: errors.append(f"CONSOLE {m.type}: {m.text}") if m.type == "error" else None)
        page.goto(BASE_URL, wait_until="load")
        page.wait_for_function("window.__mapReady === true", timeout=60000)
        page.wait_for_timeout(2000)

        body_text = page.evaluate("document.body.innerText")
        leaked = [s for s in ["aria-label", "placeholder=", "\">", "< "] if s in body_text]
        print(f"Page errors: {len(errors)}")
        for e in errors[:10]:
            print(f"  {e}")
        print(f"Leaked markup in body text: {leaked}")
        print(f"Body text first 200 chars: {body_text[:200]!r}")
        browser.close()

if __name__ == "__main__":
    run()
