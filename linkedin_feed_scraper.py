import json, os, re, hashlib
from datetime import datetime
from playwright.sync_api import sync_playwright

SESSION_FILE = "linkedin_session.json"
DATA_FILE = os.path.join("data", "jobs.json")
EMAIL_RE = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
FORM_RE = r"https?://(?:docs\.google\.com/forms|forms\.gle|typeform\.com|tally\.so|airtable\.com/app|jobs\.lever\.co|boards\.greenhouse\.io|jobs\.ashbyhq\.com|apply\.workable\.com)[^\s\"'<>]+"

# Comprehensive Software QA searches: Lahore On-site + Worldwide Remote (Past 7 Days, Latest First)
FEED_URLS = [
    # Lahore On-site / Pakistan
    ("SQA Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=SQA%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("Software QA Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=Software%20QA%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("QA Engineer Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=QA%20Engineer%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("Manual QA Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=Manual%20QA%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("QA Automation Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=QA%20Automation%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("Playwright Selenium Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=%28Playwright%20OR%20Selenium%20OR%20Cypress%29%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("SDET / API Testing Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=%28SDET%20OR%20%22API%20Testing%22%20OR%20JMeter%29%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("QA Analyst / Lead Lahore (7d)", "Lahore On-site", 'https://www.linkedin.com/search/results/content/?keywords=%28%22QA%20Analyst%22%20OR%20%22QA%20Lead%22%20OR%20%22Software%20Tester%22%29%20Lahore&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    # Worldwide Remote
    ("SQA Remote (7d)", "Remote", 'https://www.linkedin.com/search/results/content/?keywords=SQA%20Remote%20hiring&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("QA Automation Remote (7d)", "Remote", 'https://www.linkedin.com/search/results/content/?keywords=QA%20Automation%20Remote%20hiring&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("Playwright / SDET Remote (7d)", "Remote", 'https://www.linkedin.com/search/results/content/?keywords=%28Playwright%20OR%20SDET%29%20Remote%20hiring&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
    ("Manual QA Remote (7d)", "Remote", 'https://www.linkedin.com/search/results/content/?keywords=Manual%20QA%20Remote%20hiring&sortBy=%22date_posted%22&datePosted=%22past-week%22'),
]

SOFTWARE_QA_INCLUDE = [
    "sqa", "software quality", "software testing", "software tester",
    "manual qa", "manual testing", "automation qa", "qa automation",
    "test automation", "automation engineer", "selenium", "playwright",
    "cypress", "pytest", "sdet", "api testing", "postman", "jmeter",
    "qa engineer", "qa analyst", "qa lead", "test engineer", "regression testing",
    "sanity testing", "smoke testing", "load testing", "performance testing", "qa specialist"
]

NON_SOFTWARE_EXCLUDE = [
    "india", "+91", "91-", "bengaluru", "bangalore", "hyderabad", "pune", "noida", "gurgaon", "mumbai", "chennai", "delhi",
    "textile", "garment", "garments", "apparel", "stitching", "fabric", "weaving", "spinning",
    "factory", "manufacturing", "production line", "industrial", "iso 9001", "haccp",
    "food quality", "food safety", "dairy", "pharma", "pharmaceutical", "chemical",
    "construction", "civil", "mechanical", "hvac", "warehouse", "logistics", "packaging", "gmp"
]

def load_jobs():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return []
    return []

def save_jobs(jobs):
    os.makedirs("data", exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)

def is_software_qa_post(text):
    low = text.lower()
    if any(bad in low for bad in NON_SOFTWARE_EXCLUDE):
        return False
    return any(good in low for good in SOFTWARE_QA_INCLUDE)

def detect_track(text):
    low = text.lower()
    tags = []
    if "playwright" in low: tags.append("Playwright")
    if "selenium" in low: tags.append("Selenium")
    if "cypress" in low: tags.append("Cypress")
    if "manual" in low: tags.append("Manual QA")
    if "automation" in low or "sdet" in low: tags.append("Automation")
    if "api" in low or "postman" in low: tags.append("API Testing")
    if "jmeter" in low or "load" in low or "performance" in low: tags.append("JMeter/Load")
    return ", ".join(tags) if tags else "Software QA"

def scroll_until_end(page, max_scrolls=40):
    last_height = page.evaluate("document.body.scrollHeight")
    no_change = 0
    scroll_count = 0

    while scroll_count < max_scrolls and no_change < 3:
        scroll_count += 1
        page.evaluate("""() => {
            document.querySelectorAll('button').forEach(b => {
                if ((b.innerText || '').toLowerCase().includes('show more results')) {
                    try { b.click(); } catch (e) {}
                }
            });
        }""")
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1600)

        new_height = page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            no_change += 1
        else:
            no_change = 0
            last_height = new_height

def main():
    jobs = load_jobs()
    existing_ids = {j["id"] for j in jobs}
    added = 0

    with sync_playwright() as p:
        first_time = not os.path.exists(SESSION_FILE)
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(storage_state=SESSION_FILE if not first_time else None)
        page = ctx.new_page()

        if first_time:
            page.goto("https://www.linkedin.com/login")
            input("LinkedIn mein login kar lein, phir terminal mein ENTER dabayein...")
            ctx.storage_state(path=SESSION_FILE)

        for label, work_mode, url in FEED_URLS:
            print(f"\n[Checking] {label}...")
            page.goto(url, timeout=35000)
            page.wait_for_timeout(4000)

            if "login" in page.url or "checkpoint" in page.url:
                print(f"[Auth Issue] Session expire ho gaya: {page.url}")
                break

            scroll_until_end(page, max_scrolls=40)

            page.evaluate("""() => {
                document.querySelectorAll('button.feed-shared-inline-show-more-text__see-more-less-toggle, button[aria-label*="see more"], button[aria-label*="Show more"]').forEach(btn => {
                    try { btn.click(); } catch (e) {}
                });
            }""")
            page.wait_for_timeout(1200)

            items = page.evaluate("""() => {
                const results = [];
                const seen = new Set();
                const nodes = document.querySelectorAll(
                    'div.feed-shared-update-v2, div[data-urn*="activity"], li.reusable-search__result-container, div[role="listitem"]'
                );
                nodes.forEach(el => {
                    const txt = (el.innerText || "").trim();
                    if (txt.length < 40 || txt.length > 8000) return;
                    const key = txt.slice(0, 100);
                    if (seen.has(key)) return;
                    seen.add(key);

                    const urn = el.getAttribute("data-urn") || (el.querySelector('[data-urn]')?.getAttribute('data-urn')) || "";
                    const profA = el.querySelector('a[href*="/in/"]');
                    const profLink = profA ? profA.href.split("?")[0] : "";
                    const posterName = profA ? (profA.innerText || "").trim().split("\\n")[0] : "HR Post";
                    const postA = el.querySelector('a[href*="/feed/update/"], a[href*="/posts/"]');
                    const postHref = postA ? postA.href.split("?")[0] : "";
                    const timeEl = el.querySelector('span.update-components-actor__sub-description, time');
                    const relTime = timeEl ? (timeEl.innerText || "").trim().split("\\n")[0] : "";

                    results.push({ txt, urn, profLink, posterName, postHref, relTime });
                });
                return results;
            }""")

            kept = 0
            for it in items:
                text = it["txt"]
                if not is_software_qa_post(text):
                    continue

                emails = sorted(set(e for e in re.findall(EMAIL_RE, text) if not any(x in e.lower() for x in ["example.com", ".png", ".jpg", "sentry"])))
                forms = re.findall(FORM_RE, text)
                email_str = ", ".join(emails) if emails else "N/A"
                form_link = forms[0].rstrip(").,;") if forms else ""

                post_link = it["postHref"] or (f"https://www.linkedin.com/feed/update/{it['urn']}/" if it["urn"] else url)
                # Strict deduplication ID using normalized post_link + first 80 chars of text
                jid = hashlib.md5((post_link.lower().strip() + "|" + text[:80].lower().strip()).encode("utf-8")).hexdigest()
                if jid in existing_ids:
                    continue

                jobs.insert(0, {
                    "id": jid,
                    "source": "LinkedIn Feed",
                    "bucket": "LinkedIn Feed",
                    "work_mode": work_mode,
                    "portion": "Email Leads" if email_str != "N/A" else ("Form / Portal Apply" if form_link else "Post Only / DM"),
                    "sqa_track": detect_track(text),
                    "role": text.replace("\n", " ")[:110],
                    "company": "HR Feed Post (" + work_mode + ")",
                    "location": "Lahore, Pakistan" if work_mode == "Lahore On-site" else "Worldwide Remote",
                    "hr_name": it["posterName"] or "HR Post",
                    "hr_linkedin": it["profLink"],
                    "email": email_str,
                    "form_link": form_link,
                    "screenshot": "",
                    "post_date": datetime.now().strftime("%Y-%m-%d") + (f" ({it['relTime'][:12]})" if it["relTime"] else ""),
                    "post_link": post_link,
                    "apply_link": form_link or post_link,
                    "reference": f"LinkedIn Live Feed ({label})",
                    "status": "Pending",
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
                existing_ids.add(jid)
                added += 1
                kept += 1

            print(f"  [Added New] {label}: {kept}")

        browser.close()

    jobs.sort(key=lambda x: str(x.get("post_date", "")), reverse=True)
    save_jobs(jobs)
    print(f"Done! LinkedIn Feed New Added: {added} | Total Jobs: {len(jobs)}")

if __name__ == "__main__":
    main()
