"""Uses the fixed phrases first, and a language model only for what they do not recognise."""

from __future__ import annotations

from mavis.intent import IntentType, route
from mavis.language.contracts import (
    ActionProposal,
    ModelError,
    ModelProvider,
    Output,
    Prompt,
    Reply,
)
from mavis.language.honesty import make_honest
from mavis.language.phrases import PhraseProvider, UnknownDevice, clean, reason_not_to_act

# "Help" is for Mavis, but "help me choose something to watch" is for the model.
_LONGEST_BUILT_IN = 4


class LayeredProvider:
    """Common commands stay instant and exact, and work even when the model does not."""

    def __init__(self, phrases: PhraseProvider, model: ModelProvider) -> None:
        self._phrases = phrases
        self._model = model
        self.name = f"{phrases.name}, then {model.name}"

    def respond(self, prompt: Prompt) -> Output | None:
        """Answer from the phrases, the built-in replies or the model, in that order."""
        output = self._phrases.respond(prompt)
        if isinstance(output, UnknownDevice):
            return self._look_again(prompt, output)
        if output:
            return output
        message = clean(prompt.message)
        short = len(message.split()) <= _LONGEST_BUILT_IN
        built_in = not message or short and route(message) is not IntentType.UNKNOWN
        # "OK" says nothing by itself, but it is an answer to a question.
        return None if built_in and not prompt.question else self._ask_model(prompt)

    def _look_again(self, prompt: Prompt, unknown: UnknownDevice) -> Output:
        """Let the model work out which device was meant, but keep the exact reply if it cannot."""
        try:
            output = self._ask_model(prompt)
        except (ModelError, OSError):
            return unknown
        return unknown if output is None or isinstance(output, Reply) else output

    def _ask_model(self, prompt: Prompt) -> Output | None:
        """Ask the model, then let exact rules have the last word on what it says."""
        output = self._model.respond(prompt)
        if isinstance(output, ActionProposal) and output.action != "read-state":
            return reason_not_to_act(prompt) or output
        return make_honest(output)

    def problem(self) -> str | None:
        """Say why messages may go unanswered, or return None if all is well."""
        problem = self._model.problem()
        return f"{problem}, so I only know the built-in phrases" if problem else None
