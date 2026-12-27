"""Puts Mavis together from its parts."""

from __future__ import annotations

from mavis.actions import SafetyPolicy
from mavis.config import Settings
from mavis.database import Database
from mavis.home import HomeSimulator
from mavis.memory import ALL_TYPES, MemoryGate, MemoryGrant, MemoryStore
from mavis.orchestrator import Orchestrator


def create_orchestrator(settings: Settings) -> Orchestrator:
    """Build an orchestrator around the simulated home and the configured database."""
    simulator = HomeSimulator.with_default_fixture()
    policy = SafetyPolicy(simulator.home)
    memories = MemoryGate(
        MemoryStore(Database(settings.database_path)),
        MemoryGrant(read=ALL_TYPES, write=frozenset({"general"})),
        policy.may_use_memories,
    )
    return Orchestrator(memories)
