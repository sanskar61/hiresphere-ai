"""Import 40 current India vacancies from Amazon's public careers feed."""

import argparse
from datetime import datetime
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Job, JobStatus, User, UserRole

TARGET_COUNT = 40
PAGE_SIZE = 100
MAX_RESULTS = 2000
FEED_URL = "https://www.amazon.jobs/en/search.json"
CAREER_URL = "https://www.amazon.jobs"
ELIGIBLE_CATEGORIES = {
    "Software Development",
    "Applied Science",
    "Research Science",
    "Systems, Quality, & Security Engineering",
    "Operations, IT, & Support Engineering",
    "Solutions Architect",
}
STATE_NAMES = {
    "AP": "Andhra Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "DL": "Delhi",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HR": "Haryana",
    "HP": "Himachal Pradesh",
    "JH": "Jharkhand",
    "KA": "Karnataka",
    "KL": "Kerala",
    "MH": "Maharashtra",
    "MP": "Madhya Pradesh",
    "OD": "Odisha",
    "PB": "Punjab",
    "RJ": "Rajasthan",
    "TN": "Tamil Nadu",
    "TS": "Telangana",
    "UP": "Uttar Pradesh",
    "UK": "Uttarakhand",
    "WB": "West Bengal",
}
SKILL_TERMS = (
    "JavaScript",
    "TypeScript",
    "React",
    "Angular",
    "HTML5",
    "CSS3",
    "Java",
    "Python",
    "C++",
    "C#",
    "Scala",
    "Kotlin",
    "Ruby",
    "Go",
    "Rust",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "DynamoDB",
    "AWS",
    "EC2",
    "S3",
    "Lambda",
    "Docker",
    "Kubernetes",
    "Linux",
    "Unix",
    "Distributed systems",
    "Machine learning",
    "Deep learning",
    "NLP",
    "Computer vision",
    "TensorFlow",
    "PyTorch",
    "Apache Spark",
    "Hadoop",
    "Kafka",
    "REST APIs",
    "Git",
    "Networking",
    "TCP/IP",
    "Android",
    "Embedded systems",
    "Firmware",
    "Cybersecurity",
    "Cloud computing",
    "Data structures",
    "Algorithms",
    "Test automation",
    "Selenium",
)


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if text:
            self.parts.append(text)


def plain_text(markup: str | None) -> str:
    if not markup:
        return ""
    parser = TextExtractor()
    parser.feed(markup)
    return " ".join(parser.parts)


def fetch_page(offset: int) -> list[dict]:
    query = urlencode(
        {
            "base_query": "software",
            "country": "IND",
            "result_limit": PAGE_SIZE,
            "offset": offset,
        }
    )
    request = Request(
        f"{FEED_URL}?{query}",
        headers={"User-Agent": "HireSphereAI job catalog import"},
    )
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    return payload.get("jobs", [])


def posted_on(job: dict) -> datetime:
    value = " ".join(str(job.get("posted_date", "")).split())
    return datetime.strptime(value, "%B %d, %Y")


def location_label(job: dict) -> str:
    city = str(job.get("city") or "").strip()
    state = STATE_NAMES.get(str(job.get("state") or "").upper())
    return ", ".join(part for part in (city, state or ("India" if city else "")) if part)


def employment_label(job: dict) -> str:
    schedule = str(job.get("job_schedule_type") or "").strip().lower()
    return {
        "full-time": "Full-time",
        "part-time": "Part-time",
        "contract": "Contract",
        "internship": "Internship",
    }.get(schedule, "Not specified")


def extract_skills(source_text: str) -> list[str]:
    found = []
    for skill in SKILL_TERMS:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", source_text, re.IGNORECASE):
            found.append(skill)
    return found[:10]


def experience_requirement(source_text: str) -> str | None:
    match = re.search(
        r"\b\d+(?:\s*(?:\+|[-–]\s*\d+))?\s+years?(?:\s+of)?\s+experience\b",
        source_text,
        re.IGNORECASE,
    )
    return " ".join(match.group(0).split()) if match else None


