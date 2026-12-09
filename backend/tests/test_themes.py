"""Themes (M17-T2). Invented data only."""

import datetime
import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from atlas.analysis import runner, themes
from atlas.db.models import Node, Run, Theme, ThemeMember
from atlas.pipeline.fake_extraction import default_handlers
from atlas.pipeline.stages import StageError
from atlas.providers.base import Providers, ToolCall
from atlas.providers.fakes import FakeExtractionModel
from atlas.settings import get_settings
from tests.support import Builder, SourceBuilder

UTC = datetime.UTC
WORK, FAMILY = {"work": 1.0}, {"family": 1.0}
# Two tight groups at work, joined by one link, and one group in the family.
DEADLINES = ["dread", "going quiet", "missed deadline", "I will be found out"]
PRAISE = ["pride", "the launch", "being trusted", "asking for more"]
HOME = ["guilt", "Sunday calls", "the reliable one"]
TYPES = {
    "dread": "feeling", "going quiet": "behaviour", "missed deadline": "situation",
    "I will be found out": "belief", "pride": "feeling", "the launch": "situation",
    "being trusted": "need", "asking for more": "behaviour", "guilt": "feeling",
    "Sunday calls": "situation", "the reliable one": "role", "stray thought": "belief",
    "being watched": "situation",
}  # fmt: skip
# Each pair is a relationship the vocabulary allows; the type is not what is under test.
LINKS = {
    ("dread", "going quiet"): "LED_TO",
    ("missed deadline", "dread"): "LED_TO",
    ("I will be found out", "missed deadline"): "ABOUT",
    ("I will be found out", "dread"): "LED_TO",
    ("going quiet", "I will be found out"): "LED_TO",
    ("the launch", "pride"): "LED_TO",
    ("pride", "asking for more"): "LED_TO",
    ("asking for more", "being trusted"): "SERVES",
    ("pride", "being trusted"): "SERVES",
    ("the launch", "being trusted"): "HELPS",
    ("the launch", "dread"): "LED_TO",
    ("Sunday calls", "guilt"): "LED_TO",
    ("guilt", "the reliable one"): "ABOUT",
    ("the reliable one", "Sunday calls"): "PART_OF",
}


def add(s: SourceBuilder, names: list[str], weights: dict[str, float]) -> None:
    for name in names:
        s.link(
            s.say("self", f"Invented line about {name}."),
            s.node(TYPES[name], name),
            weights=weights,
        )


def link(s: SourceBuilder, pairs: list[tuple[str, str]]) -> None:
    for pair in pairs:
        edge = s.edge(LINKS[pair], *pair)
        s.link(s.say("self", f"Invented line joining {pair[0]} and {pair[1]}."), edge)


def build(db: Session, user_id: uuid.UUID) -> Builder:
    builder = Builder(db, user_id)
    s = builder.source("Invented session", datetime.datetime(2026, 1, 5, 9, tzinfo=UTC))
    add(s, DEADLINES + PRAISE, WORK)
    add(s, HOME, FAMILY)
    add(s, ["stray thought"], WORK)
    link(s, list(LINKS))
    s.commit()
    return builder


def analyse(db: Session, user_id: uuid.UUID, providers: Providers) -> Run:
    run = runner.run(db, user_id, "themes", providers, get_settings())
    db.expire_all()
    return run


def stored(db: Session) -> dict[str, dict[str, Any]]:
    names = dict(db.execute(select(Node.id, Node.name)).all())
    out: dict[str, dict[str, Any]] = {}
    for theme in db.scalars(select(Theme)):
        members = db.scalars(select(ThemeMember.node_id).where(ThemeMember.theme_id == theme.id))
        out[theme.name] = {
            "id": theme.id, "area": theme.life_area, "colour": theme.colour,
            "status": theme.status, "source": theme.name_source, "run": theme.run_id,
            "members": sorted(names[m] for m in members),
        }  # fmt: skip
    return out


def test_the_concepts_of_each_area_fall_into_named_themes(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)
    run = analyse(db, user_id, providers)
    found = stored(db)
    assert {tuple(t["members"]) for t in found.values()} == {
        tuple(sorted(DEADLINES)), tuple(sorted(PRAISE)), tuple(sorted(HOME)),
    }  # fmt: skip
    # A concept linked to nothing is in no theme, and neither is the owner's own.
    in_a_theme = {name for t in found.values() for name in t["members"]}
    assert "stray thought" not in in_a_theme and "Me" not in in_a_theme
    assert {t["area"] for t in found.values()} == {"work", "family"}
    # A theme is a grouping nobody stated, it carries its run, and it cites its members.
    assert all(t["status"] == "hypothesis" and t["run"] == run.id for t in found.values())
    assert all(t["source"] == "model" for t in found.values())
    assert "Around dread" in found and "Around guilt" in found
    # Two themes in one area have different colours.
    assert len({t["colour"] for t in found.values() if t["area"] == "work"}) == 2
    assert run.usage is not None and run.usage["themes"] == 3 and run.usage["new"] == 3
    assert run.prompt_version == "name_themes_v1"
    # Only names and types went to the model: no quote and no description.
    (call,) = [c for c in providers.extraction.calls if c.purpose == "name_themes"]  # type: ignore[attr-defined]
    assert "Invented line" not in call.user[0].text


