"""Puts Mavis together from its parts."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, tzinfo

from mavis.actions import ActionService, AuditTrail, SafetyPolicy
from mavis.capabilities import CapabilityRegistry
from mavis.clock import Clock, IdSource, random_id, system_clock
from mavis.config import Settings
from mavis.conversation import (
    Change,
    DocumentTalk,
    HabitTalk,
    HomeTalk,
    JustNow,
    MemoryTalk,
    Orchestrator,
    PreferenceTalk,
    RecordTalk,
    ReminderTalk,
    RoutineTalk,
    SaveGate,
    Turns,
    WaitingPlace,
)
from mavis.conversation.saving import ERASED_TEXT_WARNING
from mavis.database import Database
from mavis.diagnostics import Diagnostics
from mavis.documents import DocumentIndex
from mavis.home import HomeCapability, HomeSimulator
from mavis.language import LayeredProvider, ModelProvider, OllamaProvider, PhraseProvider
from mavis.manner import load_manner
from mavis.memory import ALL_TYPES, MemoryGate, MemoryGrant, MemoryStore, PreferenceStore
from mavis.reminders import ReminderStore
from mavis.routines import Habits, RoutineStore
from mavis.upkeep import DailyUpkeep
from mavis.when import to_local


def create_orchestrator(
    settings: Settings,
    *,
    simulator: HomeSimulator | None = None,
    provider: ModelProvider | None = None,
    clock: Clock = system_clock,
    new_id: IdSource = random_id,
    zone: tzinfo | None = None,
    model_timeout_seconds: float = 30,
    warn_on_start: Callable[[str], None] | None = None,
) -> Orchestrator:
    """Build an orchestrator around the configured database.

    By default it controls a new simulated home and understands typed phrases, then asks the
    language model in the settings, if there is one. Tests replace the home, provider, clock, IDs
    and time zone, which is otherwise this computer's, to make a conversation repeatable.
    ``warn_on_start`` is given a sentence if something private could not be erased.
    """

    def today() -> date:
        return to_local(clock(), zone).date()

    manner = load_manner()
    simulator = simulator or HomeSimulator.with_default_fixture()
    database = Database(settings.database_path)
    store = MemoryStore(database, clock=clock, zone=zone)
    upkeep = DailyUpkeep(today, store.erase_ended, lambda: database.tidy(clock()))
    upkeep()
    if warn_on_start is not None and database.has_traces():
        warn_on_start(ERASED_TEXT_WARNING)
    policy = SafetyPolicy(simulator.home)
    audit = AuditTrail(database)
    routines = RoutineStore(database, simulator.home, clock=clock)
    registry = CapabilityRegistry([HomeCapability(simulator, routines.scene_for)], clock=clock)
    memories = MemoryGate(
        store,
        MemoryGrant(read=ALL_TYPES, write=ALL_TYPES),
        policy.may_keep_personal_data,
    )
    actions = ActionService(registry, policy, audit, clock=clock, new_id=new_id)
    phrases = PhraseProvider(simulator.home, simulator.scenes)
    provider = provider or _choose_provider(
        settings, simulator, phrases, manner.tone, model_timeout_seconds
    )
    waiting = WaitingPlace(clock, policy.may_see_records)
    turns = Turns(clock)
    gate = SaveGate(policy, actions, database.has_traces)
    memory_talk = MemoryTalk(memories, gate, waiting, clock=clock, zone=zone)
    reminders = ReminderTalk(
        ReminderStore(database), gate, waiting, JustNow(turns), clock=clock, zone=zone
    )
    preference_talk = PreferenceTalk(PreferenceStore(database, clock=clock), gate)
    diagnostics = Diagnostics(
        settings,
        database,
        registry,
        actions,
        provider,
        reminders_work=lambda: reminders.is_working,
        clock=clock,
    )
    document_talk = DocumentTalk(DocumentIndex(database), gate, waiting)
    just_changed: JustNow[Change] = JustNow(turns)
    home = HomeTalk(
        actions,
        provider,
        waiting,
        just_changed,
        memory_talk.related_to,
        preference_talk.dim_level_of,
        model_timeout_seconds=model_timeout_seconds,
    )
    routine_talk = RoutineTalk(routines, phrases, policy, gate, waiting, just_changed, home.propose)
    habit_talk = HabitTalk(
        Habits(database, audit, routines, clock=clock, zone=zone),
        policy,
        gate,
        waiting,
        just_changed,
        routines.describe,
        routine_talk.ask_for_phrase,
    )
    records = RecordTalk(actions, policy, audit, waiting, diagnostics)
    return Orchestrator(
        actions,
        waiting,
        turns,
        home,
        records,
        reminders,
        # What to search for can be about anything, so documents go first. "When I say dim, use
        # 30" is a preference, and "forget routine film night" is no memory.
        [document_talk, preference_talk, routine_talk, habit_talk, memory_talk],
        manner=manner,
        name_of=preference_talk.name_of,
        upkeep=upkeep,
    )


def _choose_provider(
    settings: Settings,
    simulator: HomeSimulator,
    phrases: PhraseProvider,
    tone: str,
    timeout_seconds: float,
) -> ModelProvider:
    if not settings.language_model:
        return phrases
    # Giving up slightly earlier than the orchestrator leaves time to fall back on the phrases.
    model = OllamaProvider(
        settings.language_model,
        simulator.home,
        simulator.scenes,
        timeout_seconds=0.9 * timeout_seconds,
        tone=tone,
        lights=simulator.describe_lights,
    )
    return LayeredProvider(phrases, model)
