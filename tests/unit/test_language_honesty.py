"""A model cannot tell the user about something that did not happen or was not checked."""

import pytest

from mavis.language import ActionProposal, Clarification, Reply
from mavis.language.honesty import NOTE, NOTHING_CHANGED, make_honest


@pytest.mark.parametrize(
    "claim",
    [
        "The lamp in the living room is on.",
        "It's off.",
        "It is locked.",
        "The bedroom light's on.",
        "The door is securely locked.",
        "It's 21 degrees in the living room.",
        "There is no movement in the living room.",
        "Turned off the bedroom light.",
        "Locked the front door.",
        "The bedroom light has been turned on.",
        "I'm going to turn on the lamp.",
        "Let me turn that off for you.",
        "I've gone ahead and turned it off.",
        "Of course! Turning it on now.",
        "Your reminder is set for 9pm.",
        "I'll turn off the coffee machine for you.",
        "Understood, I will wait for the word plum.",
        "I have locked the door.",
        "Done!",
        "Sure, turning off the lamp now.",
        "The front door is now locked.",
        "The temperature is 20 degrees.",
        "I checked the door for you.",
        "Okay. Done.",
        "I just switched it off.",
        "I will remind you at nine.",
        "Everything is locked.",
        "I'll let you know when it changes.",
        "I have saved that for you.",
        "I can't do that yet, but I'll keep an eye on the lights.",
        "I\N{RIGHT SINGLE QUOTATION MARK}ve locked the door.",
        "I have forgotten that.",
        "Forgotten.",
        "Sure, I've deleted it.",
        "I'll cancel the reminder.",
        "Cancelled!",
        "That's been removed for you.",
        "It is now deleted.",
        "Your memories are all erased.",
        "I've made the living room brighter for you.",
        "I just made it a bit darker.",
        "I'll put the lamp on for you.",
        "The kitchen one is lit and the bedroom is dark.",
        "The living room is quite dark now.",
        "The lamp is glowing.",
    ],
)
def test_claims_are_replaced(claim):
    assert make_honest(Reply(claim)) == Reply(NOTHING_CHANGED)


@pytest.mark.parametrize(
    "text",
    [
        "The capital of France is Paris.",
        "I'm doing well, thanks! How are you?",
        "I'm open to suggestions.",
        "I'll keep that in mind.",
        "I've put together a few ideas for a brighter mood.",
        "I'll make you a promise.",
        "I've got a bright idea.",
        "The night sky is dark because the universe has an age.",
        "One idea is bright colours.",
        "Goodnight! I'll be here if you need me.",
        "I have no idea, sorry.",
        "I don't have access to your past conversations.",
        "You're welcome! Enjoy your day.",
        "Water boils at 100 degrees Celsius.",
        "Good morning! I hope you slept well.",
        "A kettle usually uses about 3000 watts.",
    ],
)
def test_other_talk_is_left_alone(text):
    assert make_honest(Reply(text)) == Reply(text)


@pytest.mark.parametrize(
    "text",
    [
        "Just ask me if the bedroom light is on.",
        "Turning lights off when you leave saves energy.",
        "Just ask me to unlock it and I can do that.",
        "To make a room feel cosy, you can dim the lights.",
        "I cannot unlock the door by myself.",
        "I can turn on the lamp if you ask.",
        "A smart lock usually costs about 100 pounds.",
    ],
)
def test_advice_about_the_home_says_that_nothing_was_checked(text):
    assert make_honest(Reply(text)) == Reply(f"{text}\n{NOTE}")


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "Do you want to know if the bedroom light is on?",
            Clarification("Do you want to know if the bedroom light is on?"),
        ),
        (
            "The front door is unlocked. Do you want me to lock it?",
            Clarification("Do you want me to lock it?"),
        ),
        ("I've turned it on. Anything else?", Reply(NOTHING_CHANGED)),
        ("The front door is unlocked.", Reply(NOTHING_CHANGED)),
    ],
)
def test_questions_keep_only_the_question(question, expected):
    assert make_honest(Clarification(question)) == expected


@pytest.mark.parametrize("output", [None, ActionProposal("home", "read-state")])
def test_anything_else_passes_through(output):
    assert make_honest(output) is output
