import asyncio
import traceback
from datetime import datetime, timezone
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from playwright.async_api import async_playwright

from backend.models import JobListing
from backend.dedup import deduplicate, sort_listings, filter_us_remote

# Import all scrapers
from scrapers import wellfound, yc, linkedin, builtin, greenhouse_lever, indeed

# ── In-memory state ──────────────────────────────────────────────────────────
_cache: dict = {
    "jobs": [],
    "last_refreshed": None,
    "is_scraping": False,
    "errors": [],
    "counts": {},
}


async def run_all_scrapers() -> dict:
    """Run all scrapers concurrently, collect results, deduplicate."""
    global _cache
    _cache["is_scraping"] = True
    _cache["errors"] = []
    all_jobs: list[JobListing] = []
    counts = {}

    async with async_playwright() as pw:
        # Scrapers that need Playwright
        pw_scrapers = {
            "LinkedIn": linkedin.scrape,
            "BuiltIn": builtin.scrape,
            "Wellfound": wellfound.scrape,
            "YC": yc.scrape,
            "Indeed": indeed.scrape,
        }

        # Scrapers that use httpx (pass pw=None)
        api_scrapers = {
            "Greenhouse/Lever": greenhouse_lever.scrape,
        }

        # Run API scrapers first (fast, no browser)
        api_tasks = {name: scraper(None) for name, scraper in api_scrapers.items()}
        api_results = await asyncio.gather(*api_tasks.values(), return_exceptions=True)

        for name, result in zip(api_tasks.keys(), api_results):
            if isinstance(result, Exception):
                err = f"{name}: {str(result)}"
                print(f"[ERROR] {err}")
                traceback.print_exc()
                _cache["errors"].append(err)
                counts[name] = 0
            else:
                all_jobs.extend(result)
                counts[name] = len(result)

        # Run Playwright scrapers sequentially to avoid browser conflicts
        for name, scraper in pw_scrapers.items():
            try:
                results = await scraper(pw)
                all_jobs.extend(results)
                counts[name] = len(results)
            except Exception as e:
                err = f"{name}: {str(e)}"
                print(f"[ERROR] {err}")
                _cache["errors"].append(err)
                counts[name] = 0

    # Filter to US remote only, deduplicate, sort
    us_remote = filter_us_remote(all_jobs)
    deduped = deduplicate(us_remote)
    sorted_jobs = sort_listings(deduped, "posted")

    _cache["jobs"] = [j.model_dump() for j in sorted_jobs]
    _cache["last_refreshed"] = datetime.now(timezone.utc).isoformat()
    _cache["is_scraping"] = False
    _cache["counts"] = counts

    print(f"\n✅ Scrape complete: {len(sorted_jobs)} unique jobs from {sum(counts.values())} total")
    return _cache


# ── App ───────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Kick off a background scrape on startup
    asyncio.create_task(run_all_scrapers())
    yield


app = FastAPI(title="Job Scraper", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/jobs")
async def get_jobs(
    sort: str = Query("posted", enum=["posted", "salary", "source", "company"]),
    source: Optional[str] = Query(None),
    remote_only: bool = Query(True),
    salary_only: bool = Query(False),
    search: Optional[str] = Query(None),
):
    jobs = [JobListing(**j) for j in _cache["jobs"]]

    if source:
        sources = [s.strip() for s in source.split(",")]
        jobs = [j for j in jobs if j.source in sources]
    if remote_only:
        jobs = [j for j in jobs if j.remote]
    if salary_only:
        jobs = [j for j in jobs if j.salary_listed]
    if search:
        q = search.lower()
        jobs = [j for j in jobs if q in j.title.lower() or q in j.company.lower()]

    jobs = sort_listings(jobs, sort)

    return {
        "jobs": [j.model_dump() for j in jobs],
        "total": len(jobs),
        "last_refreshed": _cache["last_refreshed"],
        "is_scraping": _cache["is_scraping"],
        "errors": _cache["errors"],
        "counts": _cache["counts"],
    }


@app.post("/api/refresh")
async def trigger_refresh():
    if _cache["is_scraping"]:
        return {"status": "already_running", "message": "Scrape already in progress"}
    asyncio.create_task(run_all_scrapers())
    return {"status": "started", "message": "Scrape started in background"}


@app.get("/api/status")
async def status():
    return {
        "is_scraping": _cache["is_scraping"],
        "last_refreshed": _cache["last_refreshed"],
        "total_jobs": len(_cache["jobs"]),
        "errors": _cache["errors"],
        "counts": _cache["counts"],
    }


# Serve frontend
app.mount("/static", StaticFiles(directory="frontend"), name="static")

@app.get("/")
async def root():
    return FileResponse("frontend/index.html")
