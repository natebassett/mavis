"""What a language model is given, what it may answer, and how its answers are checked."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from queue import Empty, Queue
from threading import Thread
from typing import Any, Protocol

from mavis.capabilities import Source
from mavis.validation import freeze_mapping, normalise_identifier, normalise_name, set_fields


class ModelError(Exception):
    """Base class for a model that could not give a usable answer."""


class ModelUnavailableError(ModelError):
    """Raised when a model is missing, stopped or too slow."""


class InvalidModelOutputError(ModelError, ValueError):
    """Raised when an answer does not follow the contract."""


@dataclass(frozen=True, slots=True)
class Prompt:
    """One message to answer.

    ``question`` is one that Mavis asked and is still waiting on, and ``earlier`` holds the
    messages that led to it.
    ``memories`` holds only what the person asking is allowed to know.
    ``it`` is the ID of the one device this person just changed, if there is one.
    ``dim_to`` is their usual dim level. Only Mavis's own rules use it.
    """

    message: str
    earlier: tuple[str, ...] = ()
    memories: tuple[str, ...] = ()
    question: str = ""
    it: str = ""
    dim_to: int | None = None


@dataclass(frozen=True, slots=True)
class Reply:
    """Something to say. It never means that an action happened."""

    text: str

    def __post_init__(self) -> None:
        set_fields(self, text=normalise_name(self.text, "text", InvalidModelOutputError))


@dataclass(frozen=True, slots=True)
class Clarification:
    """A question to ask because the request was unclear."""

    question: str

    def __post_init__(self) -> None:
        question = normalise_name(self.question, "question", InvalidModelOutputError)
        set_fields(self, question=question)


@dataclass(frozen=True, slots=True)
class ActionProposal:
    """An action to take. It is checked like any other request and may be refused."""

    capability: str
    action: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    # Counted as the model's unless Mavis's own rules say otherwise, because it has fewer rights.
    source: Source = Source.MODEL

    def __post_init__(self) -> None:
        error = InvalidModelOutputError
        if _is_deeper_than(_DEEPEST_PARAMETERS, self.parameters):
            raise error("The proposed parameters are nested too deeply.")
        set_fields(
            self,
            capability=normalise_identifier(self.capability, "capability", error),
            action=normalise_identifier(self.action, "action", error),
            parameters=freeze_mapping(self.parameters, "parameters", error),
        )


Output = Reply | Clarification | ActionProposal


class ModelProvider(Protocol):
    """Anything that can answer a prompt, such as the fixed phrases or a local model."""

    name: str

    def respond(self, prompt: Prompt) -> Output | None:
        """Answer the prompt, or return None to leave it to Mavis's built-in replies.

        Raises:
            ModelError: The model is unavailable or gave an unusable answer.
        """
        ...

    def problem(self) -> str | None:
        """Say why it cannot answer at the moment, or return None if it can."""
        ...


_LONGEST_ANSWER = 20_000
_DEEPEST_PARAMETERS = 5
_OUTPUT_TYPES = {"reply": Reply, "clarification": Clarification, "action": ActionProposal}


def parse_output(raw: str | Mapping[str, Any]) -> Output:
    """Check a model's JSON answer, such as ``{"type": "reply", "text": "Hello"}``.

    Raises:
        InvalidModelOutputError: The answer is too long, is not JSON, or has missing, extra,
            repeated or wrong fields.
    """
    if isinstance(raw, str):
        if len(raw) > _LONGEST_ANSWER:
            raise InvalidModelOutputError("The model's answer is too long.")
        try:
            raw = json.loads(raw, object_pairs_hook=_without_repeats)
        except (ValueError, RecursionError) as error:
            raise InvalidModelOutputError("The model's answer is not valid JSON.") from error
    if not isinstance(raw, Mapping):
        raise InvalidModelOutputError("The model's answer must be a JSON object.")

    values = dict(raw)
    kind = values.pop("type", None)
    output_type = _OUTPUT_TYPES.get(kind) if isinstance(kind, str) else None
    if output_type is None:
        raise InvalidModelOutputError("The model's answer has an unknown type.")
    # A model cannot say where its answer came from.
    if set(values) != {item.name for item in fields(output_type)} - {"source"}:
        raise InvalidModelOutputError(f"The model's {kind} answer has missing or extra fields.")
    return output_type(**values)


def _without_repeats(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Refuse JSON that gives a field twice, where Python would silently use the last."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("A field is repeated.")
    return values


def _is_deeper_than(limit: int, value: Any) -> bool:
    """Whether containers are nested more than ``limit`` deep, found without recursion."""
    level = [value]
    for _ in range(limit + 1):
        level = [
            item
            for container in level
            if isinstance(container, (Mapping, list, tuple))
            for item in (container.values() if isinstance(container, Mapping) else container)
        ]
    return bool(level)


def consult(provider: ModelProvider, prompt: Prompt, timeout_seconds: float) -> Output | None:
    """Ask a provider, giving up after the timeout so that a late answer is never used.

    Raises:
        ModelError: There is no usable answer. Nothing may be done in that case. A lost
            connection counts, but a bug in the provider is raised as it is.
    """
    answers: Queue[tuple[Any, Exception | None]] = Queue()

    def ask() -> None:
        try:
            answers.put((provider.respond(prompt), None))
        except OSError as error:
            unavailable = ModelUnavailableError("The language model could not be reached.")
            unavailable.__cause__ = error
            answers.put((None, unavailable))
        except Exception as error:
            answers.put((None, error))

    # A daemon thread cannot stop Mavis from closing if the model never answers.
    Thread(target=ask, name="language-model", daemon=True).start()
    try:
        output, error = answers.get(timeout=timeout_seconds)
    except Empty:
        raise ModelUnavailableError("The language model took too long to answer.") from None
    if error is not None:
        raise error
    if output is not None and not isinstance(output, Output):
        raise InvalidModelOutputError("The model's answer is not a recognised type.")
    return output
