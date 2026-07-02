import asyncio
import hashlib
import random
import re
from playwright.async_api import async_playwright
from backend.models import JobListing

TITLES = [
    "solutions engineer", "sales engineer", "solutions architect",
    "solutions consultant", "gtm engineer", "technical consultant",
    "technical account manager", "pre-sales", "partner engineer",
    "developer advocate", "implementation engineer", "integration engineer",
]

SEARCH_QUERIES = [
    "solutions engineer remote",
    "sales engineer startup remote",
    "pre-sales engineer remote",
    "implementation engineer saas remote",
]

def make_id(company: str, title: str) -> str:
    return hashlib.md5(f"{company.lower().strip()}{title.lower().strip()}".encode()).hexdigest()[:12]

def is_relevant(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in TITLES)

def parse_salary(text: str) -> tuple[str, bool]:
    if "$" in text:
        clean = re.sub(r'\s+', ' ', text).strip()
        return clean[:60], True
    return "Not listed", False

def parse_posted(text: str) -> str:
    t = text.lower().strip()
    if "just posted" in t or "today" in t:
        return "Today"
    if "day" in t:
        return text.strip()
    if "hour" in t:
        return "Today"
    return text.strip() or "Recently"

async def scrape(pw) -> list[JobListing]:
    results = []
    seen = set()

    browser = await pw.chromium.launch(headless=True)

    try:
        for query in SEARCH_QUERIES[:2]:
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            encoded = query.replace(" ", "+")
            url = f"https://www.indeed.com/jobs?q={encoded}&l=Remote&sc=0kf%3Aattr(DSQF7)%3B&sort=date&fromage=14"

            try:
                await page.goto(url, timeout=30000, wait_until="domcontentloaded")
                await page.wait_for_timeout(random.randint(2000, 4000))

                # Check for CAPTCHA
                content = await page.content()
                if "captcha" in content.lower() or "robot" in content.lower():
                    print(f"[Indeed] CAPTCHA detected for '{query}' — skipping")
                    await page.close()
                    await context.close()
                    continue

                cards = await page.query_selector_all("div.job_seen_beacon, .jobsearch-ResultsList li[class*='job']")

                for card in cards[:15]:
                    try:
                        title_el = await card.query_selector("h2.jobTitle span, [class*='jobTitle'] a, h2 a")
                        company_el = await card.query_selector("[data-testid='company-name'], .companyName")
                        location_el = await card.query_selector("[data-testid='text-location'], .companyLocation")
                        salary_el = await card.query_selector("[class*='salary'], [data-testid='attribute_snippet_testid']")
                        posted_el = await card.query_selector("[data-testid='myJobsStateDate'], span[class*='date']")
                        link_el = await card.query_selector("h2.jobTitle a, a[id*='job_']")

                        title = (await title_el.inner_text()).strip() if title_el else ""
                        company = (await company_el.inner_text()).strip() if company_el else ""
                        location = (await location_el.inner_text()).strip() if location_el else "Remote"
                        salary_raw = (await salary_el.inner_text()).strip() if salary_el else ""
                        posted_raw = (await posted_el.inner_text()).strip() if posted_el else ""
                        href = await link_el.get_attribute("href") if link_el else ""

                        if not title or not company or not is_relevant(title):
                            continue

                        uid = make_id(company, title)
                        if uid in seen:
                            continue
                        seen.add(uid)

                        salary, salary_listed = parse_salary(salary_raw)
                        remote = "remote" in (location + title).lower()
                        full_url = f"https://www.indeed.com{href}" if href and href.startswith("/") else href or url

                        results.append(JobListing(
                            id=uid,
                            title=title,
                            company=company,
                            location=location,
                            remote=remote,
                            salary=salary,
                            posted=parse_posted(posted_raw),
                            source="Indeed",
                            url=full_url,
                            stage="Unknown",
                            salary_listed=salary_listed,
                        ))
                    except Exception:
                        continue

            except Exception as e:
                print(f"[Indeed] Error on '{query}': {e}")
            finally:
                await page.close()
                await context.close()
                await asyncio.sleep(random.randint(3, 6))

    finally:
        await browser.close()

    print(f"[Indeed] Found {len(results)} jobs")
    return results
