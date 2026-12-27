"""Intents match whole words, ignore negated instructions and prefer requests to greetings."""

import pytest

from mavis.intent import IntentType, route


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello", IntentType.GREETING),
        ("good   morning", IntentType.GREETING),
        ("goodbye", IntentType.GOODBYE),
        ("what can you do?", IntentType.HELP),
        ("system status", IntentType.STATUS),
        ("Remember that I like spicy food", IntentType.REMEMBER),
        ("What do you remember about me?", IntentType.RECALL),
        ("do you remember my name", IntentType.RECALL),
        ("don\N{RIGHT SINGLE QUOTATION MARK}t you remember my name?", IntentType.RECALL),
        ("hi, what can you do", IntentType.HELP),
        ("random sentence here", IntentType.UNKNOWN),
        ("", IntentType.UNKNOWN),
    ],
)
def test_recognised_requests(text, expected):
    assert route(text) is expected


@pytest.mark.parametrize(
    "text",
    ["which lights are on", "what is this", "are they home", "white noise on", "helpful tips"],
)
def test_keywords_inside_other_words_do_not_match(text):
    assert route(text) is IntentType.UNKNOWN


@pytest.mark.parametrize(
    "text",
    [
        "don't remember this",
        "Don\N{RIGHT SINGLE QUOTATION MARK}t  remember this",
        "dont remember this",
        "please do not remember that",
        "never save this",
        "I can't remember my password",
        "I cannot remember that",
    ],
)
def test_negated_instructions_do_not_match(text):
    assert route(text) is IntentType.UNKNOWN
