"""개인 유료 설명서 생성용 Responses API 요청."""

import re

import httpx2

from pakit.domain.assessment_submission import AssessmentSubmission
from pakit.services.personal_profile_builder import build_personal_prompt

PERSONAL_MODEL = "gpt-5.6-terra"


def request_personal_report(
    submission: AssessmentSubmission, *, client: httpx2.Client, api_key: str
) -> httpx2.Response:
    instructions, user_prompt = build_personal_prompt(submission)
    response = client.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": PERSONAL_MODEL,
            "instructions": instructions,
            "input": user_prompt,
            "service_tier": "default",
            "reasoning": {"effort": "high"},
            "text": {"format": {"type": "text"}, "verbosity": "medium"},
            "max_output_tokens": 8000,
            "store": False,
        },
        timeout=240.0,
    )
    response.raise_for_status()
    return response


def generate_personal_report(submission: AssessmentSubmission, api_key: str) -> str:
    with httpx2.Client() as client:
        data = request_personal_report(submission, client=client, api_key=api_key).json()
    if data.get("status") != "completed":
        raise ValueError("Incomplete response")
    text = "\n".join(
        part["text"]
        for item in data["output"]
        if item.get("type") == "message"
        for part in item["content"]
        if part.get("type") == "output_text"
    ).strip()
    chapters = re.split(r"(?m)^##\s*(?:💌\s*)?(\d+)\.\s*", text)
    if chapters[1::2] != [str(i) for i in range(1, 12)] or any(
        not chapter.partition("\n")[2].strip() for chapter in chapters[2::2]
    ):
        raise ValueError("Missing chapter")
    return text
