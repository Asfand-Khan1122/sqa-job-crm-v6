import hashlib
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import quote_plus
import requests
from bs4 import BeautifulSoup

DATA_FILE = os.path.join("data", "jobs.json")
CONFIG_FILE = "config.json"
EMAIL_REGEX = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
LINKEDIN_PROFILE_REGEX = r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[a-zA-Z0-9\-_%]+"
FORM_LINK_REGEX = (
    r"https?://(?:docs\.google\.com/forms|forms\.gle|typeform\.com|tally\.so|"
    r"airtable\.com/app|jobs\.lever\.co|boards\.greenhouse\.io|"
    r"jobs\.ashbyhq\.com|apply\.workable\.com)[^\s\"'<>]+"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_existing_jobs():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []


def save_jobs(jobs):
    os.makedirs("data", exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)


def make_job_id(source, title, company, link):
    raw = f"{source}|{title.strip().lower()}|{company.strip().lower()}|{link.strip()}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def is_true_sqa_title(title, cfg):
    low = f" {title.lower().strip()} "
    if any(bad in low for bad in cfg["strict_title_exclude"]):
        return False
    for inc in cfg["strict_title_include"]:
        pattern = rf"\b{re.escape(inc.strip())}\b" if len(inc.strip()) <= 3 else re.escape(inc.strip())
        if re.search(pattern, low):
            return True
    return False


def is_excluded_india(text, email="", exclude_terms=None):
    terms = exclude_terms or ["india", "bangalore", "bengaluru", "hyderabad", "pune", "noida", "gurgaon", "mumbai", "chennai", "delhi"]
    low_text = (text or "").lower()
    if any(re.search(rf"\b{re.escape(t)}\b", low_text) for t in terms):
        return True
    if email and email.lower().endswith(".in"):
        return True
    return False


def extract_emails(text):
    if not text:
        return []
    emails = re.findall(EMAIL_REGEX, text)
    ignore = ["sentry.io", "example.com", "wixpress.com", ".png", ".jpg", ".svg", "email@"]
    cleaned = [e for e in set(emails) if not any(term in e.lower() for term in ignore)]
    return sorted(cleaned)


def extract_form_link(text):
    if not text:
        return ""
    match = re.search(FORM_LINK_REGEX, text, re.IGNORECASE)
    return match.group(0).rstrip(").,;") if match else ""


def extract_linkedin_profile(text):
    if not text:
        return ""
    match = re.search(LINKEDIN_PROFILE_REGEX, text)
    return match.group(0) if match else ""


def extract_hr_name(text):
    if not text:
        return "Not Mentioned"
    patterns = [
        r"(?:HR|Recruiter|Contact|Hiring Manager|Posted by)[:\-\s]+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).strip()
    return "Not Mentioned"


def detect_sqa_track(title, description=""):
    text = f"{title} {description}".lower()
    tracks = []
    if any(w in text for w in ["playwright", "selenium", "cypress", "pytest", "automation", "sdet"]):
        tracks.append("Automation")
    if any(w in text for w in ["api", "postman", "rest", "graphql"]):
        tracks.append("API Testing")
    if any(w in text for w in ["jmeter", "load", "performance"]):
        tracks.append("JMeter/Load")
    if any(w in text for w in ["sql", "ssms", "database"]):
        tracks.append("SQL/DB")
    if any(w in text for w in ["manual", "functional", "regression"]):
        tracks.append("Manual QA")
    return ", ".join(tracks[:3]) if tracks else "General SQA"


def classify_portion(email, apply_link, post_link="", form_link=""):
    if email and email != "N/A":
        return "Email Leads"
    if form_link:
        return "Form / Portal Apply"
    if apply_link and apply_link != post_link:
        return "Form / Portal Apply"
    return "Post Only / DM"


def scrape_rozee(cfg):
    results = []
    city_code = cfg["rozee_city_code"]
    excl = cfg["exclude_terms"]
    for kw in cfg["search_keywords"][:5]:
        url = f"https://www.rozee.pk/job/jsearch/q/{quote_plus(kw)}/fc/{city_code}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for card in soup.select(".job"):
                title_el = card.select_one("h3 a")
                company_el = card.select_one(".cname a")
                date_el = card.select_one(".float-left") or card.select_one(".date")
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                if not is_true_sqa_title(title, cfg):
                    continue
                company = company_el.get_text(strip=True) if company_el else "Unknown Company"
                post_link = title_el.get("href", "").strip()
                if post_link.startswith("//"):
                    post_link = "https:" + post_link
                elif post_link.startswith("/"):
                    post_link = "https://www.rozee.pk" + post_link
                full_text = card.get_text(" ", strip=True)
                emails = extract_emails(full_text)
                email_str = ", ".join(emails) if emails else "N/A"
                if is_excluded_india(full_text, email_str, excl):
                    continue
                form_link = extract_form_link(full_text)
                is_rem = "remote" in full_text.lower() or "wfh" in full_text.lower()
                results.append({
                    "id": make_job_id("Rozee.pk", title, company, post_link),
                    "source": "Rozee.pk",
                    "bucket": "Rozee.pk",
                    "work_mode": "Remote" if is_rem else "Lahore On-site",
                    "portion": classify_portion(email_str, post_link, post_link, form_link),
                    "sqa_track": detect_sqa_track(title, full_text),
                    "role": title,
                    "company": company,
                    "location": "Lahore, Pakistan",
                    "hr_name": extract_hr_name(full_text),
                    "hr_linkedin": extract_linkedin_profile(full_text),
                    "email": email_str,
                    "form_link": form_link,
                    "screenshot": "",
                    "post_date": date_el.get_text(strip=True) if date_el else datetime.now().strftime("%Y-%m-%d"),
                    "post_link": post_link,
                    "apply_link": post_link,
                    "reference": f"Rozee.pk ({kw}, Lahore)",
                    "status": "Pending",
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
        except Exception as e:
            print(f"[Rozee Error] '{kw}': {e}")
    return results


def scrape_indeed_pk(cfg):
    results = []
    excl = cfg["exclude_terms"]
    for kw in cfg["search_keywords"][:4]:
        url = f"https://pk.indeed.com/rss?q={quote_plus(kw)}&l={quote_plus(cfg['local_city'])}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "xml")
            for item in soup.find_all("item"):
                title = item.title.get_text(strip=True) if item.title else ""
                if not is_true_sqa_title(title, cfg):
                    continue
                link = item.link.get_text(strip=True) if item.link else ""
                desc = BeautifulSoup(item.description.get_text(), "html.parser").get_text(" ", strip=True) if item.description else ""
                pub_date = item.pubDate.get_text(strip=True) if item.pubDate else datetime.now().strftime("%Y-%m-%d")
                emails = extract_emails(desc)
                email_str = ", ".join(emails) if emails else "N/A"
                if is_excluded_india(f"{title} {desc}", email_str, excl):
                    continue
                form_link = extract_form_link(desc)
                is_rem = "remote" in f"{title} {desc}".lower()
                results.append({
                    "id": make_job_id("Indeed", title, "Indeed Listing", link),
                    "source": "Indeed",
                    "bucket": "Indeed",
                    "work_mode": "Remote" if is_rem else "Lahore On-site",
                    "portion": classify_portion(email_str, link, link, form_link),
                    "sqa_track": detect_sqa_track(title, desc),
                    "role": title,
                    "company": "See Listing",
                    "location": "Lahore, Pakistan",
                    "hr_name": extract_hr_name(desc),
                    "hr_linkedin": extract_linkedin_profile(desc),
                    "email": email_str,
                    "form_link": form_link,
                    "screenshot": "",
                    "post_date": pub_date[:16],
                    "post_link": link,
                    "apply_link": link,
                    "reference": f"Indeed PK RSS ({kw}, Lahore)",
                    "status": "Pending",
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
        except Exception as e:
            print(f"[Indeed Error] '{kw}': {e}")
    return results


def scrape_linkedin_guest(cfg, location_query, is_remote_search=False):
    results = []
    excl = cfg["exclude_terms"]
    remote_flag = "&f_WT=2" if is_remote_search else "&f_WT=1"
    for kw in cfg["search_keywords"][:5]:
        url = (
            f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
            f"?keywords={quote_plus(kw)}&location={quote_plus(location_query)}{remote_flag}&start=0"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for card in soup.select("li"):
                title_el = card.select_one("h3.base-search-card__title")
                company_el = card.select_one("h4.base-search-card__subtitle")
                link_el = card.select_one("a.base-card__full-link")
                date_el = card.select_one("time")
                loc_el = card.select_one(".job-search-card__location")
                if not title_el or not link_el:
                    continue
                title = title_el.get_text(strip=True)
                if not is_true_sqa_title(title, cfg):
                    continue
                company = company_el.get_text(strip=True) if company_el else "Unknown Company"
                loc_text = loc_el.get_text(strip=True) if loc_el else location_query
                post_link = link_el.get("href", "").split("?")[0].strip()
                full_text = f"{title} {company} {loc_text} {card.get_text(' ', strip=True)}"
                emails = extract_emails(full_text)
                email_str = ", ".join(emails) if emails else "N/A"
                if is_excluded_india(full_text, email_str, excl):
                    continue
                form_link = extract_form_link(full_text)
                bucket = "LinkedIn Jobs"
                work_mode = "Remote" if is_remote_search else "Lahore On-site"
                ref = f"LinkedIn {'Remote' if is_remote_search else 'On-site'} ({kw}, {location_query})"
                results.append({
                    "id": make_job_id("LinkedIn Jobs", title, company, post_link),
                    "source": "LinkedIn Jobs",
                    "bucket": bucket,
                    "work_mode": work_mode,
                    "portion": classify_portion(email_str, post_link, post_link, form_link),
                    "sqa_track": detect_sqa_track(title, full_text),
                    "role": title,
                    "company": company,
                    "location": loc_text,
                    "hr_name": extract_hr_name(full_text),
                    "hr_linkedin": extract_linkedin_profile(full_text),
                    "email": email_str,
                    "form_link": form_link,
                    "screenshot": "",
                    "post_date": date_el.get("datetime") if date_el and date_el.get("datetime") else datetime.now().strftime("%Y-%m-%d"),
                    "post_link": post_link,
                    "apply_link": post_link,
                    "reference": ref,
                    "status": "Pending",
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
        except Exception as e:
            print(f"[LinkedIn Error] '{kw}' ({location_query}): {e}")
    return results


def scrape_linkedin_feed_dorks(cfg):
    """
    Uses DuckDuckGo HTML search to discover public LinkedIn feed posts (site:linkedin.com/posts)
    for SQA/QA hiring in Lahore without requiring LinkedIn login.
    """
    results = []
    excl = cfg["exclude_terms"]
    queries = [
        'site:linkedin.com/posts "Lahore" "SQA" ("gmail.com" OR "cv" OR "resume")',
        'site:linkedin.com/posts "Lahore" "QA Engineer" ("apply" OR "forms.gle" OR "docs.google.com/forms")',
        'site:linkedin.com/posts "Lahore" ("SQA" OR "QA Engineer") ("DM" OR "inbox" OR "comment interested")',
    ]
    for q in queries:
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(q)}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for res in soup.select(".result"):
                a = res.select_one("a.result__a")
                snip_el = res.select_one(".result__snippet")
                if not a:
                    continue
                title = a.get_text(strip=True)
                link = a.get("href", "").strip()
                snippet = snip_el.get_text(" ", strip=True) if snip_el else ""
                if "linkedin.com/posts" not in link and "linkedin.com/feed" not in link:
                    continue
                combined = f"{title} {snippet}"
                emails = extract_emails(combined)
                email_str = ", ".join(emails) if emails else "N/A"
                if is_excluded_india(combined, email_str, excl):
                    continue
                form_link = extract_form_link(combined)
                results.append({
                    "id": make_job_id("LinkedIn Feed", title, "HR Post", link),
                    "source": "LinkedIn Feed",
                    "bucket": "LinkedIn Feed",
                    "work_mode": "Lahore On-site",
                    "portion": classify_portion(email_str, link, link, form_link),
                    "sqa_track": detect_sqa_track(title, snippet),
                    "role": title[:95],
                    "company": "HR Feed Post (Lahore)",
                    "location": "Lahore, Pakistan",
                    "hr_name": extract_hr_name(combined),
                    "hr_linkedin": extract_linkedin_profile(combined),
                    "email": email_str,
                    "form_link": form_link,
                    "screenshot": "",
                    "post_date": datetime.now().strftime("%Y-%m-%d"),
                    "post_link": link,
                    "apply_link": form_link or link,
                    "reference": f"LinkedIn Feed Dork | {q[:45]}...",
                    "status": "Pending",
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                })
        except Exception as e:
            print(f"[LinkedIn Feed Dork Error]: {e}")
    return results


def scrape_remoteok(cfg):
    results = []
    url = "https://remoteok.com/api"
    excl = cfg["exclude_terms"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return results
        for item in resp.json()[1:]:
            title = item.get("position", "")
            if not is_true_sqa_title(title, cfg):
                continue
            company = item.get("company", "Unknown Company")
            desc = BeautifulSoup(item.get("description", ""), "html.parser").get_text(" ", strip=True)
            loc = item.get("location", "Worldwide Remote") or "Worldwide Remote"
            emails = extract_emails(desc)
            email_str = ", ".join(emails) if emails else "N/A"
            if is_excluded_india(f"{title} {loc} {desc}", email_str, excl):
                continue
            post_link = item.get("url", "")
            apply_link = item.get("apply_url") or post_link
            form_link = extract_form_link(f"{desc} {apply_link}")
            results.append({
                "id": make_job_id("RemoteOK", title, company, post_link),
                "source": "RemoteOK",
                "bucket": "Worldwide Remote",
                "work_mode": "Remote",
                "portion": classify_portion(email_str, apply_link, post_link, form_link),
                "sqa_track": detect_sqa_track(title, desc),
                "role": title,
                "company": company,
                "location": loc,
                "hr_name": extract_hr_name(desc),
                "hr_linkedin": extract_linkedin_profile(desc),
                "email": email_str,
                "form_link": form_link,
                "screenshot": "",
                "post_date": (item.get("date") or datetime.now().isoformat())[:10],
                "post_link": post_link,
                "apply_link": apply_link,
                "reference": "RemoteOK API (Worldwide Remote)",
                "status": "Pending",
                "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
    except Exception as e:
        print(f"[RemoteOK Error]: {e}")
    return results


def scrape_remotive(cfg):
    results = []
    url = "https://remotive.com/api/remote-jobs?category=qa"
    excl = cfg["exclude_terms"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return results
        for item in resp.json().get("jobs", []):
            title = item.get("title", "")
            if not is_true_sqa_title(title, cfg):
                continue
            company = item.get("company_name", "Unknown Company")
            loc = item.get("candidate_required_location", "Worldwide") or "Worldwide"
            desc = BeautifulSoup(item.get("description", ""), "html.parser").get_text(" ", strip=True)
            emails = extract_emails(desc)
            email_str = ", ".join(emails) if emails else "N/A"
            if is_excluded_india(f"{title} {loc} {desc}", email_str, excl):
                continue
            post_link = item.get("url", "")
            form_link = extract_form_link(desc)
            results.append({
                "id": make_job_id("Remotive", title, company, post_link),
                "source": "Remotive",
                "bucket": "Worldwide Remote",
                "work_mode": "Remote",
                "portion": classify_portion(email_str, post_link, post_link, form_link),
                "sqa_track": detect_sqa_track(title, desc),
                "role": title,
                "company": company,
                "location": loc,
                "hr_name": extract_hr_name(desc),
                "hr_linkedin": extract_linkedin_profile(desc),
                "email": email_str,
                "form_link": form_link,
                "screenshot": "",
                "post_date": (item.get("publication_date") or datetime.now().isoformat())[:10],
                "post_link": post_link,
                "apply_link": post_link,
                "reference": "Remotive QA API",
                "status": "Pending",
                "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
    except Exception as e:
        print(f"[Remotive Error]: {e}")
    return results


def scrape_arbeitnow(cfg):
    results = []
    url = "https://www.arbeitnow.com/api/job-board-api"
    excl = cfg["exclude_terms"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return results
        for item in resp.json().get("data", []):
            title = item.get("title", "")
            if not is_true_sqa_title(title, cfg):
                continue
            company = item.get("company_name", "Unknown Company")
            loc = item.get("location", "Remote") or "Remote"
            desc = BeautifulSoup(item.get("description", ""), "html.parser").get_text(" ", strip=True)
            emails = extract_emails(desc)
            email_str = ", ".join(emails) if emails else "N/A"
            if is_excluded_india(f"{title} {loc} {desc}", email_str, excl):
                continue
            post_link = item.get("url", "")
            form_link = extract_form_link(desc)
            created = item.get("created_at")
            post_date = datetime.fromtimestamp(created, tz=timezone.utc).strftime("%Y-%m-%d") if created else datetime.now().strftime("%Y-%m-%d")
            is_rem = bool(item.get("remote", False))
            results.append({
                "id": make_job_id("Arbeitnow", title, company, post_link),
                "source": "Arbeitnow",
                "bucket": "Worldwide Remote" if is_rem else "On-site",
                "work_mode": "Remote" if is_rem else "On-site",
                "portion": classify_portion(email_str, post_link, post_link, form_link),
                "sqa_track": detect_sqa_track(title, desc),
                "role": title,
                "company": company,
                "location": loc,
                "hr_name": extract_hr_name(desc),
                "hr_linkedin": extract_linkedin_profile(desc),
                "email": email_str,
                "form_link": form_link,
                "screenshot": "",
                "post_date": post_date,
                "post_link": post_link,
                "apply_link": post_link,
                "reference": "Arbeitnow Job Board API",
                "status": "Pending",
                "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
    except Exception as e:
        print(f"[Arbeitnow Error]: {e}")
    return results


def main():
    cfg = load_config()
    sources = cfg.get("sources", {})
    existing_jobs = load_existing_jobs()
    existing_ids = {j["id"] for j in existing_jobs}

    fetched = []
    if sources.get("rozee", True):
        fetched.extend(scrape_rozee(cfg))
    if sources.get("indeed", True):
        fetched.extend(scrape_indeed_pk(cfg))
    if sources.get("linkedin_onsite_lahore", True):
        fetched.extend(scrape_linkedin_guest(cfg, "Lahore, Pakistan", is_remote_search=False))
    if sources.get("linkedin_remote", True):
        fetched.extend(scrape_linkedin_guest(cfg, "Worldwide", is_remote_search=True))
    if sources.get("linkedin_feed", True):
        fetched.extend(scrape_linkedin_feed_dorks(cfg))
    if sources.get("remoteok", True):
        fetched.extend(scrape_remoteok(cfg))
    if sources.get("remotive", True):
        fetched.extend(scrape_remotive(cfg))
    if sources.get("arbeitnow", True):
        fetched.extend(scrape_arbeitnow(cfg))

    added = 0
    for job in fetched:
        if job["id"] not in existing_ids:
            existing_jobs.insert(0, job)
            existing_ids.add(job["id"])
            added += 1

    existing_jobs.sort(key=lambda x: str(x.get("post_date", "")), reverse=True)
    save_jobs(existing_jobs)
    print(f"Done! True SQA Added: {added} | Total Clean SQA Jobs: {len(existing_jobs)}")


if __name__ == "__main__":
    main()
