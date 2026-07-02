"""
Greenhouse & Lever scraper.
Targets known startup companies' job boards directly — these are public-facing
and reliable since they don't have anti-scraping measures.
Add more companies to GREENHOUSE_COMPANIES or LEVER_COMPANIES as needed.
"""

import asyncio
import hashlib
import httpx
from bs4 import BeautifulSoup
from backend.models import JobListing

TITLES = [
    "solutions engineer", "sales engineer", "solutions architect",
    "solutions consultant", "gtm engineer", "technical consultant",
    "technical account manager", "pre-sales", "partner engineer",
    "developer advocate", "implementation engineer", "integration engineer",
]

# Greenhouse job boards: https://boards.greenhouse.io/{slug}
GREENHOUSE_COMPANIES = [
    ("stripe", "Stripe", "Series Unknown / Public"),
    ("brex", "Brex", "Series D"),
    ("rippling", "Rippling", "Series F"),
    ("ramp", "Ramp", "Series D"),
    ("retool", "Retool", "Series C"),
    ("figma", "Figma", "Acquired/Public"),
    ("loom", "Loom", "Acquired"),
    ("mercury", "Mercury", "Series C"),
    ("runway", "Runway", "Series C"),
    ("lattice", "Lattice", "Series F"),
    ("gusto", "Gusto", "Series E"),
    ("carta", "Carta", "Series G"),
    ("plaid", "Plaid", "Series D"),
    ("modern-treasury", "Modern Treasury", "Series C"),
    ("checkr", "Checkr", "Series E"),
    ("branchapp", "Branch", "Series C"),
    ("finix", "Finix", "Series C"),
    ("highnote", "Highnote", "Series B"),
    ("lithic", "Lithic", "Series C"),
    ("unit", "Unit", "Series C"),
    ("column", "Column", "Series B"),
    ("synctera", "Synctera", "Series B"),
    ("routable", "Routable", "Series B"),
    ("trolley", "Trolley", "Series B"),
    ("paysign", "Paysign", "Public"),
    ("adyen", "Adyen", "Public"),
    ("samsara", "Samsara", "Public"),
    ("verkada", "Verkada", "Series D"),
    ("motive", "Motive", "Series C"),
    ("toast", "Toast", "Public"),
    ("klaviyo", "Klaviyo", "Public"),
    ("postman", "Postman", "Series D"),
    ("ngrok", "ngrok", "Series A"),
    ("stytch", "Stytch", "Series B"),
    ("workos", "WorkOS", "Series B"),
    ("merge", "Merge", "Series B"),
    ("apideck", "Apideck", "Series A"),
    ("codat", "Codat", "Series B"),
    ("finch-api", "Finch", "Series B"),
    ("ashby", "Ashby", "Series C"),
    ("rippling", "Rippling", "Series F"),
    ("deel", "Deel", "Series D"),
    ("remote", "Remote", "Series C"),
    ("justworks", "Justworks", "Public"),
    ("leapsome", "Leapsome", "Series A"),
    ("payhawk", "Payhawk", "Series B"),
    ("airwallex", "Airwallex", "Series E"),
    ("rapyd", "Rapyd", "Series E"),
]

# Lever job boards: https://jobs.lever.co/{slug}
LEVER_COMPANIES = [
    ("easypost", "EasyPost", "Series B"),
    ("shipbob", "ShipBob", "Series E"),
    ("flexport", "Flexport", "Series E"),
    ("shipstation", "ShipStation", "Acquired"),
    ("narvar", "Narvar", "Series D"),
    ("loop", "Loop Returns", "Series B"),
    ("gorgias", "Gorgias", "Series C"),
    ("rechargepayments", "Recharge", "Series B"),
    ("avalara", "Avalara", "Acquired"),
    ("taxjar", "TaxJar", "Acquired"),
    ("yotpo", "Yotpo", "Series F"),
    ("attentive", "Attentive", "Series E"),
    ("sendbird", "Sendbird", "Series C"),
    ("intercom", "Intercom", "Series D"),
    ("front", "Front", "Series D"),
    ("mixpanel", "Mixpanel", "Series C"),
    ("segment", "Segment", "Acquired"),
    ("heap", "Heap", "Acquired"),
    ("amplitude", "Amplitude", "Public"),
    ("pendo", "Pendo", "Series F"),
    ("launchdarkly", "LaunchDarkly", "Series D"),
    ("datadog", "Datadog", "Public"),
    ("newrelic", "New Relic", "Public"),
    ("grafana-labs", "Grafana Labs", "Series D"),
]

