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

def make_id(company: str, title: str) -> str:
    return hashlib.md5(f"{company.lower().strip()}{title.lower().strip()}".encode()).hexdigest()[:12]

def is_relevant(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in TITLES)

def parse_salary(text: str) -> tuple[str, bool]:
    if "$" in text or "k" in text.lower():
        return text.strip(), True
    return "Not listed", False

async def scrape(pw) -> list[JobListing]:
    results = []
    seen = set()

    browser = await pw.chromium.launch(headless=True)
    context = await browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    try:
        page = await context.new_page()
        # YC Work at a Startup — filter by role type
        url = "https://www.workatastartup.com/jobs?role=sales-engineer&role=solutions-engineer&remote=yes"
        try:
            await page.goto(url, timeout=30000, wait_until="networkidle")
            await page.wait_for_timeout(3000)

            job_rows = await page.query_selector_all(".job-name, [class*='JobRow'], div[class*='job-row']")

            # Try alternate selectors if nothing found
            if not job_rows:
                job_rows = await page.query_selector_all("div.company-jobs-container, div[class*='listing']")

            # Grab all links that look like job postings
            all_links = await page.query_selector_all("a[href*='/jobs/']")

            for link in all_links[:40]:
                try:
                    text = (await link.inner_text()).strip()
                    href = await link.get_attribute("href")

                    if not text or not href or not is_relevant(text):
                        continue

                    # Try to get parent card context
                    parent = await link.evaluate_handle("el => el.closest('[class*=\"job\"]') || el.parentElement")
                    parent_text = ""
                    try:
                        parent_text = await parent.evaluate("el => el.innerText")
                    except Exception:
                        pass

                    company = ""
                    location = "Remote"
                    salary = "Not listed"
                    salary_listed = False

                    # Parse parent text for company/location hints
                    lines = [l.strip() for l in parent_text.split("\n") if l.strip()]
                    if len(lines) > 1:
                        company = lines[1] if lines[1] != text else (lines[2] if len(lines) > 2 else "")
                    for line in lines:
                        if "$" in line or "k–" in line.lower():
                            salary = line
                            salary_listed = True
                        if any(loc in line.lower() for loc in ["remote", "new york", "san francisco", "austin", "seattle", "portland"]):
                            location = line

                    uid = make_id(company or text, text)
                    if uid in seen:
                        continue
                    seen.add(uid)

                    full_url = f"https://www.workatastartup.com{href}" if href.startswith("/") else href

                    results.append(JobListing(
                        id=uid,
                        title=text,
                        company=company or "YC Startup",
                        location=location,
                        remote="remote" in location.lower(),
                        salary=salary,
                        posted="Recently",
                        source="YC Work at a Startup",
                        url=full_url,
                        stage="YC-Backed",
                        salary_listed=salary_listed,
                    ))
                except Exception:
                    continue

        except Exception as e:
            print(f"[YC] Scrape error: {e}")
        finally:
            await page.close()

    finally:
        await browser.close()

    print(f"[YC] Found {len(results)} jobs")
    return results
