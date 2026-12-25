"""The AI client against a stand-in for Google's server, so the real SDK builds the
request and reads the answer."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from brewing_api import check_ai
from brewing_api.application.ai_client import ClaudeClient, GeminiClient, get_ai_client
from brewing_api.application.ai_review import RecipeReview
from brewing_api.application.batch_diagnosis import Diagnosis
from brewing_api.application.errors import DomainError
from brewing_api.application.recipe_ideas import IdeasAnswer
from brewing_api.platform.config import get_settings

REVIEW = {"summary": "Clean.", "strengths": [], "suggestions": [], "watch_for": ["pH"]}


def _answer(text: str, reason: str = "STOP") -> dict:
    content = {"role": "model", "parts": [{"text": text}]}
    return {"candidates": [{"content": content, "finishReason": reason}]}


@pytest.fixture
def google(monkeypatch):
    fake = SimpleNamespace(
        status=200,
        body=_answer(json.dumps(REVIEW)),
        requests=[],
        overloaded=set(),
        hung=set(),
        silent=set(),
        first=[],
        waits=[],
    )

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            fake.requests.append((self.path, self.headers.get("x-goog-api-key"), sent))
            status, body = fake.status, fake.body
            if any(model in self.path for model in fake.overloaded):
                status, body = 503, {"error": {"code": 503, "message": "High demand"}}
            if any(model in self.path for model in fake.hung):
                status, body = 504, {"error": {"code": 504, "message": "Deadline expired"}}
            if fake.first:
                body = fake.first.pop(0)
            if any(model in self.path for model in fake.silent):
                threading.Event().wait(1.6)
            body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr("brewing_api.application.ai_client.time.sleep", fake.waits.append)
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield fake
    server.shutdown()
    server.server_close()


def _ask(output_format=RecipeReview):
    return GeminiClient("the-key", "gemini-4-hydrogen").ask(
        "Be brief.", "Review this.", output_format, "review"
    )


def test_gemini_gets_the_question_and_the_answer_format(google):
    assert _ask().watch_for == ["pH"]
    path, key, sent = google.requests[0]
    assert path.endswith("/models/gemini-4-hydrogen:generateContent")
    assert key == "the-key"
    assert sent["systemInstruction"]["parts"][0]["text"] == "Be brief."
    assert sent["store"] is False
    config = sent["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseJsonSchema"] == RecipeReview.model_json_schema()
    assert config["thinkingConfig"] == {"thinking_level": "HIGH"}


@pytest.mark.parametrize("answer", [RecipeReview, Diagnosis, IdeasAnswer])
def test_answer_formats_follow_googles_schema_rule(answer):
    """Google rejects a $ref that has other properties next to it."""

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                assert [k for k in node if not k.startswith("$")] == []
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(answer.model_json_schema())


@pytest.mark.parametrize(
    ("status", "error", "message"),
    [
        (400, "API key not valid. Please pass a valid API key.", "check GEMINI_API_KEY"),
        (403, "Permission denied", "check GEMINI_API_KEY"),
        (404, "models/x is not found", "check GEMINI_MODEL"),
        (429, "Quota exceeded", "free daily limit"),
        (503, "Overloaded", "overloaded or not answering"),
        (501, "Unknown", r"failed \(501\)"),
    ],
)
def test_google_failures_are_plain_messages(google, status, error, message):
    google.status = status
    google.body = {"error": {"code": status, "message": error, "status": "X"}}
    with pytest.raises(DomainError, match=message):
        _ask()


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (_answer('{"summary": "cut o', "MAX_TOKENS"), "incomplete"),
        (_answer('{"summary": "wrong shape"}'), "incomplete"),
        (_answer("", "SAFETY"), "declined"),
        ({"promptFeedback": {"blockReason": "SAFETY"}}, "declined"),
    ],
)
def test_unusable_answers_are_plain_messages(google, body, message):
    google.body = body
    with pytest.raises(DomainError, match=message):
        _ask()


def test_an_overloaded_model_is_tried_again_and_then_the_backup_answers(google):
    google.overloaded = {"main-model"}
    client = GeminiClient("the-key", "main-model", "backup-model")
    assert client.ask("s", "p", RecipeReview, "review").summary == "Clean."
    asked = [path.rsplit("/", 1)[1].split(":")[0] for path, *_ in google.requests]
    assert asked == ["main-model"] * 3 + ["backup-model"]
    assert client.model == "backup-model"  # saved with the answer
    assert google.waits == [0, 2, 5, 0]


def test_a_model_google_gives_up_on_is_left_for_the_backup(google):
    google.hung = {"main-model"}
    client = GeminiClient("the-key", "main-model", "backup-model")
    assert client.ask("s", "p", RecipeReview, "review").summary == "Clean."
    assert client.model == "backup-model"
    assert len(google.requests) == 2


def test_a_silent_model_leaves_time_for_the_backup(google, monkeypatch):
    monkeypatch.setattr("brewing_api.application.ai_client.MAIN_SECONDS", 1.2)
    google.silent = {"main-model"}
    client = GeminiClient("the-key", "main-model", "backup-model")
    assert client.ask("s", "p", RecipeReview, "review").summary == "Clean."
    assert client.model == "backup-model"


@pytest.mark.parametrize(
    "useless",
    [
        _answer(""),
        {"candidates": []},
        {"candidates": [{"content": {"role": "model"}, "finishReason": "STOP"}]},
        _answer('{"summary": "cut o', "MAX_TOKENS"),
    ],
)
def test_a_useless_answer_is_asked_again_and_logged(google, caplog, useless):
    google.first = [useless]
    client = GeminiClient("the-key", "main-model", "backup-model")
    assert client.ask("s", "p", RecipeReview, "review").summary == "Clean."
    assert client.model == "main-model"
    assert len(google.requests) == 2
    assert "sent no usable review: finish " in caplog.text


def test_a_used_up_limit_is_not_retried(google):
    google.status = 429
    google.body = {"error": {"code": 429, "message": "Quota exceeded"}}
    with pytest.raises(DomainError, match="limit for this AI key"):
        GeminiClient("the-key", "main-model", "backup-model").ask("s", "p", RecipeReview, "review")
    assert len(google.requests) == 1


def test_unreachable_google_is_a_plain_message(monkeypatch):
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with pytest.raises(DomainError, match="Could not reach"):
        _ask()


def test_gemini_is_used_before_claude(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "anthropic_api_key", "claude-key")
    monkeypatch.setattr(settings, "gemini_api_key", "gemini-key")
    client = get_ai_client(settings, "AI review")
    assert isinstance(client, GeminiClient) and client.model == settings.gemini_model
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert isinstance(get_ai_client(settings, "AI review"), ClaudeClient)


def test_a_cut_off_claude_answer_is_a_plain_message():
    def parse(**_):
        raise ValueError("EOF while parsing")

    client = ClaudeClient("key", "m")
    client._client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    with pytest.raises(DomainError, match="incomplete"):
        client.ask("s", "p", IdeasAnswer, "recipe ideas")


def test_key_check_says_whether_the_key_works(google, monkeypatch, capsys):
    monkeypatch.setattr(get_settings(), "gemini_api_key", "the-key")
    google.body = _answer('{"main_grain": "barley"}')
    assert check_ai.main() == 0
    assert "WORKS" in capsys.readouterr().out
    google.status = 400
    google.body = {"error": {"code": 400, "message": "API key not valid.", "status": "X"}}
    assert check_ai.main() == 1
    assert "NOT WORKING. The AI key was rejected" in capsys.readouterr().out
    google.status, google.body = 200, _answer("")
    assert check_ai.main() == 1
    assert "NOT CONFIRMED" in capsys.readouterr().out
