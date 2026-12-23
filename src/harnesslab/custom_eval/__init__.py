"""Managed, isolated custom evaluation tasks and evidence."""

from typing import TYPE_CHECKING, Any

from harnesslab.custom_eval.builder import CustomTaskBuilder
from harnesslab.custom_eval.store import ManagedTaskStore

__all__ = [
    "CustomTaskBuilder",
    "ManagedTaskStore",
    "build_custom_plan",
    "build_custom_report",
]

if TYPE_CHECKING:
    from harnesslab.custom_eval.evaluation import build_custom_plan, build_custom_report


def __getattr__(name: str) -> Any:
    # Reading archived evidence only needs models and the store, not statistics.
    if name in {"build_custom_plan", "build_custom_report"}:
        from harnesslab.custom_eval import evaluation

        return getattr(evaluation, name)
    raise AttributeError(name)
