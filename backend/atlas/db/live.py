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
"""

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria
from sqlalchemy.sql import Executable

from atlas.db.models import Edge, Evidence, Node, Statement

SOFT_DELETABLE = (Statement, Node, Edge, Evidence)
INCLUDE_DELETED = "atlas_include_deleted"


def all_rows[E: Executable](statement: E) -> E:
    """Mark one statement to see soft-deleted rows as well. Allowed only where listed."""
    return statement.execution_options(**{INCLUDE_DELETED: True})


@event.listens_for(Session, "do_orm_execute")
def _only_live_rows(state: ORMExecuteState) -> None:
    if not state.is_select or state.execution_options.get(INCLUDE_DELETED):
        return
    # Refreshing an object already loaded is not a new read; filtering it would turn a
    # row deleted in this transaction into an error instead of a stale object.
    if state.is_column_load or state.is_relationship_load:
        return
    state.statement = state.statement.options(
        *(
            with_loader_criteria(model, model.deleted_at.is_(None), include_aliases=True)
            for model in SOFT_DELETABLE
        )
    )
