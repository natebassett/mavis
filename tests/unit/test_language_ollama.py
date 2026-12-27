"""Ollama requests, answers and health checks over local HTTP."""

import json
import socket
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from mavis.home import DeviceAction, create_default_fixture
from mavis.language import (
    ActionProposal,
    Clarification,
    InvalidModelOutputError,
    ModelUnavailableError,
    OllamaProvider,
    Prompt,
    Reply,
    consult,
)

MODEL = "mavis-test"
MESSAGE = "I can barely see in here."


def chat_answer(content):
    return json.dumps({"message": {"content": content}}).encode()


REPLY_BODY = chat_answer('{"type": "reply", "text": "Hello."}')


@pytest.fixture
def ollama_server():
    requests = []
    answers = deque()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.answer(json.loads(body))

        def do_GET(self):
            self.answer(None)

        def answer(self, request_body):
            requests.append((self.command, self.path, request_body))
            status, body, *promised = answers.popleft()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(*promised or [len(body)]))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", answers, requests
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture
def closed_url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"


@pytest.fixture
def home():
    return create_default_fixture()


@pytest.fixture
def provider(ollama_server, home):
    url, _, _ = ollama_server
    return OllamaProvider(MODEL, home.home, home.scenes, url=url)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('{"type": "reply", "text": "Hello."}', Reply("Hello.")),
        ('{"type": "clarification", "question": "Which light?"}', Clarification("Which light?")),
        (
            '{"type": "action", "capability": "home", "action": "set-power",'
            ' "parameters": {"device_id": "bedroom-light", "power": true}}',
            ActionProposal("home", "set-power", {"device_id": "bedroom-light", "power": True}),
        ),
    ],
    ids=["reply", "clarification", "action"],
)
def test_chat_answer_becomes_an_output(provider, ollama_server, content, expected):
    _, answers, _ = ollama_server
    answers.append((200, chat_answer(content)))

    assert provider.respond(Prompt(MESSAGE)) == expected


def test_chat_sends_the_settings_and_the_message(provider, ollama_server):
    _, answers, requests = ollama_server
    answers.append((200, REPLY_BODY))

    provider.respond(Prompt(MESSAGE))

    ((method, path, body),) = requests
    assert (method, path) == ("POST", "/api/chat")
    assert body["model"] == MODEL
    assert body["stream"] is False
    assert body["think"] is False
    assert body["options"]["temperature"] == 0
    system, user = body["messages"]
    assert system["role"] == "system"
    assert "bedroom-light" in system["content"]
    assert user == {"role": "user", "content": MESSAGE}


def test_chat_sends_the_conversation_so_far(provider, ollama_server):
    _, answers, requests = ollama_server
    answers.append((200, REPLY_BODY))

    provider.respond(Prompt("yes", (MESSAGE,), ("I like lamps",), "Shall I turn on a light?"))

    ((_, _, body),) = requests
    first, question, answer = body["messages"][1:]
    assert first == {"role": "user", "content": MESSAGE}
    assert question["role"] == "assistant"
    assert json.loads(question["content"])["question"] == "Shall I turn on a light?"
    assert answer == {"role": "user", "content": "What you know about me:\n- I like lamps\n\nyes"}


def test_chat_sends_the_lights_as_they_are_at_that_moment(ollama_server, home):
    url, answers, requests = ollama_server
    now = ["The lamp is off."]
    provider = OllamaProvider(MODEL, home.home, home.scenes, url=url, lights=lambda: now)
    for light in ("The lamp is off.", "The lamp is on."):
        now[:] = [light]
        answers.append((200, REPLY_BODY))
        provider.respond(Prompt(MESSAGE, memories=("I like lamps",)))

    first, second = (body["messages"] for _, _, body in requests)
    assert second[-1]["content"] == (
        "The lights now:\n- The lamp is on.\n\n"
        f"What you know about me:\n- I like lamps\n\n{MESSAGE}"
    )
    assert "- The lamp is off." in first[-1]["content"]
    # Ollama only has to read instructions that change.
    assert first[0] == second[0]


def test_the_instructions_ask_for_the_tone(ollama_server, home):
    url, answers, requests = ollama_server
    answers.append((200, REPLY_BODY))

    OllamaProvider(MODEL, home.home, (), url=url, tone="Be {odd}.").respond(Prompt(MESSAGE))

    assert "short sentences. Be {odd}.\n" in requests[0][2]["messages"][0]["content"]


