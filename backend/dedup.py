from rapidfuzz import fuzz
from backend.models import JobListing

NON_US_TERMS = [
    "canada", "uk", "united kingdom", "london", "toronto", "vancouver",
    "australia", "sydney", "melbourne", "india", "bangalore", "mumbai",
    "germany", "berlin", "france", "paris", "netherlands", "amsterdam",
    "singapore", "ireland", "dublin", "brazil", "mexico", "spain",
    "poland", "warsaw", "sweden", "stockholm", "emea", "apac", "latam",
    "worldwide", "global",
]

def is_us_remote(job: JobListing) -> bool:
    loc = job.location.lower()
    if not job.remote:
        return False
    if any(term in loc for term in NON_US_TERMS):
        return False
    return True

def filter_us_remote(listings: list[JobListing]) -> list[JobListing]:
    return [j for j in listings if is_us_remote(j)]

def deduplicate(listings: list[JobListing]) -> list[JobListing]:
    unique: list[JobListing] = []
    for listing in listings:
        is_dup = False
        for existing in unique:
            company_sim = fuzz.ratio(listing.company.lower().strip(), existing.company.lower().strip())
            title_sim = fuzz.ratio(listing.title.lower().strip(), existing.title.lower().strip())
            if company_sim > 85 and title_sim > 80:
                is_dup = True
                if listing.salary_listed and not existing.salary_listed:
                    unique.remove(existing)
                    unique.append(listing)
                break
        if not is_dup:
            unique.append(listing)
    return unique

def sort_listings(listings: list[JobListing], sort_by: str = "posted") -> list[JobListing]:
    def posted_key(j: JobListing) -> int:
        p = j.posted.lower()
        if p == "today" or "hour" in p: return 0
        if "1 day" in p: return 1
        if "day" in p:
            try: return int(p.split()[0])
            except: return 99
        if "week" in p:
            try: return int(p.split()[0]) * 7
            except: return 150
        if "month" in p: return 999
        return 500

    if sort_by == "posted": return sorted(listings, key=posted_key)
    elif sort_by == "salary": return sorted(listings, key=lambda j: (not j.salary_listed, j.salary))
    elif sort_by == "source": return sorted(listings, key=lambda j: j.source)
    elif sort_by == "company": return sorted(listings, key=lambda j: j.company.lower())
    return listings
