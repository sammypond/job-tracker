import asyncio
import hashlib
import re
from playwright.async_api import async_playwright
from backend.models import JobListing

TITLES = [
    "solutions engineer", "sales engineer", "solutions architect",
    "solutions consultant", "gtm engineer", "technical consultant",
    "technical account manager", "pre-sales", "partner engineer",
    "developer advocate", "implementation engineer", "integration engineer",
]

BUILTIN_URLS = [
    "https://builtin.com/jobs/remote/sales-engineer",
    "https://builtin.com/jobs/remote/solutions-engineer",
    "https://builtin.com/jobs/remote/implementation-engineer",
    "https://builtin.com/jobs/remote/pre-sales",
]

def make_id(company: str, title: str) -> str:
    return hashlib.md5(f"{company.lower().strip()}{title.lower().strip()}".encode()).hexdigest()[:12]

def is_relevant(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in TITLES)

def parse_salary(text: str) -> tuple[str, bool]:
    if "$" in text:
        # Clean up salary text
        clean = re.sub(r'\s+', ' ', text).strip()
        return clean, True
    return "Not listed", False

async def scrape(pw) -> list[JobListing]:
    results = []
    seen = set()

    browser = await pw.chromium.launch(headless=True)
    context = await browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    try:
        for url in BUILTIN_URLS[:2]:
            page = await context.new_page()
            try:
                await page.goto(url, timeout=30000, wait_until="domcontentloaded")
                await page.wait_for_timeout(3000)

                # Scroll to load lazy content
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await page.wait_for_timeout(1500)

                cards = await page.query_selector_all("article[class*='job'], div[class*='job-card'], [data-id*='job']")
                if not cards:
                    cards = await page.query_selector_all("li[class*='job'], div[class*='JobCard']")

                for card in cards[:20]:
                    try:
                        title_el = await card.query_selector("h2, h3, [class*='job-title'], [class*='Title']")
                        company_el = await card.query_selector("[class*='company'], [class*='Company']")
                        location_el = await card.query_selector("[class*='location'], [class*='Location']")
                        salary_el = await card.query_selector("[class*='salary'], [class*='Salary'], [class*='compensation']")
                        link_el = await card.query_selector("a[href*='/job/']")

                        title = (await title_el.inner_text()).strip() if title_el else ""
                        company = (await company_el.inner_text()).strip() if company_el else ""
                        location_raw = (await location_el.inner_text()).strip() if location_el else "Remote"
                        salary_raw = (await salary_el.inner_text()).strip() if salary_el else ""
                        href = await link_el.get_attribute("href") if link_el else ""

                        if not title or not company or not is_relevant(title):
                            continue

                        uid = make_id(company, title)
                        if uid in seen:
                            continue
                        seen.add(uid)

                        salary, salary_listed = parse_salary(salary_raw)
                        location = location_raw or "Remote"
                        remote = "remote" in location.lower() or "remote" in title.lower()
                        full_url = f"https://builtin.com{href}" if href and href.startswith("/") else href or url

                        results.append(JobListing(
                            id=uid,
                            title=title,
                            company=company,
                            location=location,
                            remote=remote,
                            salary=salary,
                            posted="Recently",
                            source="BuiltIn",
                            url=full_url,
                            stage="Startup",
                            salary_listed=salary_listed,
                        ))
                    except Exception:
                        continue

            except Exception as e:
                print(f"[BuiltIn] Error on {url}: {e}")
            finally:
                await page.close()
                await asyncio.sleep(2)

    finally:
        await browser.close()

    print(f"[BuiltIn] Found {len(results)} jobs")
    return results
