import httpx
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import (
    LLMError,
    LLMNotConfiguredError,
    LLMResponseError,
    LLMUnavailableError,
)
from app.generation.llm_client import SchemaT

UNAVAILABLE_STATUS_CODES = {408, 429}
AUTH_STATUS_CODES = {401, 403}


def translate_api_error(exc: errors.APIError) -> LLMError:
    """Map a Gemini API error to the matching domain error."""
    code = getattr(exc, "code", None)
    if code in AUTH_STATUS_CODES:
        return LLMNotConfiguredError("Gemini rejected the API key")
    if code in UNAVAILABLE_STATUS_CODES or (isinstance(code, int) and code >= 500):
        return LLMUnavailableError(f"Gemini is unavailable (status {code})")
    return LLMError(f"Gemini request failed (status {code})")


class GeminiClient:
    """LLMClient implementation backed by the Google Gemini API."""

    def __init__(
        self,
        api_key: str | None,
        model: str,
        timeout_seconds: int,
        sdk_client: genai.Client | None = None,
    ) -> None:
        if sdk_client is None:
            if not api_key:
                raise LLMNotConfiguredError("GEMINI_API_KEY is not set")
            sdk_client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=timeout_seconds * 1000),
            )
        self._client = sdk_client
        self._model = model

    def generate_structured(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except errors.APIError as exc:
            raise translate_api_error(exc) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError("Could not reach the Gemini service") from exc

        text = response.text
        if not text:
            raise LLMResponseError("Gemini returned an empty response")

        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            raise LLMResponseError("Gemini output did not match the schema") from exc


def build_llm_client(settings: Settings) -> GeminiClient:
    """Create the configured LLM client; fails clearly if the key is missing."""
    return GeminiClient(
        api_key=settings.gemini_api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
