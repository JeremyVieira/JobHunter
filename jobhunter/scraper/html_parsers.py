"""Pure HTML parsers that turn saved job-search result pages into job dicts.

Split out of :mod:`jobhunter.scraper.collector`; the names are re-exported there so
existing ``from jobhunter.scraper.collector import ...`` callers keep working.
"""

from __future__ import annotations

from bs4 import BeautifulSoup


def parse_linkedin_html(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select("li.jobs-search-results__list-item") or soup.select(
        "div.job-card-container"
    ):
        title = card.select_one("h3, .job-card-list__title, .base-search-card__title")
        company = card.select_one(
            "h4, .job-card-container__company-name, .base-search-card__subtitle"
        )
        location = card.select_one(".job-search-card__location, .base-search-card__metadata")
        link = card.select_one("a")
        if title:
            jobs.append(
                {
                    "title": title.get_text(" ", strip=True),
                    "company": company.get_text(" ", strip=True) if company else "Unknown",
                    "location": location.get_text(" ", strip=True) if location else "Remote",
                    "remote_status": "Hybrid/Remote"
                    if "remote" in (location.get_text(" ", strip=True).lower() if location else "")
                    else "On-site",
                    "salary": "Not disclosed",
                    "description": card.get_text(" ", strip=True)[:1500],
                    "posting_date": "Unknown",
                    "url": link.get("href") if link else "",
                    "source": "linkedin",
                }
            )
    return jobs


def parse_indeed_html(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select("div.jobsearch-SerpJobCard"):
        title = card.select_one("h2.jobtitle a")
        company = card.select_one("span.companyName")
        location = card.select_one("div.companyLocation")
        salary = card.select_one("div.salary-snippet-container")
        link = card.select_one("h2.jobtitle a")
        if title:
            jobs.append(
                {
                    "title": title.get_text(" ", strip=True),
                    "company": company.get_text(" ", strip=True) if company else "Unknown",
                    "location": location.get_text(" ", strip=True) if location else "Montreal, QC",
                    "remote_status": "Hybrid/Remote"
                    if "remote" in (location.get_text(" ", strip=True).lower() if location else "")
                    else "On-site",
                    "salary": salary.get_text(" ", strip=True) if salary else "Not disclosed",
                    "description": card.get_text(" ", strip=True)[:1500],
                    "posting_date": "Unknown",
                    "url": "https://ca.indeed.com" + link.get("href")
                    if link and link.get("href", "").startswith("/")
                    else (link.get("href") if link else ""),
                    "source": "indeed",
                }
            )
    return jobs


def parse_generic_html(html: str, source: str) -> list[dict]:
    """Ignore pages that cannot be parsed into individual job listings."""
    return []
