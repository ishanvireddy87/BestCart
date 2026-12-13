"""Checkpoint storage for pausing and resuming runs, with our state types explicitly allowed.

LangGraph saves the graph state at every step and, in a future version, will refuse to load
types it has not been told about. The allowed list is built from the modules whose models and
enums can appear in the state, so a new model there is covered automatically.
"""

import inspect
from enum import Enum
from types import ModuleType

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from pydantic import BaseModel

from bestcart import models, pricing
from bestcart.agent import state

STATE_MODULES: tuple[ModuleType, ...] = (state, models, pricing)


def allowed_types() -> list[tuple[str, str]]:
    """(module, class) for every model and enum defined in the modules that feed the state."""
    found: list[tuple[str, str]] = []
    for module in STATE_MODULES:
        for value in vars(module).values():
            is_ours = inspect.isclass(value) and value.__module__ == module.__name__
            if is_ours and issubclass(value, BaseModel | Enum):
                found.append((module.__name__, value.__name__))
    return sorted(found)


def make_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=allowed_types())


def memory_checkpointer() -> MemorySaver:
    """An in-memory checkpointer that knows the project's state types."""
    return MemorySaver(serde=make_serializer())
