"""Experiments, as far as Ljós knows of them (plan v2 section 9.9).

"At the end, Ljós asks how it went. The answer is a `note` source." He is told the
name the owner gave an experiment once its last day has passed and the owner has not
yet said how it went, and for two weeks only. He may ask once. The answer is written
on the experiment's own page, where it becomes the note and the chart is; what the
owner says in conversation goes the way every conversation goes.

He is not given the question, the items it concerns, the signal or any value, and he
is told to draw no conclusion about whether it worked.

The companion's role reads five columns of `experiments` (migration 0044).
"""

import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.db.models import Experiment

VERSION = "experiment_v1"
RUNNING = "running"
# How long after its last day he is told of it.
ASK_FOR = datetime.timedelta(days=14)
MAX_TITLE_CHARS = 120
# Draft wording, not reviewed by the owner (M26-T3).
LINE = (
    "An experiment ended. The owner set themselves an experiment, named in their own "
    'words "{title}", and its last day was {when}. They have not yet said how it '
    "went. When the conversation has room for it you may ask once, openly, how it "
    "went. Follow what they say and leave it if they would rather not. Tell them the "
    "experiment's page under Experiments is where to write it down and see the chart. "
    "Do not say whether it worked, do not read anything into numbers, and do not "
    "propose what to try next unless they ask. Do not bring it up a second time in "
    "this conversation."
)


def over(session: Session) -> tuple[str, datetime.date] | None:
    """The experiment that most lately reached its last day with nothing said yet."""
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    today = now.astimezone(datetime.UTC).date()
    found = session.execute(
        select(Experiment.title, Experiment.ends_on)
        .where(
            Experiment.state == RUNNING,
            Experiment.outcome_source_id.is_(None),
            Experiment.ends_on < today,
            Experiment.ends_on >= today - ASK_FOR,
        )
        .order_by(Experiment.ends_on.desc(), Experiment.id.desc())
        .limit(1)
    ).first()
    if found is None:
        return None
    return found.title, found.ends_on


def when(ended: datetime.date, today: datetime.date) -> str:
    days = (today - ended).days
    return "yesterday" if days <= 1 else f"{days} days ago"


def block(session: Session) -> str | None:
    """The line that tells him an experiment ended, or None."""
    found = over(session)
    if found is None:
        return None
    title, ended = found
    now: datetime.datetime | None = session.scalar(select(func.now()))
    assert now is not None
    # The owner's words, kept on one line and inside the quotation marks.
    name = " ".join(title.split()).replace('"', "'")[:MAX_TITLE_CHARS]
    return LINE.format(title=name, when=when(ended, now.astimezone(datetime.UTC).date()))
