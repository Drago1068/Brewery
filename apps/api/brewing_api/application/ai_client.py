"""The one place the app talks to an AI provider.

A client answers one question with one structured answer. Gemini is used when
GEMINI_API_KEY is set, otherwise Claude when ANTHROPIC_API_KEY is set, otherwise the
AI features are off. Provider failures become DomainErrors the app shows as plain
messages; ``what`` names the task in those messages.
"""

from __future__ import annotations

import logging
import time
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from brewing_api.application.errors import DomainError
from brewing_api.platform.config import Settings

Answer = TypeVar("Answer", bound=BaseModel)

log = logging.getLogger(__name__)

# For all tries together. Below the web proxy's 300 s limit, so a slow answer ends in
# our own message.
GEMINI_SECONDS = 280
# Google answers 500, 502 or 503 when a model is overloaded; the next try often works.
OVERLOADED = {500, 502, 503}
# Seconds to wait before each try: the main model first, then the backup model.
MAIN_WAITS = (0, 2, 5)
BACKUP_WAITS = (0, 4)


class AiClient(Protocol):
    """``model`` names the model that gave the latest answer."""

    model: str

    def ask(self, system: str, prompt: str, output_format: type[Answer], what: str) -> Answer: ...


class GeminiClient:
    def __init__(self, api_key: str, model: str, backup_model: str = "") -> None:
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self.model = model
        self._tries = [(model, wait) for wait in MAIN_WAITS]
        if backup_model and backup_model != model:
            self._tries += [(backup_model, wait) for wait in BACKUP_WAITS]

    def ask(self, system: str, prompt: str, output_format: type[Answer], what: str) -> Answer:
        from google.genai import types

        response = self._answer(system, prompt, output_format)
        if not response.candidates:  # the prompt itself was blocked
            raise DomainError(f"The AI declined the {what}", 502)
        reason = response.candidates[0].finish_reason
        if reason == types.FinishReason.STOP:
            try:
                return output_format.model_validate_json(response.text or "")
            except ValidationError as exc:
                raise DomainError(f"The AI {what} came back incomplete; try again", 502) from exc
        if reason in (
            types.FinishReason.SAFETY,
            types.FinishReason.PROHIBITED_CONTENT,
            types.FinishReason.BLOCKLIST,
            types.FinishReason.SPII,
            types.FinishReason.RECITATION,
        ):
            raise DomainError(f"The AI declined the {what}", 502)
        raise DomainError(f"The AI {what} came back incomplete; try again", 502)

    def _answer(self, system: str, prompt: str, output_format: type[Answer]):
        """Google's raw answer, trying again and then on the backup model when overloaded."""
        import httpx2
        from google.genai import errors, types

        deadline = time.monotonic() + GEMINI_SECONDS
        for model, wait in self._tries:
            time.sleep(wait)
            left = deadline - time.monotonic()
            if left <= 1:
                break
            self.model = model
            try:
                return self._client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        http_options=types.HttpOptions(timeout=int(left * 1000)),
                        system_instruction=system,
                        response_mime_type="application/json",
                        response_json_schema=output_format.model_json_schema(),
                        thinking_config=types.ThinkingConfig(
                            thinking_level=types.ThinkingLevel.HIGH
                        ),
                        # Keep the prompt and answer out of the Google project's request log.
                        store=False,
                    ),
                )
            except errors.APIError as exc:
                log.warning(
                    "Gemini %s answered %s %s: %s", model, exc.code, exc.status, exc.message
                )
                if exc.code not in OVERLOADED:
                    raise self._plain(exc) from exc
            except httpx2.TimeoutException as exc:
                raise DomainError("The AI took too long to answer; try again", 504) from exc
            except httpx2.TransportError as exc:
                raise DomainError("Could not reach the AI service", 502) from exc
        raise DomainError(
            "Google's AI servers are overloaded right now. Your key and your limits are fine. "
            "The app already tried several times; try again in a few minutes",
            503,
        )

    def _plain(self, exc) -> DomainError:
        # A wrong key is a 400 with "API key not valid", not a 401.
        if exc.code in (401, 403) or "api key" in (exc.message or "").lower():
            return DomainError("The AI key was rejected; check GEMINI_API_KEY", 502)
        if exc.code == 404:
            return DomainError(f"Google has no model named {self.model}; check GEMINI_MODEL", 502)
        if exc.code == 429:
            return DomainError(
                "Google's limit for this AI key is used up. Try again in a minute; if it keeps "
                "happening, the free daily limit or the prepaid credit has run out",
                503,
            )
        return DomainError(f"The AI service failed ({exc.code})", 502)


class ClaudeClient:
    def __init__(self, api_key: str, model: str) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def ask(self, system: str, prompt: str, output_format: type[Answer], what: str) -> Answer:
        import anthropic

        try:
            response = self._client.beta.messages.parse(
                model=self.model,
                max_tokens=20_000,
                system=system,
                thinking={"type": "adaptive"},
                output_config={"effort": "high"},
                # On a policy decline, let the API retry on its default fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=[{"role": "user", "content": prompt}],
                output_format=output_format,
            )
        except anthropic.AuthenticationError as exc:
            raise DomainError("The AI key was rejected; check ANTHROPIC_API_KEY", 502) from exc
        except anthropic.RateLimitError as exc:
            raise DomainError("The AI service is busy; try again in a minute", 503) from exc
        except anthropic.APIStatusError as exc:
            raise DomainError(f"The AI service failed ({exc.status_code})", 502) from exc
        except anthropic.APIConnectionError as exc:
            raise DomainError("Could not reach the AI service", 502) from exc
        except ValueError as exc:  # cut off mid-answer, so it doesn't fit the format
            raise DomainError(f"The AI {what} came back incomplete; try again", 502) from exc
        if response.stop_reason == "refusal":
            raise DomainError(f"The AI declined the {what}", 502)
        if response.parsed_output is None:
            raise DomainError(f"The AI {what} came back incomplete ({response.stop_reason})", 502)
        return response.parsed_output


def ai_enabled(settings: Settings) -> bool:
    return bool(settings.gemini_api_key or settings.anthropic_api_key)


def get_ai_client(settings: Settings, feature: str) -> AiClient:
    if settings.gemini_api_key:
        return GeminiClient(
            settings.gemini_api_key, settings.gemini_model, settings.gemini_backup_model
        )
    if settings.anthropic_api_key:
        return ClaudeClient(settings.anthropic_api_key, settings.ai_review_model)
    raise DomainError(
        f"{feature} is off. Set GEMINI_API_KEY on the server to turn it on.",
        503,
        code="AI_REVIEW_OFF",
    )
