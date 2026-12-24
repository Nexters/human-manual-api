import json

import httpx2
import pytest

from pakit.api.schemas.assessment_submissions import (
    ASSESSMENT_SUBMISSION_EXAMPLE,
    AssessmentSubmissionInput,
)
from pakit.core.openai_personal_report import request_personal_report
from pakit.services.personal_profile_builder import build_personal_prompt


@pytest.mark.parametrize("status", [200, 400])
def test_personal_report_http_settings(status: int) -> None:
    submission = AssessmentSubmissionInput.model_validate(ASSESSMENT_SUBMISSION_EXAMPLE).to_domain()
    instructions, user_prompt = build_personal_prompt(submission)

    def handle(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["Authorization"] == "Bearer test-key"
        assert json.loads(request.content) == {
            "model": "gpt-5.6-terra",
            "instructions": instructions,
            "input": user_prompt,
            "service_tier": "default",
            "reasoning": {"effort": "high"},
            "text": {"format": {"type": "text"}, "verbosity": "medium"},
            "max_output_tokens": 8000,
            "store": False,
        }
        return httpx2.Response(status, json={"id": "sample"})

    with httpx2.Client(transport=httpx2.MockTransport(handle)) as client:
        if status == 400:
            with pytest.raises(httpx2.HTTPStatusError):
                request_personal_report(submission, client=client, api_key="test-key")
        else:
            response = request_personal_report(submission, client=client, api_key="test-key")
            assert response.json()["id"] == "sample"


@pytest.mark.parametrize("status,count", [("completed", 11), ("incomplete", 11), ("completed", 10)])
def test_only_complete_personal_report_is_accepted(status: str, count: int) -> None:
    from unittest.mock import patch

    from pakit.core.openai_personal_report import generate_personal_report

    submission = AssessmentSubmissionInput.model_validate(ASSESSMENT_SUBMISSION_EXAMPLE).to_domain()
    text = "\n".join(f"## {i}. 제목\n본문" for i in range(1, count + 1)).replace(
        "## 11.", "## 💌 11."
    )
    data = {
        "status": status,
        "output": [
            {"type": "reasoning"},
            {"type": "message", "content": [{"type": "output_text", "text": text}]},
        ],
    }
    with patch(
        "pakit.core.openai_personal_report.request_personal_report",
        return_value=httpx2.Response(200, json=data),
    ):
        if status == "completed" and count == 11:
            assert generate_personal_report(submission, "test") == text
        else:
            with pytest.raises(ValueError):
                generate_personal_report(submission, "test")
