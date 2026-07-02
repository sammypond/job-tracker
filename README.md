# Sam's Job Scraper

A local job board aggregator built for pre-sales / solutions engineer roles at startups.
Scrapes LinkedIn, Indeed, BuiltIn, Wellfound, YC Work at a Startup, Greenhouse, and Lever simultaneously.

---

## Quick Start

```bash
# 1. Clone / unzip the project, cd into it
cd job-scraper

# 2. Run setup (creates venv, installs deps, installs Playwright Chromium)
bash setup.sh

# 3. Activate the virtual environment
source venv/bin/activate   # Mac/Linux
# OR on Windows:
venv\Scripts\activate

# 4. Start the server
uvicorn backend.main:app --host 0.0.0.0 --port 8000

# 5. Open your browser
open http://localhost:8000
```

---

## What it scrapes

| Source | Method | Notes |
|---|---|---|
| **Greenhouse** | JSON API | Reliable — direct API, no anti-bot |
| **Lever** | JSON API | Reliable — direct API, no anti-bot |
| **LinkedIn** | Playwright | May be blocked; uses public search (no login) |
| **Indeed** | Playwright | May hit CAPTCHA; uses remote job search |
| **BuiltIn** | Playwright | Stable, remote-specific URLs |
| **Wellfound** | Playwright | Login wall may block some results |
| **YC Work at a Startup** | Playwright | Startup-focused, good signal |

**Greenhouse and Lever are the most reliable** — they hit 60+ startup companies directly via their public APIs. LinkedIn and Indeed may require re-runs if blocked.

---

## Folder Structure

```
job-scraper/
├── backend/
│   ├── main.py          # FastAPI app, scrape orchestration
│   ├── models.py        # JobListing Pydantic model
│   └── dedup.py         # Fuzzy deduplication + sorting
├── scrapers/
│   ├── greenhouse_lever.py   # Greenhouse + Lever API scraper (60+ companies)
│   ├── linkedin.py           # LinkedIn public jobs search
│   ├── indeed.py             # Indeed remote jobs
│   ├── builtin.py            # BuiltIn remote roles
│   ├── wellfound.py          # Wellfound (AngelList)
│   └── yc.py                 # YC Work at a Startup
├── frontend/
│   └── index.html       # Full UI — filter, sort, search
├── requirements.txt
├── setup.sh
└── README.md
```

---

## Adding More Companies (Greenhouse / Lever)

The most reliable way to expand coverage is adding companies to the lists in `scrapers/greenhouse_lever.py`.

**To find a company's Greenhouse slug:**
1. Go to their careers page
2. If the URL is `boards.greenhouse.io/stripe` → slug is `stripe`
3. Test: `curl https://boards-api.greenhouse.io/v1/boards/stripe/jobs`

**To find a Lever slug:**
1. If the URL is `jobs.lever.co/easypost` → slug is `easypost`
2. Test: `curl https://api.lever.co/v0/postings/easypost?mode=json`

Add to the relevant list in `greenhouse_lever.py`:
```python
("your-slug", "Company Name", "Series X"),
```

---

## Tips for Better Results

**If LinkedIn is blocking you:**
- Run the scraper at off-peak hours (early morning works better)
- Increase delays in `scrapers/linkedin.py` (`random.randint(6, 10)`)
- The scraper uses public LinkedIn search — no login required

**If Indeed shows CAPTCHA:**
- Expected occasionally — the app will still return results from other sources
- Error will appear in the collapsible error panel in the UI

**For fastest results:**
- Greenhouse/Lever fire within ~30 seconds
- Playwright scrapers take 2–4 minutes total

---

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `GET /` | GET | Frontend UI |
| `GET /api/jobs` | GET | Filtered/sorted job listings |
| `POST /api/refresh` | POST | Trigger a fresh scrape |
| `GET /api/status` | GET | Scrape status + counts |

**Query params for `/api/jobs`:**
- `sort` — `posted`, `salary`, `source`, `company`
- `source` — filter by source name
- `remote_only` — `true/false`
- `salary_only` — `true/false`
- `search` — keyword search on title + company

---

## Requirements

- Python 3.9+
- ~500MB disk (Chromium browser)
- No API keys required
- No accounts required
