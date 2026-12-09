"""The shared live-rows filter (design rule 19).

A soft-deleted statement, concept, relationship or evidence link is invisible to
every read: the map, `GraphStore`, matching, the shortlist, recompute, retrieval
and every model context. One hook on every ORM session adds `deleted_at IS NULL`
for these four tables to each SELECT, including joins and column-only selects,
so a read cannot forget it.

The only way to see deleted rows is to mark one statement with `all_rows()`.
`tests/test_live_rows.py` lists the modules allowed to do that: exact retraction,
the deleted list, restore and purge. Raw SQL on these tables is not allowed in
application code; the same test fails if it appears.

The same hook keeps what the analysis jobs write apart (M17). A pattern, a tension
and a blind spot are rows of `nodes`, and their links are rows of `edges`, but they
are derived and not part of the graph: the map, matching, retrieval, the owner's
edits and every model context read `nodes` and `edges` without them. Only a
statement marked `with_derived()` sees them, and the same test lists who may.
"""

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria
from sqlalchemy.sql import Executable

from atlas.db.models import Edge, Evidence, Node, Run, Statement
from atlas.domain.generated.vocabulary import DERIVED_TYPES, RELATIONSHIP_PHASE

SOFT_DELETABLE = (Statement, Node, Edge, Evidence)
INCLUDE_DELETED = "atlas_include_deleted"
INCLUDE_TRIALS = "atlas_include_trials"
INCLUDE_DERIVED = "atlas_include_derived"
# What only analysis jobs write: the derived node types and the links that hang from them.
DERIVED_NODE_TYPES: tuple[str, ...] = tuple(sorted(t.value for t in DERIVED_TYPES))
DERIVED_EDGE_TYPES: tuple[str, ...] = tuple(
    sorted(t.value for t, phase in RELATIONSHIP_PHASE.items() if phase > 1)
)


def all_rows[E: Executable](statement: E) -> E:
    """Mark one statement to see soft-deleted rows as well. Allowed only where listed."""
    return statement.execution_options(**{INCLUDE_DELETED: True})


def with_trials[E: Executable](statement: E) -> E:
    """Mark one statement to see the runs of trials as well (D-083).

    A trial's runs hold a second extraction of a source that is not in the atlas. Every
    other read of runs leaves them out, so the pipeline, retraction, review and the
    source page can never mistake one for the source's own run.
    """
    return statement.execution_options(**{INCLUDE_TRIALS: True})


def with_derived[E: Executable](statement: E) -> E:
    """Mark one statement to see what the analysis jobs wrote as well (M17).

    Allowed only where listed: the analysis package, which writes and reads its own
    output, and the two places that remove a concept for good.
    """
    return statement.execution_options(**{INCLUDE_DERIVED: True})


@event.listens_for(Session, "do_orm_execute")
def _only_live_rows(state: ORMExecuteState) -> None:
    if not state.is_select:
        return
    # Refreshing an object already loaded is not a new read; filtering it would turn a
    # row deleted in this transaction into an error instead of a stale object.
    if state.is_column_load or state.is_relationship_load:
        return
    if not state.execution_options.get(INCLUDE_TRIALS):
        state.statement = state.statement.options(
            with_loader_criteria(Run, Run.trial_id.is_(None), include_aliases=True)
        )
    if not state.execution_options.get(INCLUDE_DERIVED):
        state.statement = state.statement.options(
            with_loader_criteria(Node, Node.type.not_in(DERIVED_NODE_TYPES), include_aliases=True),
            with_loader_criteria(Edge, Edge.type.not_in(DERIVED_EDGE_TYPES), include_aliases=True),
        )
    if state.execution_options.get(INCLUDE_DELETED):
        return
    state.statement = state.statement.options(
        *(
            with_loader_criteria(model, model.deleted_at.is_(None), include_aliases=True)
            for model in SOFT_DELETABLE
        )
    )
