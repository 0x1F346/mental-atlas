"""What an analysis job is given and what it hands back."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from atlas.db.models import Run
from atlas.graph.store import GraphStore
from atlas.providers.base import Providers
from atlas.settings import Settings


@dataclass
class AnalysisContext:
    session: Session
    user_id: uuid.UUID
    # This run. Every row the job writes carries its id.
    run: Run
    # The live graph with its evidence: the only way a job reads the atlas.
    graph: GraphStore
    providers: Providers
    settings: Settings


@dataclass(frozen=True)
class Result:
    """What one run wrote. Counts and codes only; safe to log."""

    counts: dict[str, int] = field(default_factory=dict)
    model: str | None = None
    prompt_version: str | None = None
    raw_output: dict[str, Any] | None = None


# A job writes its output under `ctx.run` and removes what its earlier run wrote.
type Analysis = Callable[[AnalysisContext], Result]
