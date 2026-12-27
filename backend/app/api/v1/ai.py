import httpx
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import get_settings

router = APIRouter(tags=["ai"])


class ImprovementRequest(BaseModel):
    text: str = Field(min_length=3, max_length=12000)
    purpose: str = Field(default="general", max_length=80)
    tone: str = Field(default="professional", max_length=40)


class ImprovementResponse(BaseModel):
    improved_text: str
    provider: str


def fallback_improvement(text: str, purpose: str, tone: str) -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        return text

    purpose_intro = {
        "resume": "Professional profile summary",
        "profile": "Candidate profile",
        "cover_letter": "Cover letter",
        "job_description": "Job description",
        "job_search": "Job search strategy",
    }.get(purpose, "Improved text")

    if len(cleaned) < 180:
        return f"{purpose_intro}: {cleaned.rstrip('.!')} — presented with clear, {tone} language and measurable impact."

    sentences = cleaned.replace("\n", " ").split(". ")
    strengthened = ". ".join(sentence.strip() for sentence in sentences if sentence.strip())
    return f"{purpose_intro} — {strengthened}"


@router.post("/ai/improve", response_model=ImprovementResponse)
async def improve_text(payload: ImprovementRequest) -> ImprovementResponse:
    settings = get_settings()

    if not settings.ai_api_key:
        return ImprovementResponse(
            improved_text=fallback_improvement(payload.text, payload.purpose, payload.tone),
            provider="built-in",
        )

    system_prompt = (
        "You are an expert recruitment writing assistant. Improve the user's text for clarity, "
        "professionalism, concrete impact, and readability. Preserve facts; do not invent employers, "
        "dates, metrics, qualifications, or achievements. Return only the improved text, with no preamble."
    )
    user_prompt = (
        f"Purpose: {payload.purpose}\nTone: {payload.tone}\n\n"
        f"Text to improve:\n{payload.text}"
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{settings.ai_api_base.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.ai_api_key}", "Content-Type": "application/json"},
                json={
                    "model": settings.ai_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                },
            )
            response.raise_for_status()
            data = response.json()
            improved = data["choices"][0]["message"]["content"].strip()
            if not improved:
                raise ValueError("The AI provider returned empty content")
    except (httpx.HTTPError, KeyError, ValueError, IndexError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The AI provider could not improve this text. Please try again.",
        ) from exc

    return ImprovementResponse(improved_text=improved, provider=settings.ai_model)
