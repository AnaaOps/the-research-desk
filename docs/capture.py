"""Starts the app on a spare port with an empty database and screenshots it with Google Chrome."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from diagrams import ALL

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "DATABASE_PATH": str(Path(tempfile.mkdtemp()) / "report.db")}
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT),
                               "--log-level", "warning"], cwd=ROOT / "backend", env=env)
    try:
        for _ in range(60):
            try:
                health = httpx.get(f"{BASE}/api/health").json()
                break
            except httpx.TransportError:
                time.sleep(0.5)
        else:
            raise SystemExit("The server did not start.")
        info = {"llm": health["llm"], "finnhub": health["finnhub"], "runs": {}}

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1180, "height": 800}, color_scheme="light",
                                    device_scale_factor=1.5)
            for name, draw in ALL.items():
                page.set_content(draw())
                page.locator("#d").screenshot(path=SHOTS / f"{name}.png")

            def shot(name, locator=None, **kw):
                (locator or page).screenshot(path=SHOTS / f"{name}.png", **kw)

            def research(ticker):
                page.fill("#ticker", ticker)
                page.click("form .button")

            def finished():
                page.wait_for_selector(".report", timeout=120000)
                job = httpx.get(f"{BASE}/api/history").json()[0]
                full = httpx.get(f"{BASE}/api/research/{job['job_id']}").json()
                info["runs"][full["ticker"]] = {
                    "score": full["reliability"]["score"], "agents": full["agents"],
                    "written_by": full["memo"]["written_by"],
                    "fact_check": (full.get("verification") or {}).get("status", "-")}

            page.goto(BASE)
            page.wait_for_selector("form")
            shot("home")
            research("bad ticker!")
            page.wait_for_selector(".alert")
            shot("invalid")

            research("AAPL")
            try:
                page.wait_for_selector(".agent.running", timeout=5000)
            except Exception:
                pass   # finished before it could be captured
            shot("progress")
            finished()
            shot("report_top")
            shot("memo", page.locator("#memo"))
            shot("reliability", page.locator("#evidence"))
            if page.locator("#news").count():
                shot("headlines", page.locator("#news"))

            research("ZZZY")
            finished()
            shot("failure")
            research("TCS.NS")
            finished()
            shot("history", page.locator(".history"))

            page.set_viewport_size({"width": 390, "height": 780})
            page.goto(f"{BASE}/?ticker=AAPL")
            finished()
            shot("mobile")
            page.set_viewport_size({"width": 1180, "height": 800})
            page.goto(f"{BASE}/docs")
            page.wait_for_selector(".opblock")
            shot("apidocs")
            browser.close()

        tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:warnings"],
                               cwd=ROOT / "backend", capture_output=True, text=True)
        info["tests"] = [line for line in tests.stdout.splitlines() if line.strip()][-2:]
        (SHOTS / "info.json").write_text(json.dumps(info, indent=2))
        print(json.dumps(info, indent=2))
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
