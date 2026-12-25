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
# The main model's share of that time. A model can also hang without an answer, and the
# backup then still needs time for its own.
MAIN_SECONDS = 150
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
        # Each model with its waits and when it has to be done, in seconds from the start.
        if backup_model and backup_model != model:
            self._plan = [
                (model, MAIN_WAITS, MAIN_SECONDS),
                (backup_model, BACKUP_WAITS, GEMINI_SECONDS),
            ]
        else:
            self._plan = [(model, MAIN_WAITS, GEMINI_SECONDS)]

    def ask(self, system: str, prompt: str, output_format: type[Answer], what: str) -> Answer:
        """The first usable answer. A model that is overloaded or answers with nothing
        usable is asked again; after its tries, or when it hangs, the backup is asked."""
        import httpx2
        from google.genai import errors, types

        start = time.monotonic()
        tries = [(model, wait, until) for model, waits, until in self._plan for wait in waits]
        hung = set()
        incomplete = False
        for model, wait, until in tries:
            if model in hung:
                continue
            time.sleep(wait)
            left = start + until - time.monotonic()
            if left <= 1:
                continue
            self.model = model
            try:
                response = self._client.models.generate_content(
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
                if exc.code == 504:  # Google gave up on the model
                    hung.add(model)
                elif exc.code not in OVERLOADED:
                    raise self._plain(exc) from exc
            except httpx2.ConnectTimeout as exc:
                raise DomainError("Could not reach the AI service", 502) from exc
            except httpx2.TimeoutException:
                log.warning("Gemini %s gave no answer in %.0f s", model, left)
                hung.add(model)
            except httpx2.TransportError as exc:
                raise DomainError("Could not reach the AI service", 502) from exc
            else:
                answer = self._read(response, output_format, what)
                if answer is not None:
                    return answer
                incomplete = True
        if incomplete:
            raise DomainError(
                f"The AI {what} kept coming back incomplete. Your key works; try again in a "
                "few minutes",
                502,
            )
        raise DomainError(
            "Google's AI is overloaded or not answering right now. Your key and your limits "
            "are fine. The app already tried again; try once more in a few minutes",
            503,
        )

    def _read(self, response, output_format: type[Answer], what: str) -> Answer | None:
        """The answer in our format, or None when Google sent nothing usable: Gemini now
        and then ends normally with no text, or stops partway."""
        from google.genai import types

        if response.prompt_feedback and response.prompt_feedback.block_reason:
            raise DomainError(f"The AI declined the {what}", 502)
        reason = response.candidates[0].finish_reason if response.candidates else None
        if reason in (
            types.FinishReason.SAFETY,
            types.FinishReason.PROHIBITED_CONTENT,
            types.FinishReason.BLOCKLIST,
            types.FinishReason.SPII,
            types.FinishReason.RECITATION,
        ):
            raise DomainError(f"The AI declined the {what}", 502)
        text = response.text or ""
        if reason == types.FinishReason.STOP:
            try:
                return output_format.model_validate_json(text)
            except ValidationError:
                pass
        usage = response.usage_metadata
        log.warning(
            "Gemini %s sent no usable %s: finish %s, %s thinking and %s answer tokens, text %r",
            self.model,
            what,
            getattr(reason, "value", reason),
            usage and usage.thoughts_token_count,
            usage and usage.candidates_token_count,
            text[:200],
        )
        return None

    def _plain(self, exc) -> DomainError:
        # A wrong key is a 400 with "API key not valid", not a 401.
        if exc.code in (401, 403) or "api key" in (exc.message or "").lower():
            return DomainError(
                "The AI key was rejected; check GEMINI_API_KEY", 502, code="AI_KEY_REJECTED"
            )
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
