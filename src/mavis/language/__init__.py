"""Understanding messages: the language model contract and the providers that meet it."""

from mavis.language.contracts import (
    ActionProposal,
    Clarification,
    InvalidModelOutputError,
    ModelError,
    ModelProvider,
    ModelUnavailableError,
    Output,
    Prompt,
    Reply,
    consult,
    parse_output,
)
from mavis.language.layered import LayeredProvider
from mavis.language.ollama import OllamaProvider
from mavis.language.phrases import PhraseProvider, agrees, clean, split_commands
from mavis.language.scripted import ScriptedProvider

__all__ = [
    "ActionProposal",
    "Clarification",
    "InvalidModelOutputError",
    "LayeredProvider",
    "ModelError",
    "ModelProvider",
    "ModelUnavailableError",
    "OllamaProvider",
    "Output",
    "PhraseProvider",
    "Prompt",
    "Reply",
    "ScriptedProvider",
    "agrees",
    "clean",
    "consult",
    "parse_output",
    "split_commands",
]