def test_running_it_again_leaves_identical_rows_and_asks_the_model_nothing(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)
    analyse(db, user_id, providers)
    before = stored(db)
    counts = [db.scalar(select(func.count()).select_from(m)) for m in (Theme, ThemeMember, Run)]
    calls = len(providers.extraction.calls)  # type: ignore[attr-defined]
    run = analyse(db, user_id, providers)
    after = stored(db)
    assert [
        db.scalar(select(func.count()).select_from(m)) for m in (Theme, ThemeMember, Run)
    ] == counts
    assert {name: {**t, "run": None} for name, t in after.items()} == {
        name: {**t, "run": None} for name, t in before.items()
    }
    assert all(t["run"] == run.id for t in after.values())
    assert len(providers.extraction.calls) == calls  # type: ignore[attr-defined]
    assert run.usage is not None and run.usage["kept"] == 3 and run.usage["new"] == 0


def test_a_theme_that_grows_keeps_its_id_name_and_colour(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = build(db, user_id)
    analyse(db, user_id, providers)
    before = stored(db)["Around dread"]
    s = builder.source("Invented session two", datetime.datetime(2026, 2, 9, 9, tzinfo=UTC))
    add(s, ["being watched"], WORK)
    for target in ("dread", "going quiet"):
        edge = s.edge("LED_TO", "being watched", target)
        s.link(s.say("self", f"Invented line joining being watched and {target}."), edge)
    s.commit()
    analyse(db, user_id, providers)
    after = stored(db)["Around dread"]
    assert (after["id"], after["colour"]) == (before["id"], before["colour"])
    assert after["members"] == sorted([*DEADLINES, "being watched"])
    assert len(stored(db)) == 3


def test_a_theme_whose_concepts_are_gone_is_removed(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    builder = build(db, user_id)
    analyse(db, user_id, providers)
    # The owner deletes two of the three family concepts: what is left is no theme.
    gone = [builder.nodes[name].id for name in ("guilt", "Sunday calls")]
    db.execute(update(Node).where(Node.id.in_(gone)).values(deleted_at=datetime.datetime.now(UTC)))
    db.expire_all()
    run = analyse(db, user_id, providers)
    found = stored(db)
    assert "Around guilt" not in found and len(found) == 2
    assert not {"guilt", "Sunday calls"} & {m for t in found.values() for m in t["members"]}
    assert run.usage is not None and run.usage["removed"] == 1


def test_a_name_the_model_may_not_give_is_worded_by_code_and_asked_for_again(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)

    def clinical(request: ToolCall) -> dict[str, Any]:
        return {
            "themes": [{"key": key, "name": "Anxiety disorder"} for key in request.context["keys"]]
            + [{"key": "t99", "name": "Not asked for"}]
        }

    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    model.handlers["name_themes"] = clinical
    analyse(db, user_id, providers)
    found = stored(db)
    assert all(t["source"] == "code" for t in found.values()) and len(found) == 3
    assert not any("disorder" in name for name in found)
    assert any(" and " in name for name in found)

    # The next run asks again for the names code worded, and keeps the ids.
    ids = {t["id"] for t in found.values()}
    model.handlers["name_themes"] = default_handlers()["name_themes"]
    run = analyse(db, user_id, providers)
    found = stored(db)
    assert {t["id"] for t in found.values()} == ids
    assert all(t["source"] == "model" for t in found.values()) and "Around dread" in found
    assert run.usage is not None and run.usage["renamed"] == 3


def test_a_model_that_cannot_answer_does_not_stop_the_job(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    build(db, user_id)

    def down(request: ToolCall) -> dict[str, Any]:
        raise StageError("model_unavailable", retryable=True)

    model = providers.extraction
    assert isinstance(model, FakeExtractionModel)
    model.handlers["name_themes"] = down
    run = analyse(db, user_id, providers)
    assert len(stored(db)) == 3 and run.status == "succeeded"
    assert all(t["source"] == "code" for t in stored(db).values())


def test_communities_are_the_same_whatever_order_the_graph_comes_in() -> None:
    ids = [uuid.UUID(int=i) for i in range(1, 9)]
    a, b = ids[:4], ids[4:]
    links = [(x, y) for group in (a, b) for i, x in enumerate(group) for y in group[i + 1 :]]
    links.append((a[0], b[0]))
    expected = [frozenset(a), frozenset(b)]
    assert themes.communities(ids, links) == expected
    assert themes.communities(ids[::-1], links[::-1]) == expected
    # With no link at all, nothing is grouped.
    assert all(len(group) == 1 for group in themes.communities(ids, []))


def test_overlap_of_half_or_more_keeps_a_theme_and_each_is_kept_once() -> None:
    ids = [uuid.UUID(int=i) for i in range(1, 9)]
    old = {
        uuid.UUID(int=100): ("work", frozenset(ids[:4])),
        uuid.UUID(int=101): ("family", frozenset(ids[:4])),
    }
    found = [
        themes.Cluster("work", frozenset(ids[:3])),  # 3 of 4: carried on.
        themes.Cluster("work", frozenset(ids[3:8])),  # 1 of 8: new.
    ]
    assert themes.match_earlier(found, old) == {0: uuid.UUID(int=100)}
    split = [
        themes.Cluster("work", frozenset(ids[:2])),
        themes.Cluster("work", frozenset(ids[2:4])),
    ]
    assert len(themes.match_earlier(split, old)) == 1