def make_id(company: str, title: str) -> str:
    return hashlib.md5(f"{company.lower().strip()}{title.lower().strip()}".encode()).hexdigest()[:12]

def is_relevant(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in TITLES)

async def scrape_greenhouse(client: httpx.AsyncClient, slug: str, company: str, stage: str, seen: set) -> list[JobListing]:
    results = []
    try:
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
        resp = await client.get(url, timeout=10)
        if resp.status_code != 200:
            return results

        data = resp.json()
        jobs = data.get("jobs", [])

        for job in jobs:
            title = job.get("title", "").strip()
            if not is_relevant(title):
                continue

            uid = make_id(company, title)
            if uid in seen:
                continue
            seen.add(uid)

            location_data = job.get("location", {})
            location = location_data.get("name", "Remote") if location_data else "Remote"
            job_url = job.get("absolute_url", f"https://boards.greenhouse.io/{slug}")
            updated = job.get("updated_at", "")
            posted = "Recently"
            if updated:
                try:
                    from datetime import datetime, timezone
                    dt = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                    delta = datetime.now(timezone.utc) - dt
                    days = delta.days
                    if days == 0:
                        posted = "Today"
                    elif days == 1:
                        posted = "1 day ago"
                    elif days < 30:
                        posted = f"{days} days ago"
                    else:
                        posted = f"{days // 30} month(s) ago"
                except Exception:
                    posted = "Recently"

            remote = "remote" in location.lower() or "remote" in title.lower()

            results.append(JobListing(
                id=uid,
                title=title,
                company=company,
                location=location,
                remote=remote,
                salary="Not listed",
                posted=posted,
                source="Greenhouse",
                url=job_url,
                stage=stage,
                salary_listed=False,
            ))

    except Exception as e:
        print(f"[Greenhouse] Error for {company}: {e}")

    return results


async def scrape_lever(client: httpx.AsyncClient, slug: str, company: str, stage: str, seen: set) -> list[JobListing]:
    results = []
    try:
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        resp = await client.get(url, timeout=10)
        if resp.status_code != 200:
            return results

        jobs = resp.json()

        for job in jobs:
            title = job.get("text", "").strip()
            if not is_relevant(title):
                continue

            uid = make_id(company, title)
            if uid in seen:
                continue
            seen.add(uid)

            categories = job.get("categories", {})
            location = categories.get("location", "Remote") or "Remote"
            job_url = job.get("hostedUrl", f"https://jobs.lever.co/{slug}")

            created_ts = job.get("createdAt", 0)
            posted = "Recently"
            if created_ts:
                try:
                    from datetime import datetime, timezone
                    dt = datetime.fromtimestamp(created_ts / 1000, tz=timezone.utc)
                    delta = datetime.now(timezone.utc) - dt
                    days = delta.days
                    if days == 0:
                        posted = "Today"
                    elif days == 1:
                        posted = "1 day ago"
                    elif days < 30:
                        posted = f"{days} days ago"
                    else:
                        posted = f"{days // 30} month(s) ago"
                except Exception:
                    posted = "Recently"

            remote = "remote" in location.lower() or "remote" in title.lower()

            results.append(JobListing(
                id=uid,
                title=title,
                company=company,
                location=location,
                remote=remote,
                salary="Not listed",
                posted=posted,
                source="Lever",
                url=job_url,
                stage=stage,
                salary_listed=False,
            ))

    except Exception as e:
        print(f"[Lever] Error for {company}: {e}")

    return results


async def scrape(pw=None) -> list[JobListing]:
    """pw is unused here — we use httpx directly since Greenhouse/Lever have real APIs."""
    results = []
    seen = set()

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; job-aggregator/1.0)",
        "Accept": "application/json",
    }

    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        # Run Greenhouse scrapes concurrently in batches
        gh_tasks = [
            scrape_greenhouse(client, slug, company, stage, seen)
            for slug, company, stage in GREENHOUSE_COMPANIES
        ]

        lever_tasks = [
            scrape_lever(client, slug, company, stage, seen)
            for slug, company, stage in LEVER_COMPANIES
        ]

        all_tasks = gh_tasks + lever_tasks

        # Process in batches of 10 to avoid hammering
        batch_size = 10
        for i in range(0, len(all_tasks), batch_size):
            batch = all_tasks[i:i + batch_size]
            batch_results = await asyncio.gather(*batch, return_exceptions=True)
            for r in batch_results:
                if isinstance(r, list):
                    results.extend(r)
            await asyncio.sleep(0.5)

    print(f"[Greenhouse/Lever] Found {len(results)} jobs")
    return results
