"""Read-only, citation-bound Attribution Analyst."""

from typing import TYPE_CHECKING, Any

from harnesslab.analyst.backend import AnalystBackend, FakeAnalystBackend
from harnesslab.analyst.models import (
    AnalysisRequest,
    AttributionReport,
    FactAssertion,
    FactOperator,
)

if TYPE_CHECKING:
    from harnesslab.analyst.service import AnalystService


def __getattr__(name: str) -> Any:
    # Offline evidence readers do not need the analysis runtime or a database.
    if name == "AnalystService":
        from harnesslab.analyst.service import AnalystService

        return AnalystService
    raise AttributeError(name)


__all__ = [
    "AnalysisRequest",
    "AnalystBackend",
    "AnalystService",
    "AttributionReport",
    "FactAssertion",
    "FactOperator",
    "FakeAnalystBackend",
]
