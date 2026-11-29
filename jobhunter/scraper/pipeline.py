"""The fallback collection pipeline: recency filter, liveness check, URL collection.

Split out of :mod:`jobhunter.scraper.collector`; the names are re-exported there so
existing callers keep working. ``collect_jobs_from_urls`` resolves
``fetch_job_page`` through the ``collector`` module at call time so tests that
monkeypatch ``collector.fetch_job_page`` keep intercepting it.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlparse

import requests

from jobhunter.textutils import days_since

from .html_parsers import parse_generic_html, parse_indeed_html, parse_linkedin_html
from .http import DEFAULT_HEADERS, setting
from .normalize import normalize_job

LOGGER = logging.getLogger(__name__)

AGGREGATOR_SOURCES = frozenset(
    {
        "adzuna",
        "arbeitnow",
        "glassdoor",
        "google",
        "indeed",
        "jobicy",
        "jobspy",
        "jooble",
        "linkedin",
        "remotive",
        "rss",
        "themuse",
        "zip_recruiter",
    }
)
FIRST_PARTY_SOURCES = frozenset(
    {
        "ashby",
        "company-career-page",
        "greenhouse",
        "lever",
        "recruitee",
        "smartrecruiters",
        "workable",
        "workday",
    }
)


def filter_stale_jobs(
    jobs: Iterable[dict[str, Any]],
    *,
    max_age_days: int | None = None,
) -> list[dict[str, Any]]:
    """Remove aggregated postings older than the configured recency window."""
    limit = (
        int(setting("MAX_JOB_AGE_DAYS", 14)) if max_age_days is None else max(0, int(max_age_days))
    )
    kept: list[dict[str, Any]] = []
    for job in jobs:
        source = str(job.get("source") or "").lower().split(":")[0]
        if source not in AGGREGATOR_SOURCES:
            kept.append(job)
            continue
        age = days_since(str(job.get("posting_date") or ""))
        if age is not None and age > limit:
            continue
        kept.append(job)
    return kept


def verify_live_listings(
    jobs: Iterable[dict[str, Any]],
    *,
    timeout: float | None = None,
    max_checks: int | None = None,
) -> list[dict[str, Any]]:
    """Drop listings with explicit HTTP 404/410 responses.

    403, 429, timeouts and anti-bot pages remain unverified but are kept: a blocked
    listing cannot be proven stale, and false negatives are safer than hiding a real job.
    """
    if not bool(setting("VERIFY_LISTING_URLS", True)):
        return list(jobs)

    request_timeout = (
        float(setting("LISTING_URL_TIMEOUT_SECONDS", 8)) if timeout is None else timeout
    )
    check_limit = (
        int(setting("MAX_LISTING_URL_CHECKS", 40)) if max_checks is None else max(0, int(max_checks))
    )
    kept: list[dict[str, Any]] = []
    checks = 0
    headers = dict(DEFAULT_HEADERS)
    for job in jobs:
        url = str(job.get("url") or "").strip()
        source = str(job.get("source") or "").lower().split(":")[0]
        if (
            not url
            or source in FIRST_PARTY_SOURCES
            or source not in AGGREGATOR_SOURCES
            or checks >= check_limit
        ):
            kept.append(job)
            continue

        checks += 1
        try:
            response = requests.head(
                url,
                headers=headers,
                allow_redirects=True,
                timeout=request_timeout,
            )
            if response.status_code in {405, 501}:
                response = requests.get(
                    url,
                    headers=headers,
                    allow_redirects=True,
                    timeout=request_timeout,
                    stream=True,
                )
            if response.status_code in {404, 410}:
                continue
        except (requests.ConnectionError, requests.Timeout):
            pass
        except requests.RequestException:
            pass
        kept.append(job)

    return kept


def freshen_jobs(jobs: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    recency_filtered = filter_stale_jobs(jobs)
    return verify_live_listings(recency_filtered)


def collect_jobs_from_urls(urls: Iterable[str]) -> list[dict]:
    from jobhunter.scraper import collector

    jobs = []
    for url in urls:
        if not url:
            continue
        hostname = urlparse(url).netloc.lower()
        try:
            html = collector.fetch_job_page(url)
            parsed = None
            if "linkedin" in hostname:
                parsed = parse_linkedin_html(html)
            elif "indeed" in hostname:
                parsed = parse_indeed_html(html)
            else:
                parsed = parse_generic_html(html, hostname)
            jobs.extend(normalize_job(job) for job in parsed)
        except Exception:
            LOGGER.exception("Fallback page collection failed for host %s.", hostname)
            continue
    return jobs


def build_example_jobs() -> list[dict]:
    return [
        {
            "title": "Junior Python Developer",
            "company": "Nuvei",
            "location": "Montreal, QC",
            "remote_status": "Hybrid",
            "salary": "$70,000 - $85,000 CAD/yr",
            "description": "Junior Python developer role building automation scripts, internal tooling, and REST APIs. Great fit for a new grad with Python and SQL experience.",
            "posting_date": "2026-08-30",
            "url": "https://example.com/job/pydev",
            "source": "demo",
        },
        {
            "title": "Machine Learning Engineer I",
            "company": "Lightspeed",
            "location": "Montreal, QC",
            "remote_status": "Hybrid",
            "salary": "$75,000 - $95,000 CAD/yr",
            "description": "Entry-level machine learning engineer supporting model training pipelines, data preprocessing with pandas/numpy, and Python automation for the ML platform team.",
            "posting_date": "2026-08-30",
            "url": "https://example.com/job/mle1",
            "source": "demo",
        },
        {
            "title": "Business Systems Analyst",
            "company": "Bank of Montreal",
            "location": "Montreal, QC",
            "remote_status": "Hybrid",
            "salary": "$95,000 - $115,000 CAD/yr",
            "description": "Business systems analyst role involving requirements gathering, process improvement, stakeholder communication, Excel, SQL, and backlog management.",
            "posting_date": "2026-08-29",
            "url": "https://example.com/job/bsa",
            "source": "demo",
        },
        {
            "title": "IT Business Analyst",
            "company": "Bell Canada",
            "location": "Montreal, QC",
            "remote_status": "Hybrid",
            "salary": "$90,000 - $110,000 CAD/yr",
            "description": "IT business analyst supporting digital transformation, Jira, Confluence, requirement documentation, and business process mapping.",
            "posting_date": "2026-08-28",
            "url": "https://example.com/job/itba",
            "source": "demo",
        },
        {
            "title": "Senior Software Engineer",
            "company": "A startup",
            "location": "Montreal, QC",
            "remote_status": "Remote",
            "salary": "$120,000 - $150,000 CAD/yr",
            "description": "Heavy software engineering role with strong Python back-end and system design responsibilities.",
            "posting_date": "2026-08-27",
            "url": "https://example.com/job/startup",
            "source": "demo",
        },
    ]
