import asyncio
import hashlib
import re
from playwright.async_api import async_playwright
from backend.models import JobListing

TITLES = [
    "solutions engineer", "sales engineer", "solutions architect",
    "solutions consultant", "gtm engineer", "technical consultant",
    "technical account manager", "pre-sales engineer", "partner engineer",
    "developer advocate", "implementation engineer", "integration engineer",
]

SEARCH_TERMS = [
    "solutions engineer", "sales engineer", "pre-sales",
    "implementation engineer", "integration engineer",
]

def make_id(company: str, title: str) -> str:
    return hashlib.md5(f"{company.lower().strip()}{title.lower().strip()}".encode()).hexdigest()[:12]

def is_relevant(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in TITLES)

async def scrape(pw) -> list[JobListing]:
    results = []
    seen = set()

    browser = await pw.chromium.launch(headless=True)
    context = await browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    try:
        for term in SEARCH_TERMS[:2]:  # limit to avoid rate limits
            page = await context.new_page()
            url = f"https://wellfound.com/jobs?q={term.replace(' ', '+')}&remote=true"
            try:
                await page.goto(url, timeout=30000, wait_until="domcontentloaded")
                await page.wait_for_timeout(3000)

                cards = await page.query_selector_all("[class*='JobListing']")
                if not cards:
                    cards = await page.query_selector_all("div[data-test='JobListing']")
                if not cards:
                    # fallback: try to grab any job-looking divs
                    cards = await page.query_selector_all("div[class*='job']")

                for card in cards[:20]:
                    try:
                        title_el = await card.query_selector("a[class*='title'], h2, [class*='JobTitle']")
                        company_el = await card.query_selector("[class*='Company'], [class*='company']")
                        location_el = await card.query_selector("[class*='location'], [class*='Location']")
                        salary_el = await card.query_selector("[class*='salary'], [class*='compensation'], [class*='Salary']")
                        link_el = await card.query_selector("a[href*='/jobs/']")

                        title = (await title_el.inner_text()).strip() if title_el else ""
                        company = (await company_el.inner_text()).strip() if company_el else ""
                        location = (await location_el.inner_text()).strip() if location_el else "Remote"
                        salary_raw = (await salary_el.inner_text()).strip() if salary_el else ""
                        href = await link_el.get_attribute("href") if link_el else ""

                        if not title or not company or not is_relevant(title):
                            continue

                        uid = make_id(company, title)
                        if uid in seen:
                            continue
                        seen.add(uid)

                        salary = salary_raw if salary_raw and "$" in salary_raw else "Not listed"
                        link = f"https://wellfound.com{href}" if href and href.startswith("/") else href or url
                        remote = "remote" in location.lower() or "remote" in title.lower()

                        results.append(JobListing(
                            id=uid,
                            title=title,
                            company=company,
                            location=location or "Remote",
                            remote=remote,
                            salary=salary,
                            posted="Recently",
                            source="Wellfound",
                            url=link,
                            stage="Startup",
                            salary_listed=salary != "Not listed",
                        ))
                    except Exception:
                        continue

                await page.close()
                await asyncio.sleep(2)

            except Exception as e:
                print(f"[Wellfound] Error on term '{term}': {e}")
                await page.close()

    finally:
        await browser.close()

    print(f"[Wellfound] Found {len(results)} jobs")
    return results
