"""Puts Mavis together from its parts."""

from __future__ import annotations

from mavis.actions import ActionService, AuditTrail, SafetyPolicy
from mavis.capabilities import CapabilityRegistry
from mavis.clock import Clock, IdSource, random_id, system_clock
from mavis.config import Settings
from mavis.conversation import (
    HomeTalk,
    MemoryTalk,
    Orchestrator,
    RecordTalk,
    SaveGate,
    Turns,
    WaitingPlace,
)
from mavis.database import Database
from mavis.diagnostics import Diagnostics
from mavis.home import HomeCapability, HomeSimulator
from mavis.language import LayeredProvider, ModelProvider, OllamaProvider, PhraseProvider
from mavis.memory import ALL_TYPES, MemoryGate, MemoryGrant, MemoryStore


def create_orchestrator(
    settings: Settings,
    *,
    simulator: HomeSimulator | None = None,
    provider: ModelProvider | None = None,
    clock: Clock = system_clock,
    new_id: IdSource = random_id,
    model_timeout_seconds: float = 30,
) -> Orchestrator:
    """Build an orchestrator around the configured database.

    By default it controls a new simulated home and understands typed phrases, then asks the
    language model in the settings, if there is one. Tests replace the home, provider, clock and
    IDs to make a conversation repeatable.
    """
    simulator = simulator or HomeSimulator.with_default_fixture()
    database = Database(settings.database_path)
    database.tidy(clock())
    policy = SafetyPolicy(simulator.home)
    audit = AuditTrail(database)
    registry = CapabilityRegistry([HomeCapability(simulator)], clock=clock)
    memories = MemoryGate(
        MemoryStore(database),
        MemoryGrant(read=ALL_TYPES, write=frozenset({"general"})),
        policy.may_use_memories,
    )
    actions = ActionService(registry, policy, audit, clock=clock, new_id=new_id)
    provider = provider or _choose_provider(settings, simulator, model_timeout_seconds)
    diagnostics = Diagnostics(settings, database, registry, actions, provider, clock=clock)

    waiting = WaitingPlace(clock, policy.may_see_records)
    turns = Turns(clock)
    memory_talk = MemoryTalk(memories, SaveGate(policy, actions))
    home = HomeTalk(
        actions,
        provider,
        waiting,
        turns,
        memory_talk.related_to,
        model_timeout_seconds=model_timeout_seconds,
    )
    records = RecordTalk(actions, policy, audit, waiting, diagnostics)
    return Orchestrator(actions, waiting, turns, home, records, [memory_talk])


def _choose_provider(
    settings: Settings, simulator: HomeSimulator, timeout_seconds: float
) -> ModelProvider:
    home, scenes = simulator.home, simulator.scenes
    phrases = PhraseProvider(home, scenes)
    if not settings.language_model:
        return phrases
    # Giving up slightly earlier than the orchestrator leaves time to fall back on the phrases.
    model = OllamaProvider(
        settings.language_model, home, scenes, timeout_seconds=0.9 * timeout_seconds
    )
    return LayeredProvider(phrases, model)