@pytest.mark.parametrize("has_scenes", [True, False], ids=["one-scene", "no-scenes"])
def test_schema_limits_actions_to_this_home(ollama_server, home, has_scenes):
    url, answers, requests = ollama_server
    scenes = home.scenes[:1] if has_scenes else ()
    provider = OllamaProvider(MODEL, home.home, scenes, url=url)
    answers.append((200, REPLY_BODY))

    provider.respond(Prompt(MESSAGE))

    ((_, _, body),) = requests
    choices = [branch["properties"] for branch in body["format"]["anyOf"]]
    actions = [choice for choice in choices if choice["type"]["const"] == "action"]
    assert [choice["type"]["const"] for choice in choices if choice not in actions] == [
        "clarification",
        "reply",
    ]
    targets = {}
    for choice in actions:
        name = choice["action"]["const"]
        target = "scene_id" if name == "apply-scene" else "device_id"
        targets[name] = set(choice["parameters"]["properties"][target]["enum"])
    expected = {
        action.value: {
            device.device_id for device in home.home.devices if action in device.supported_actions
        }
        for action in DeviceAction
    }
    if scenes:
        expected["apply-scene"] = {scene.scene_id for scene in scenes}
    assert targets == expected


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        chat_answer("{"),
        b"{}",
        chat_answer('{"type": "unknown"}'),
        chat_answer(""),
        chat_answer('{"type": "reply", "text": " "}'),
        chat_answer(None),
    ],
    ids=["broken-body", "broken", "no-message", "unknown-type", "empty", "blank", "nothing"],
)
def test_invalid_chat_answer_is_refused(provider, ollama_server, body):
    _, answers, _ = ollama_server
    answers.append((200, body))

    with pytest.raises(InvalidModelOutputError):
        provider.respond(Prompt(MESSAGE))


@pytest.mark.parametrize("listening", [True, False], ids=["server-error", "connection-refused"])
def test_consult_reports_ollama_unavailable(ollama_server, closed_url, home, listening):
    url, answers, _ = ollama_server
    answers.append((500, b'{"error": "server error"}'))
    provider = OllamaProvider(
        MODEL, home.home, home.scenes, url=url if listening else closed_url, timeout_seconds=3
    )

    with pytest.raises(ModelUnavailableError, match="could not be reached"):
        consult(provider, Prompt(MESSAGE), 5)


def test_an_answer_cut_short_counts_as_unavailable(provider, ollama_server):
    _, answers, _ = ollama_server
    answers.append((200, REPLY_BODY, len(REPLY_BODY) + 100))

    with pytest.raises(ModelUnavailableError):
        consult(provider, Prompt(MESSAGE), 5)


def test_chat_ignores_the_environment_proxy(ollama_server, closed_url, home, monkeypatch):
    url, answers, _ = ollama_server
    monkeypatch.delenv("REQUEST_METHOD", raising=False)
    monkeypatch.setenv("HTTP_PROXY", closed_url)
    monkeypatch.setenv("NO_PROXY", "example.invalid")
    provider = OllamaProvider(MODEL, home.home, home.scenes, url=url)
    answers.append((200, REPLY_BODY))

    assert provider.respond(Prompt(MESSAGE)) == Reply("Hello.")


@pytest.mark.parametrize(
    ("model", "installed", "expected"),
    [
        (MODEL, MODEL, None),
        (MODEL, "another-model", f"Ollama does not have {MODEL}"),
        (MODEL, f"{MODEL}:latest", None),
        (f"{MODEL}:latest", MODEL, None),
    ],
    ids=["healthy", "missing-model", "installed-latest", "requested-latest"],
)
def test_problem_checks_installed_models(ollama_server, home, model, installed, expected):
    url, answers, requests = ollama_server
    answers.append((200, json.dumps({"models": [{"name": installed}]}).encode()))
    provider = OllamaProvider(model, home.home, home.scenes, url=url)

    assert provider.problem() == expected
    assert requests == [("GET", "/api/tags", None)]


def test_problem_reports_ollama_not_running(closed_url, home):
    provider = OllamaProvider(MODEL, home.home, home.scenes, url=closed_url)

    assert provider.problem() == "Ollama is not running"


def test_problem_rejects_an_unrecognised_response(provider, ollama_server):
    _, answers, _ = ollama_server
    answers.append((200, b'{"status": "ok"}'))

    assert provider.problem() == "Ollama is not running"
