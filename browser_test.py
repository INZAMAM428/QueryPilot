import os
import subprocess
import sys
import time

import httpx
from playwright.sync_api import sync_playwright

server = subprocess.Popen([sys.executable, "app.py"])
try:
    for i in range(80):
        try:
            if httpx.get(
                "http://127.0.0.1:8001/api/sources", trust_env=False
            ).is_success:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path=os.getenv("CHROME_BIN"), args=["--disable-gpu"]
        )
        p = b.new_page(viewport={"width": 1400, "height": 1040})
        p.set_default_timeout(7000)
        p.on("pageerror", lambda e: print(e))
        p.goto("http://127.0.0.1:8001")
        p.wait_for_selector("canvas")
        p.screenshot(path="dashboard.png", full_page=True)
        p.get_by_text("Top 5 products by revenue").click()
        p.wait_for_function("document.querySelector('#sql').value.includes('LIMIT 5')")
        p.click("#run")
        p.click("#table")
        assert p.locator("tbody tr").count() == 5
        for key in ["csv", "json"]:
            with p.expect_download() as d:
                p.click("#" + key)
            assert d.value.path().stat().st_size > 0
        p.click("#explain")
        p.wait_for_selector("tbody tr")
        p.fill("#sql", "DELETE FROM orders")
        p.click("#run")
        p.wait_for_selector(".error")
        p.click("#historyTab")
        p.click("#history button:first-child")
        p.click("#run")
        p.wait_for_selector("canvas")
        p.set_viewport_size({"width": 390, "height": 844})
        assert p.evaluate("document.body.scrollWidth") <= 390
        b.close()
finally:
    server.terminate()
    server.wait()
