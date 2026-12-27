"""Import the user-supplied sample vacancies under the platform owner account."""

import secrets

from pwdlib import PasswordHash
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Job, JobStatus, User, UserRole

SUPPLIED_JOBS = [
    {
        "title": "Front End Engineer II",
        "company": "Amazon",
        "location": "Bengaluru, Karnataka",
        "job_category": "Software Development",
        "employment_type": "Full-time",
        "description": "Develop scalable frontend applications for Amazon's advertising billing and payment systems.",
        "required_skills": ["JavaScript", "React", "Angular", "HTML5", "CSS3"],
        "experience_requirements": None,
        "original_url": "https://www.amazon.jobs/en/jobs/10595616",
        "status": JobStatus.CLOSED,
    },
    {
        "title": "Software Development Engineer II",
        "company": "Amazon",
        "location": "Bengaluru, Karnataka",
        "job_category": "Software Development",
        "employment_type": "Full-time",
        "description": "Design and develop scalable technology for Amazon India, including shopping, payments and customer experiences.",
        "required_skills": ["AWS", "JavaScript", "React", "Distributed systems"],
        "experience_requirements": None,
        "original_url": "https://www.amazon.jobs/en/jobs/10605713",
        "status": JobStatus.OPEN,
    },
    {
        "title": "AI Engineer L1",
        "company": "Wipro",
        "location": "Bengaluru, Karnataka",
        "job_category": "Artificial Intelligence & Machine Learning",
        "employment_type": "Not specified",
        "description": "Research, develop and optimise machine learning models, including computer vision and image recognition systems.",
        "required_skills": ["Python", "TensorFlow", "Machine Learning", "Computer Vision"],
        "experience_requirements": "2–5 years",
        "original_url": "https://careers.wipro.com/",
        "status": JobStatus.OPEN,
    },
    {
        "title": "AI/ML Engineer",
        "company": "Wipro",
        "location": "Pune, Maharashtra",
        "job_category": "Artificial Intelligence & Machine Learning",
        "employment_type": "Not specified",
        "description": "Build, evaluate and deploy production-ready AI and machine learning solutions.",
        "required_skills": ["Python", "Generative AI", "LLMs", "RAG", "Agentic AI"],
        "experience_requirements": "6+ years",
        "original_url": "https://careers.wipro.com/",
        "status": JobStatus.OPEN,
    },
    {
        "title": "MLOps Engineer",
        "company": "Wipro",
        "location": "Bengaluru, Karnataka",
        "job_category": "Machine Learning Operations",
        "employment_type": "Not specified",
        "description": "Develop and manage infrastructure supporting machine learning research, security and production systems.",
        "required_skills": ["Docker", "Kubernetes", "Python", "ML pipelines", "Cloud infrastructure"],
        "experience_requirements": None,
        "original_url": "https://careers.wipro.com/",
        "status": JobStatus.OPEN,
    },
    {
        "title": "User Experience Design Lead",
        "company": "IBM",
        "location": "Pune, Maharashtra",
        "job_category": "User Experience & Product Design",
        "employment_type": "Not specified",
        "description": "Lead product design, user research and collaboration with engineering and product teams.",
        "required_skills": ["UX research", "Design systems", "Product design", "User journeys"],
        "experience_requirements": None,
        "original_url": "https://www.ibm.com/careers",
        "status": JobStatus.CLOSED,
    },
    {
        "title": "Senior UX Designer",
        "company": "IBM",
        "location": "Bengaluru, Karnataka",
        "job_category": "User Experience & Product Design",
        "employment_type": "Not specified",
        "description": "Design digital experiences, present design concepts and collaborate with cross-functional teams.",
        "required_skills": ["Figma", "Adobe Creative Cloud", "UI/UX design"],
        "experience_requirements": None,
        "original_url": "https://www.ibm.com/careers",
        "status": JobStatus.CLOSED,
    },
    {
        "title": "Quality Assurance Engineer I",
        "company": "Amazon",
        "location": "Bengaluru, Karnataka",
        "job_category": "Quality Assurance & Testing",
        "employment_type": "Full-time",
        "description": "Test software systems supporting Amazon Leo's commerce operations.",
        "required_skills": ["Manual testing", "Automation testing", "Selenium", "API testing"],
        "experience_requirements": "2+ years",
        "original_url": "https://www.amazon.jobs/en/jobs/10606572",
        "status": JobStatus.CLOSED,
    },
    {
        "title": "Quality Assurance Engineer",
        "company": "Amazon",
        "location": "Bengaluru, Karnataka",
        "job_category": "Quality Assurance & Testing",
        "employment_type": "Full-time",
        "description": "Develop automated tests and testing infrastructure for Amazon Now's quick-commerce platform.",
        "required_skills": ["Test automation", "Scripting", "Debugging", "Test planning"],
        "experience_requirements": "4+ years",
        "original_url": "https://www.amazon.jobs/en/jobs/10582301",
        "status": JobStatus.OPEN,
    },
]


def main() -> None:
    with SessionLocal() as db:
        owner = db.scalar(select(User).where(User.role == UserRole.PLATFORM_ADMIN).limit(1))
        if owner is None:
            owner = User(
                name="HireSphere System Owner",
                email="system-owner@hiresphere.local",
                password_hash=PasswordHash.recommended().hash(secrets.token_urlsafe(48)),
                role=UserRole.PLATFORM_ADMIN,
            )
            db.add(owner)
            db.flush()
        created = 0
        updated = 0
        for supplied in SUPPLIED_JOBS:
            values = {**supplied, "recruiter_id": owner.id}
            existing = db.scalar(
                select(Job).where(
                    Job.recruiter_id == owner.id,
                    Job.title == supplied["title"],
                    Job.company == supplied["company"],
                    Job.location == supplied["location"],
                )
            )
            if existing is None:
                db.add(Job(**values))
                created += 1
            else:
                for field, value in values.items():
                    if field != "recruiter_id":
                        setattr(existing, field, value)
                updated += 1
        db.commit()
    print(f"Imported {created} jobs; refreshed {updated} existing supplied jobs.")


if __name__ == "__main__":
    main()