def to_job_record(item: dict) -> dict | None:
    title = " ".join(str(item.get("title") or "").split())
    category = item.get("job_category")
    path = item.get("job_path")
    description = plain_text(item.get("description"))
    basic = plain_text(item.get("basic_qualifications"))
    preferred = plain_text(item.get("preferred_qualifications"))
    if (
        not title
        or len(title) > 180
        or not path
        or item.get("country_code") != "IND"
        or category not in ELIGIBLE_CATEGORIES
        or not re.search(r"\b(engineer|developer|scientist|architect|programmer|analyst)\b", title, re.IGNORECASE)
        or re.search(r"\b(manager|director|intern)\b", title, re.IGNORECASE)
        or not description
    ):
        return None

    source_text = " ".join(part for part in (description, basic, preferred) if part)
    sections = [
        f"Role description: {description}",
        f"Basic qualifications from Amazon Jobs: {basic}" if basic else "",
        f"Preferred qualifications from Amazon Jobs: {preferred}" if preferred else "",
    ]
    posted_date = " ".join(str(item.get("posted_date") or "").split())
    legal_entity = str(item.get("company_name") or "").strip()
    source_id = str(item.get("id_icims") or "").strip()
    metadata = [f"Source: Amazon Jobs | Posted: {posted_date}", f"Legal employer listed: {legal_entity}" if legal_entity else ""]
    if source_id:
        metadata.append(f"Amazon job reference: {source_id}")
    full_description = "\n\n".join(
        [" | ".join(part for part in metadata if part)]
        + [part for part in sections if part]
    )
    original_url = f"{CAREER_URL}{path}" if str(path).startswith("/en/jobs/") else None
    if not original_url:
        return None

    return {
        "title": title,
        "company": "Amazon",
        "location": location_label(item) or "India",
        "employment_type": employment_label(item),
        "description": full_description[:12000],
        "required_skills": extract_skills(source_text),
        "experience_requirements": experience_requirement(" ".join((basic, preferred))),
        "original_url": original_url,
        "status": JobStatus.OPEN,
        "_posted_on": posted_on(item),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Fetch and list the 40 selected jobs without saving.")
    args = parser.parse_args()

    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == UserRole.PLATFORM_ADMIN).limit(1))
        if owner is None:
            raise RuntimeError("Create the platform owner account in the UI before importing jobs.")
        existing_jobs = list(db.scalars(select(Job)))
        already_imported = [
            job for job in existing_jobs if job.description.startswith("Source: Amazon Jobs |")
        ]
        if len(already_imported) >= TARGET_COUNT:
            print(f"Already imported {len(already_imported)} Amazon Jobs listings; no changes made.")
            return

        used_urls = {job.original_url for job in existing_jobs if job.original_url}
        used_titles = {(job.company.casefold(), job.title.casefold()) for job in existing_jobs}
        fetched: list[dict] = []
        for offset in range(0, MAX_RESULTS, PAGE_SIZE):
            page = fetch_page(offset)
            if not page:
                break
            fetched.extend(page)

        candidates = []
        seen_urls = set(used_urls)
        seen_titles = set(used_titles)
        for item in fetched:
            record = to_job_record(item)
            if record is None:
                continue
            title_key = (record["company"].casefold(), record["title"].casefold())
            if record["original_url"] in seen_urls or title_key in seen_titles:
                continue
            seen_urls.add(record["original_url"])
            seen_titles.add(title_key)
            candidates.append(record)

        candidates.sort(key=lambda record: record["_posted_on"], reverse=True)
        selected = candidates[: TARGET_COUNT - len(already_imported)]
        if len(selected) != TARGET_COUNT - len(already_imported):
            raise RuntimeError(
                f"Only found {len(selected)} new eligible vacancies; "
                f"need {TARGET_COUNT - len(already_imported)}. No jobs were saved."
            )

        if args.dry_run:
            for record in selected:
                print(
                    f"{record['_posted_on']:%Y-%m-%d} | {record['title']} | "
                    f"{record['location']} | {record['original_url']}"
                )
            print(f"Dry run: {len(selected)} new active vacancies selected.")
            return

        for record in selected:
            record.pop("_posted_on")
            db.add(Job(recruiter_id=owner.id, **record))
        db.commit()
        print(f"Imported {len(selected)} current Amazon India vacancies under the platform owner.")


if __name__ == "__main__":
    main()
