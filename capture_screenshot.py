"""
Optional helper script to capture screenshots of job posts in data/screenshots/
Requires: pip install playwright && playwright install chromium
"""
import json
import os
from playwright.sync_api import sync_playwright

DATA_FILE = os.path.join("data", "jobs.json")
SS_DIR = os.path.join("data", "screenshots")
os.makedirs(SS_DIR, exist_ok=True)


def main():
    if not os.path.exists(DATA_FILE):
        print("data/jobs.json not found. Run scraper.py first.")
        return

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        jobs = json.load(f)

    targets = [j for j in jobs if j.get("post_link") and not j.get("screenshot")][:10]
    if not targets:
        print("All recent jobs already have screenshots (or no links).")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        for j in targets:
            fname = f"{j['id']}.png"
            out_path = os.path.join(SS_DIR, fname)
            try:
                page.goto(j["post_link"], timeout=20000, wait_until="domcontentloaded")
                page.wait_for_timeout(1500)
                page.screenshot(path=out_path, full_page=False)
                j["screenshot"] = f"data/screenshots/{fname}"
                print(f"[SS Saved] {j['role'][:40]} -> {fname}")
            except Exception as e:
                print(f"[SS Skip] {j['post_link']}: {e}")
        browser.close()

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)
    print("Done capturing screenshots!")


if __name__ == "__main__":
    main()
