"""The conversation: one waiting place for questions, and a module for each subject."""

from mavis.conversation.documents import DocumentTalk
from mavis.conversation.habits import HabitTalk
from mavis.conversation.home import Change, HomeTalk
from mavis.conversation.just_now import JustNow, Turns
from mavis.conversation.memories import MemoryTalk
from mavis.conversation.orchestrator import Orchestrator
from mavis.conversation.preferences import PreferenceTalk
from mavis.conversation.records import RecordTalk
from mavis.conversation.reminders import ReminderTalk
from mavis.conversation.routines import RoutineTalk
from mavis.conversation.saving import SaveGate
from mavis.conversation.waiting import Question, WaitingPlace

__all__ = [
    "Change",
    "DocumentTalk",
    "HabitTalk",
    "HomeTalk",
    "JustNow",
    "MemoryTalk",
    "Orchestrator",
    "PreferenceTalk",
    "Question",
    "RecordTalk",
    "ReminderTalk",
    "RoutineTalk",
    "SaveGate",
    "Turns",
    "WaitingPlace",
]
