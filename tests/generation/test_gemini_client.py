from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from app.core.exceptions import (
    LLMError,
    LLMNotConfiguredError,
    LLMResponseError,
    LLMUnavailableError,
)
from app.generation.gemini_client import GeminiClient, translate_api_error


class Sample(BaseModel):
    answer: str


class FakeModels:
    def __init__(self, outcome: Any) -> None:
        self._outcome = outcome
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return SimpleNamespace(text=self._outcome)


def make_client(outcome: Any) -> tuple[GeminiClient, FakeModels]:
    models = FakeModels(outcome)
    sdk = SimpleNamespace(models=models)
    client = GeminiClient(
        api_key=None, model="test-model", timeout_seconds=5, sdk_client=sdk
    )
    return client, models


def test_missing_api_key_raises_not_configured() -> None:
    with pytest.raises(LLMNotConfiguredError):
        GeminiClient(api_key=None, model="m", timeout_seconds=5)


def test_valid_json_is_parsed_into_schema() -> None:
    client, models = make_client('{"answer": "42"}')

    result = client.generate_structured("question?", Sample)

    assert result.answer == "42"
    assert models.calls[0]["model"] == "test-model"
    assert models.calls[0]["contents"] == "question?"


@pytest.mark.parametrize(
    "outcome",
    [None, "", "not json at all", '{"wrong_field": 1}'],
)
def test_bad_output_raises_response_error(outcome: Any) -> None:
    client, _ = make_client(outcome)

    with pytest.raises(LLMResponseError):
        client.generate_structured("question?", Sample)


def test_network_failure_raises_unavailable() -> None:
    client, _ = make_client(httpx.ConnectTimeout("timeout"))

    with pytest.raises(LLMUnavailableError):
        client.generate_structured("question?", Sample)


@pytest.mark.parametrize(
    "code, expected",
    [
        (401, LLMNotConfiguredError),
        (403, LLMNotConfiguredError),
        (429, LLMUnavailableError),
        (503, LLMUnavailableError),
        (400, LLMError),
    ],
)
def test_api_error_codes_are_translated(code: int, expected: type[LLMError]) -> None:
    error = translate_api_error(SimpleNamespace(code=code))  # type: ignore[arg-type]

    assert type(error) is expected
