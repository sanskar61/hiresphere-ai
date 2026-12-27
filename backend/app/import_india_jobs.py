"""Import current India jobs from employer feeds that publish public listings."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from html.parser import HTMLParser
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Job, JobStatus, User, UserRole

AMAZON_API = "https://www.amazon.jobs/en/search.json"
GREENHOUSE_API = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
LEVER_API = "https://api.lever.co/v0/postings/{board}?mode=json"
AMAZON_PAGE_SIZE = 100
AMAZON_MAX_PAGES = 30
INDIA_CITIES = (
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "mumbai",
    "chennai",
    "gurugram",
    "gurgaon",
    "delhi",
    "noida",
    "kolkata",
    "ahmedabad",
    "jaipur",
    "lucknow",
    "kochi",
    "coimbatore",
    "indore",
    "vijayawada",
    "visakhapatnam",
    "remote - india",
)
INDIA_STATES = (
    "andhra pradesh",
    "assam",
    "bihar",
    "chhattisgarh",
    "goa",
    "gujarat",
    "haryana",
    "himachal pradesh",
    "jharkhand",
    "karnataka",
    "kerala",
    "madhya pradesh",
    "maharashtra",
    "odisha",
    "punjab",
    "rajasthan",
    "tamil nadu",
    "telangana",
    "uttar pradesh",
    "uttarakhand",
    "west bengal",
)
INDIA_STATE_CODES = {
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
GREENHOUSE_BOARDS = {
    "Coinbase": "coinbase",
    "Stripe": "stripe",
    "Cloudflare": "cloudflare",
    "Datadog": "datadog",
}
LEVER_BOARDS = {
    "Meesho": "meesho",
    "CRED": "cred",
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
    "Android",
    "Embedded systems",
    "Firmware",
    "Cybersecurity",
    "Cloud computing",
    "Data structures",
    "Algorithms",
    "Test automation",
    "Scripting",
    "Debugging",
    "Test planning",
    "Manual testing",
    "API testing",
    "Quality assurance",
    "Quality engineering",
    "Selenium",
    "Product design",
    "Design systems",
    "User journeys",
    "Adobe Creative Cloud",
    "Generative AI",
    "LLMs",
    "RAG",
    "Agentic AI",
    "ML pipelines",
    "Image recognition",
    "Talent acquisition",
    "Project management",
    "Stakeholder management",
    "Communication",
    "Agile",
    "Azure",
    "Google Cloud",
    "CI/CD",
    "Terraform",
    "Salesforce",
    "ServiceNow",
    "Sales",
    "Accounting",
    "Finance",
    "Human resources",
    "Marketing",
    "Operations",
    "Supply chain",
    "Customer service",
    "Risk management",
    "Business analysis",
    "Product management",
    "UX research",
    "Figma",
    "Recruiting",
    "Excel",
    "Collections",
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
    parser.feed(unescape(markup))
    return " ".join(parser.parts)


def fetch_json(url: str) -> dict | list:
    request = Request(url, headers={"User-Agent": "HireSphereAI public job feed importer"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_amazon() -> list[dict]:
    jobs = []
    for offset in range(0, AMAZON_PAGE_SIZE * AMAZON_MAX_PAGES, AMAZON_PAGE_SIZE):
        query = urlencode({"country": "IND", "result_limit": AMAZON_PAGE_SIZE, "offset": offset})
        payload = fetch_json(f"{AMAZON_API}?{query}")
        page = payload.get("jobs") or []
        if not page:
            break
        jobs.extend({"_source": "Amazon", **item} for item in page)
        hits = int(payload.get("hits") or 0)
        if hits and len(jobs) >= hits:
            break
    return jobs


def fetch_greenhouse(company: str, board: str) -> list[dict]:
    payload = fetch_json(GREENHOUSE_API.format(board=board))
    return [{"_source": company, **job} for job in payload.get("jobs", [])]


def fetch_lever(company: str, board: str) -> list[dict]:
    payload = fetch_json(LEVER_API.format(board=board))
    return [{"_source": company, **job} for job in payload]


def is_india_location(location: str) -> bool:
    normalized = location.lower()
    if re.search(r"\bindia\b", normalized):
        return True
    return any(re.search(rf"\b{re.escape(city)}\b", normalized) for city in INDIA_CITIES) or any(
        re.search(rf"\b{re.escape(state)}\b", normalized) for state in INDIA_STATES
    )


def skills_from(text: str) -> list[str]:
    return [
        skill
        for skill in SKILL_TERMS
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(skill)}(?![A-Za-z0-9])", text, re.IGNORECASE)
    ][:12]


def experience_from(text: str) -> str | None:
    match = re.search(
        r"\b\d+(?:\s*(?:\+|[-–]\s*\d+|to\s+\d+))?\s+years?\b",
        text,
        re.IGNORECASE,
    )
    return " ".join(match.group(0).split()) if match else None


def category_text(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    return ""


def amazon_record(item: dict) -> dict | None:
    title = " ".join(str(item.get("title") or "").split())
    path = str(item.get("job_path") or "")
    description = plain_text(item.get("description"))
    basic = plain_text(item.get("basic_qualifications"))
    preferred = plain_text(item.get("preferred_qualifications"))
    if not title or not path.startswith("/en/jobs/") or not description:
        return None

    city = str(item.get("city") or "").strip()
    state = INDIA_STATE_CODES.get(str(item.get("state") or "").upper(), "")
    location = ", ".join(part for part in (city, state or "India") if part)
    schedule = str(item.get("job_schedule_type") or "").strip().lower()
    employment = {"full-time": "Full-time", "part-time": "Part-time", "contract": "Contract"}.get(
        schedule, "Not specified"
    )
    legal_name = str(item.get("company_name") or "").strip()
    posted = " ".join(str(item.get("posted_date") or "").split())
    source_id = str(item.get("id_icims") or "").strip()
    metadata = [f"Source: Amazon Jobs | Posted: {posted}"]
    if legal_name:
        metadata.append(f"Legal employer listed: {legal_name}")
    if source_id:
        metadata.append(f"Amazon job reference: {source_id}")
    sections = [
        " | ".join(metadata),
        f"Role description: {description}",
        f"Basic qualifications from Amazon Jobs: {basic}" if basic else "",
        f"Preferred qualifications from Amazon Jobs: {preferred}" if preferred else "",
    ]
    full_text = "\n\n".join(part for part in sections if part)[:12000]
    requirement_text = " ".join(part for part in (basic, preferred) if part)
    return {
        "title": title[:180],
        "company": "Amazon",
        "location": location[:180] or "India",
        "job_category": (str(item.get("job_category") or "").strip() or "Other")[:120],
        "employment_type": employment,
        "description": full_text,
        "required_skills": skills_from(f"{description} {requirement_text}"),
        "experience_requirements": experience_from(requirement_text),
        "original_url": f"https://www.amazon.jobs{path}",
        "status": JobStatus.OPEN,
    }


def greenhouse_record(item: dict) -> dict | None:
    company = item["_source"]
    location_obj = item.get("location") or {}
    location = str(location_obj.get("name") or "")
    offices = item.get("offices") or []
    office_names = [str(office.get("name") or "") for office in offices]
    location_source = " ".join([location, *office_names])
    if not is_india_location(location_source):
        return None
    title = " ".join(str(item.get("title") or "").split())
    description = plain_text(item.get("content"))
    url = str(item.get("absolute_url") or "")
    if not title or not description or not url.startswith("https://"):
        return None
    if not location or location.lower() in {"in-office", "remote", "hybrid"}:
        location = next(
            (office for office in office_names if is_india_location(office)),
            "India (remote)" if "remote" in location_source.lower() else "India",
        )
    departments = ", ".join(
        str(department.get("name") or "").strip()
        for department in item.get("departments", [])
        if str(department.get("name") or "").strip()
    )
    return {
        "title": title[:180],
        "company": company,
        "location": location[:180],
        "job_category": (departments or "Other")[:120],
        "employment_type": "Not specified",
        "description": f"Source: {company} Careers\n\n{description}"[:12000],
        "required_skills": skills_from(description),
        "experience_requirements": experience_from(description),
        "original_url": url[:2048],
        "status": JobStatus.OPEN,
    }


def lever_record(item: dict) -> dict | None:
    company = item["_source"]
    categories = item.get("categories") or {}
    location = str(categories.get("location") or "")
    if not is_india_location(location):
        return None
    title = " ".join(str(item.get("text") or "").split())
    description = " ".join(
        part
        for part in (
            plain_text(item.get("description")),
            plain_text(item.get("descriptionBody")),
            plain_text(item.get("additional")),
        )
        if part
    )
    url = str(item.get("hostedUrl") or "")
    if not title or not url.startswith("https://") or not description:
        return None
    work_type = category_text(categories.get("commitment"))
    employment = work_type.title() if work_type else "Not specified"
    category = " | ".join(
        part
        for part in (
            category_text(categories.get("department")),
            category_text(categories.get("team")),
        )
        if part
    ) or "Other"
    return {
        "title": title[:180],
        "company": company,
        "location": location[:180],
        "job_category": category[:120],
        "employment_type": employment[:40],
        "description": f"Source: {company} Careers\n\n{description}"[:12000],
        "required_skills": skills_from(description),
        "experience_requirements": experience_from(description),
        "original_url": url[:2048],
        "status": JobStatus.OPEN,
    }


def fetch_feeds() -> tuple[list[dict], list[str]]:
    tasks = [
        ("Amazon India", fetch_amazon),
        *(
            (f"{company} Greenhouse", lambda company=company, board=board: fetch_greenhouse(company, board))
            for company, board in GREENHOUSE_BOARDS.items()
        ),
        *(
            (f"{company} Lever", lambda company=company, board=board: fetch_lever(company, board))
            for company, board in LEVER_BOARDS.items()
        ),
    ]
    records: list[dict] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [(name, pool.submit(fetch)) for name, fetch in tasks]
        for name, future in futures:
            try:
                items = future.result()
            except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as exc:
                errors.append(f"{name}: {exc}")
                continue
            retained_before = len(records)
            if name == "Amazon India":
                records.extend(record for item in items if (record := amazon_record(item)) is not None)
            elif name.endswith("Greenhouse"):
                records.extend(record for item in items if (record := greenhouse_record(item)) is not None)
            else:
                records.extend(record for item in items if (record := lever_record(item)) is not None)
            retained = len(records) - retained_before
            print(f"{name}: received {len(items)} postings, retained {retained} India postings.")
    return records, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Fetch and report eligible postings without saving.")
    parser.add_argument("--limit", type=int, default=200, help="Maximum number of software jobs to import.")
    args = parser.parse_args()

    records, errors = fetch_feeds()
    unique_records: dict[str, dict] = {}
    for record in records:
        unique_records.setdefault(record["original_url"], record)
    software_terms = (
        "software", "engineer", "developer", "development", "devops", "data",
        "machine learning", "mlops", "automation", "cloud", "cyber", "security",
        "testing", "qa", "quality assurance", "platform", "technical", "technology",
    )
    software_records = []
    for record in unique_records.values():
        searchable = f"{record['title']} {record['job_category']}".lower()
        if any(term in searchable for term in software_terms):
            software_records.append(record)
    records = software_records[:max(1, args.limit)]
    print(f"Found {len(records)} unique software/engineering India postings from the configured public employer feeds.")
    if errors:
        for error in errors:
            print(f"Feed warning: {error}")
        if not records:
            raise RuntimeError("All configured job feeds failed; no job records were changed.")

    if args.dry_run:
        for record in records:
            print(f"{record['company']} | {record['job_category']} | {record['title']} | {record['location']}")
        return

    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == UserRole.PLATFORM_ADMIN).limit(1))
        if owner is None:
            raise RuntimeError("Create the platform owner account before importing jobs.")
        existing_by_url = {
            job.original_url: job
            for job in db.scalars(select(Job).where(Job.original_url.is_not(None)))
        }
        added = 0
        refreshed = 0
        for record in records:
            existing = existing_by_url.get(record["original_url"])
            if existing is None:
                db.add(Job(recruiter_id=owner.id, **record))
                added += 1
                continue
            for field, value in record.items():
                if field != "status":
                    setattr(existing, field, value)
            refreshed += 1
        db.commit()
    print(f"Imported {added} new postings and refreshed {refreshed} existing matching postings.")


if __name__ == "__main__":
    main()
