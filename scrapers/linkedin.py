import asyncio
import hashlib
import random
from playwright.async_api import async_playwright
from backend.models import JobListing

TITLES = [
    "solutions engineer", "sales engineer", "solutions architect",
    "solutions consultant", "gtm engineer", "technical consultant",
    "technical account manager", "pre-sales", "partner engineer",
    "developer advocate", "implementation engineer", "integration engineer",
]

SEARCH_QUERIES = [
    ("solutions engineer", "United States"),
    ("sales engineer fintech", "United States"),
    ("pre-sales engineer startup", "United States"),
    ("implementation engineer saas", "United States"),
]

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]

def make_id(company: str, title: str) -> str:
    return hashlib.md5(f"{company.lower().strip()}{title.lower().strip()}".encode()).hexdigest()[:12]

def is_relevant(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in TITLES)

def parse_posted(text: str) -> str:
    t = text.lower()
    if "hour" in t or "just now" in t:
        return "Today"
    if "day" in t:
        return text.strip()
    if "week" in t:
        return text.strip()
    if "month" in t:
        return text.strip()
    return text.strip() or "Recently"

async def scrape(pw) -> list[JobListing]:
    results = []
    seen = set()

    browser = await pw.chromium.launch(headless=True)

    try:
        for query, location in SEARCH_QUERIES[:2]:  # limit to 2 queries
            ua = random.choice(USER_AGENTS)
            context = await browser.new_context(user_agent=ua)
            page = await context.new_page()

            # Use LinkedIn's public jobs search (no login required)
            encoded_query = query.replace(" ", "%20")
            encoded_loc = location.replace(" ", "%20")
            url = (
                f"https://www.linkedin.com/jobs/search/"
                f"?keywords={encoded_query}"
                f"&location={encoded_loc}"
                f"&f_TPR=r86400"   # last 24h
                f"&f_WT=2"         # remote
                f"&sortBy=DD"
            )

            try:
                await page.goto(url, timeout=35000, wait_until="domcontentloaded")
                # Random human-like delay
                await page.wait_for_timeout(random.randint(3000, 5000))

                # Scroll to load more
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
                await page.wait_for_timeout(1500)

                cards = await page.query_selector_all(".job-search-card, .jobs-search__results-list li, [class*='job-card']")

                for card in cards[:15]:
                    try:
                        title_el = await card.query_selector("h3.base-search-card__title, .job-card-list__title, h3")
                        company_el = await card.query_selector("h4.base-search-card__subtitle, .job-card-container__company-name, h4")
                        location_el = await card.query_selector(".job-search-card__location, .job-card-container__metadata-item")
                        posted_el = await card.query_selector("time, .job-search-card__listdate, [class*='date']")
                        link_el = await card.query_selector("a.base-card__full-link, a[href*='/jobs/view/']")

                        title = (await title_el.inner_text()).strip() if title_el else ""
                        company = (await company_el.inner_text()).strip() if company_el else ""
                        location = (await location_el.inner_text()).strip() if location_el else "Remote"
                        posted_raw = (await posted_el.inner_text()).strip() if posted_el else ""
                        href = await link_el.get_attribute("href") if link_el else ""

                        if not title or not company or not is_relevant(title):
                            continue

                        uid = make_id(company, title)
                        if uid in seen:
                            continue
                        seen.add(uid)

                        remote = any(w in (title + location).lower() for w in ["remote", "anywhere"])

                        results.append(JobListing(
                            id=uid,
                            title=title,
                            company=company,
                            location=location,
                            remote=remote,
                            salary="Not listed",
                            posted=parse_posted(posted_raw),
                            source="LinkedIn",
                            url=href or url,
                            stage="Unknown",
                            salary_listed=False,
                        ))
                    except Exception:
                        continue

            except Exception as e:
                print(f"[LinkedIn] Error on query '{query}': {e}")
            finally:
                await page.close()
                await context.close()
                # Polite delay between queries
                await asyncio.sleep(random.randint(4, 7))

    finally:
        await browser.close()

    print(f"[LinkedIn] Found {len(results)} jobs")
    return results
