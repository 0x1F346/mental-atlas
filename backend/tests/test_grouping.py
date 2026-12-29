"""Bringing together what one source said in several ways (D-185), and leaving out lines
that only say a rune is the owner's (D-186). Invented data only."""

import uuid
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Edge, Evidence, Node, Run, Statement
from atlas.domain.labels import labels_of
from atlas.evaluation.fixtures import Fixture
from atlas.evaluation.scorecard import score_fixture
from atlas.pipeline.stages import StageError
from atlas.providers.base import Providers, ToolCall
from tests.test_extraction import FIXTURES, concept, process, run_counts, scripted, statement

SAID = [
    "I rewrite every message six times.",
    "I rehearse the call in the shower.",
    "I am scared of going blank in the exam.",
    "I could never leave this house.",
    "Next summer I might sell it.",
    "I handed in the shop keys that June.",
    "My aunt Vera taught me to swim.",
]
TALK = Fixture("talk", "journal", "Talk", FIXTURES[0].occurred_at, [("self", s) for s in SAID], {})
STATEMENTS = [statement(said, segment=f"S{i}") for i, said in enumerate(SAID)]
CONCEPTS = [
    concept("a", "behaviour", "rewriting messages", cites="T1"),
    concept("b", "behaviour", "rehearsing calls", cites="T2"),
    concept("c", "feeling", "fear of going blank", cites="T3"),
    concept("d", "belief", "I could never leave this house", cites="T4"),
    concept("e", "goal", "selling the house next summer", "implied", cites="T5"),
    concept("f", "behaviour", "handing in the shop keys", cites="T6"),
    concept("v", "person", "Vera", cites="T7"),
    concept("t", "trait", "good swimmer", cites="T7", kind="strength"),
]


def rune(members: list[str], type_: str = "", name: str = "", joins: str = "") -> dict[str, Any]:
    return {
        "members": members, "joins": joins, "type": type_, "name": name, "description": "",
    }  # fmt: skip


def line(type_: str, start: str, end: str, cites: str, **more: Any) -> dict[str, Any]:
    cited = [{"statement": cites, "stance": "supports", "basis": "explicit"}]
    return {"type": type_, "from": start, "to": end, "evidence": cited, **more}


def heard(
    providers: Providers,
    user_id: uuid.UUID,
    runes: list[dict[str, Any]],
    concepts: list[dict[str, Any]] = CONCEPTS,
    relationships: list[dict[str, Any]] | None = None,
) -> tuple[uuid.UUID, list[ToolCall]]:
    """Read the talk with the model's answers scripted. Members are named, not numbered."""
    asked: list[ToolCall] = []

    def group(request: ToolCall) -> dict[str, Any]:
        asked.append(request)
        shown = request.context["candidates"].items()
        handles = {entry["name"]: handle for handle, entry in shown}
        near = {entry["name"]: handle for handle, entry in request.context["near"].items()}
        return {
            "runes": [
                {
                    **one,
                    "members": [handles.get(m, m) for m in one["members"]],
                    "joins": near.get(one["joins"], one["joins"]),
                }
                for one in runes
            ]
        }

    scripted(
        providers,
        STATEMENTS,
        {"concepts": concepts, "relationships": relationships or []},
        concepts_group=group,
    )
    return process(user_id, providers, TALK), asked


def stored(db: Session) -> dict[str, Node]:
    db.expire_all()
    return {n.name: n for n in db.scalars(select(Node).where(Node.is_system.is_(False)))}


def said_for(db: Session, node: Node) -> set[str]:
    cited = select(Evidence.statement_id).where(Evidence.target_id == node.id)
    return set(db.scalars(select(Statement.quote).where(Statement.id.in_(cited))))


def test_what_comes_from_the_same_place_becomes_one_rune(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    source_id, asked = heard(
        providers,
        user_id,
        [
            rune(["rewriting messages", "rehearsing calls"], "behaviour", "rehearsing first"),
            rune(
                ["I could never leave this house", "selling the house next summer"],
                "situation",
                "whether to sell the house",
            ),
            rune(["handing in the shop keys"], "event", "Handing in the shop keys"),
        ],
    )
    runes = stored(db)
    assert {(n.type, name) for name, n in runes.items() if n.type not in ("person", "trait")} == {
        ("behaviour", "rehearsing first"),
        ("feeling", "fear of going blank"),  # Nobody mentioned it, so it is as it was read.
        ("situation", "whether to sell the house"),
        ("event", "Handing in the shop keys"),
    }
    # Everything that was said is behind the rune it belongs to.
    assert said_for(db, runes["rehearsing first"]) == set(SAID[0:2])
    assert said_for(db, runes["whether to sell the house"]) == set(SAID[3:5])
    # Nobody named the question: positions on it do not say it outright.
    assert runes["whether to sell the house"].status == "hypothesis"
    # Done once: the act is the event, under either name, and it was said outright.
    keys = runes["Handing in the shop keys"]
    assert keys.status == "stated"
    assert runes["rehearsing first"].evidence_count == 2
    # People and traits, and so every diagnosis, are never shown to be grouped.
    types = {entry["type"] for entry in asked[0].context["candidates"].values()}
    assert len(asked) == 1 and types == {"behaviour", "feeling", "belief", "goal"}
    counts = run_counts(db, source_id, "concepts")
    assert (counts["folded"], counts["groups_refused"], counts["dropped"]) == (2, {}, {})


def test_the_run_keeps_what_was_folded_in_for_the_review(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    members = ["rewriting messages", "rehearsing calls"]
    source_id, _ = heard(providers, user_id, [rune(members, "behaviour", "rehearsing first")])
    run = db.scalars(select(Run).where(Run.source_id == source_id, Run.kind == "concepts")).one()
    assert run.raw_output is not None and run.prompt_version == "concepts_v13+group_v6"
    nodes = {n["name"]: n for n in run.raw_output["proposal"]["nodes"]}
    folded = nodes["rehearsing first"]["folded"]
    assert [(f["type"], f["name"], len(f["statement_ids"])) for f in folded] == [
        ("behaviour", "rewriting messages", 1),
        ("behaviour", "rehearsing calls", 1),
    ]
    assert nodes["fear of going blank"]["folded"] == []
    # The old names are names of the rune, so that the next source finds it by them.
    assert set(nodes["rehearsing first"]["names"]) == {"rehearsing first", *members}


def test_only_things_of_one_type_are_one_thing(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """What the body does is not the feeling it comes with: a group across types takes in
    what fits, and a guess does not become something said because of what was left out."""
    read = [
        concept("s", "sensation", "tight chest", cites="T1"),
        concept("g", "feeling", "unease", "implied", cites="T1"),
        concept("w", "feeling", "worry", "implied", cites="T2"),
        concept("b", "behaviour", "rehearsing calls", cites="T2"),
        concept("n", "need", "quiet", cites="T3"),
    ]
    source_id, _ = heard(
        providers,
        user_id,
        [
            rune(["unease", "tight chest", "worry"], "feeling", "fear of failing"),
            rune(["rehearsing calls", "quiet"], "need", "to be ready"),
        ],
        read,
    )
    runes = stored(db)
    assert {"tight chest", "fear of failing", "rehearsing calls"} <= set(runes)
    assert runes["fear of failing"].status == "hypothesis"
    assert said_for(db, runes["tight chest"]) == {SAID[0]}
    # A need alone in its group is only given its name.
    assert said_for(db, runes["to be ready"]) == {SAID[2]}
    counts = run_counts(db, source_id, "concepts")
    assert (counts["folded"], counts["groups_refused"]) == (1, {"other_type": 2})


def test_a_description_written_for_more_than_the_rune_takes_in_is_not_used(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """Seen in a real session: a rune's description told of a feeling the group was
    refused, and the feeling stood beside it as its own rune (D-204)."""
    read = [
        concept("a", "behaviour", "rewriting messages", cites="T1", description="Six drafts each."),
        concept("b", "behaviour", "rehearsing calls", cites="T2"),
        concept("c", "feeling", "fear of going blank", cites="T3"),
    ]
    whole = {
        **rune(["rewriting messages", "rehearsing calls", "fear of going blank"],
               "behaviour", "over-preparing"),
        "description": "Rewrites and rehearses, afraid of going blank.",
    }  # fmt: skip
    heard(providers, user_id, [whole], read)
    runes = stored(db)
    assert {"over-preparing", "fear of going blank"} <= set(runes)
    assert runes["over-preparing"].description == "Six drafts each."


def test_a_circumstance_read_as_something_else_keeps_what_was_said_of_it(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """Only a position on a question is a guess at the question. A circumstance that was
    read as a behaviour is the same thing under its right type, and takes in nothing else."""
    read = [
        concept("c", "behaviour", "driving two hours to work", cites="T1"),
        concept("k", "behaviour", "taking the early ferry", cites="T2"),
        concept("t", "feeling", "tiredness", cites="T3"),
        concept("h", "situation", "the house standing empty", cites="T4"),
    ]
    source_id, _ = heard(
        providers,
        user_id,
        [
            rune(["driving two hours to work"], "situation", "the long commute"),
            rune(["the house standing empty", "taking the early ferry", "tiredness"],
                 "situation", "the empty house"),
        ],
        read,
    )  # fmt: skip
    runes = stored(db)
    assert {"the long commute", "the empty house", "taking the early ferry", "tiredness"} <= set(
        runes
    )
    commute = runes["the long commute"]
    assert (commute.type, commute.status) == ("situation", "stated")
    assert said_for(db, runes["the empty house"]) == {SAID[3]}
    counts = run_counts(db, source_id, "concepts")
    assert (counts["folded"], counts["groups_refused"]) == (0, {"other_type": 2})


@pytest.mark.parametrize(
    ("runes", "why"),
    [
        ([rune(["rewriting messages", "C99"], "behaviour", "x")], "unknown_candidate"),
        ([rune(["rewriting messages", "Vera"], "behaviour", "x")], "unknown_candidate"),
        ([rune(["rewriting messages", "rehearsing calls"], "trait", "x")], "not_a_rune"),
        ([rune(["rewriting messages", "rehearsing calls"], "person", "x")], "not_a_rune"),
        ([rune(["rewriting messages", "rehearsing calls"], "behaviour", " ")], "not_a_rune"),
        ([rune(["rewriting messages", "rehearsing calls"], joins="N99")], "unknown_rune"),
        ([rune([], "behaviour", "x")], "unknown_candidate"),
    ],
)
def test_a_group_that_does_not_hold_up_leaves_everything_as_it_was(
    db: Session, user_id: uuid.UUID, providers: Providers, runes: list[dict[str, Any]], why: str
) -> None:
    source_id, _ = heard(providers, user_id, runes)
    names = {c["name"] for c in CONCEPTS}
    assert names <= set(stored(db))
    assert run_counts(db, source_id, "concepts")["groups_refused"] == {why: 1}


def test_a_candidate_goes_into_one_rune_only(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    first = rune(["rewriting messages", "rehearsing calls"], "behaviour", "rehearsing first")
    second = rune(["rehearsing calls", "fear of going blank"], "feeling", "fear of failing")
    source_id, _ = heard(providers, user_id, [first, second])
    assert {"rehearsing first", "fear of going blank"} <= set(stored(db))
    assert run_counts(db, source_id, "concepts")["groups_refused"] == {"in_two_groups": 1}


def test_a_model_that_declines_leaves_the_candidates_as_they_were_read(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    def declines(_: ToolCall) -> dict[str, Any]:
        raise StageError("refused", retryable=False)

    scripted(providers, STATEMENTS, {"concepts": CONCEPTS}, concepts_group=declines)
    process(user_id, providers, TALK)
    assert {c["name"] for c in CONCEPTS} <= set(stored(db))


def test_a_guess_folded_with_a_guess_is_still_a_guess(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    guesses = [
        concept("a", "feeling", "unease", "implied", cites="T1"),
        concept("b", "feeling", "worry", "implied", cites="T2"),
    ]
    heard(providers, user_id, [rune(["unease", "worry"], "feeling", "fear of failing")], guesses)
    assert stored(db)["fear of failing"].status == "hypothesis"


def test_connections_follow_what_was_folded_and_are_said_once(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    heard(
        providers,
        user_id,
        [
            rune(["rewriting messages", "rehearsing calls"], "behaviour", "rehearsing first"),
            rune(["I could never leave this house"], "situation", "whether to sell the house"),
        ],
        relationships=[
            line("LED_TO", "c", "a", "T3"),
            line("LED_TO", "c", "b", "T3"),
            line("LED_TO", "a", "b", "T2"),  # Now from the rune to itself: gone.
            line("ABOUT", "d", "v", "T4"),  # A belief about her; a question that involves her.
            line("CONFLICTS_WITH", "d", "e", "T5"),  # A situation cannot be at its end.
        ],
    )
    names = {n.id: name for name, n in stored(db).items()}
    assert {
        (names[e.from_node_id], e.type, names[e.to_node_id]) for e in db.scalars(select(Edge))
    } == {
        ("fear of going blank", "LED_TO", "rehearsing first"),
        ("whether to sell the house", "INVOLVES", "Vera"),
    }


def test_more_of_the_same_joins_the_rune_that_is_there_and_changes_nothing_in_it(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    first = Fixture("first", "journal", "First", TALK.occurred_at, [("self", SAID[1])], {})
    scripted(
        providers,
        [statement(SAID[1])],
        {
            "concepts": [
                {**concept("a", "behaviour", "rehearsing first"), "description": "As it was."}
            ]
        },
    )
    process(user_id, providers, first)

    joining = rune(["rewriting messages"], "belief", "Another name", joins="rehearsing first")
    heard(providers, user_id, [joining])
    runes = stored(db)
    assert "rewriting messages" not in runes and "Another name" not in runes
    kept = runes["rehearsing first"]
    assert (kept.type, kept.description) == ("behaviour", "As it was.")
    assert said_for(db, kept) == set(SAID[0:2])


def test_the_scorecard_says_where_something_it_missed_went(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """In types and counts, and in the fixture's own names: never in what a model wrote."""
    source_id, _ = heard(
        providers,
        user_id,
        [
            rune(
                ["I could never leave this house", "selling the house next summer"],
                "situation",
                "whether to sell the house",
            ),
            rune(["rewriting messages", "rehearsing calls"], "behaviour", "rehearsing first"),
        ],
    )
    wanted = [("belief", "I could never leave this house"), ("behaviour", "rewriting messages")]
    wanted += [("behaviour", "rehearsing calls")]
    expected = {
        "statements": [{"key": "keys", "segment": 5, "quote": SAID[5]}],
        "concepts": [
            {"type": t, "name": n, "match": [n.casefold()], "status": "stated", "skip_home": True,
             "evidence": [["keys", "explicit", "supports"]]}
            for t, n in wanted
        ],
        "forbidden": [{"type": "feeling", "match": ["going blank"]}],
    }  # fmt: skip
    notes = score_fixture(db, source_id, Fixture(**{**vars(TALK), "expected": expected})).notes
    assert notes[0].startswith("talk: 6 runes, 0 connections; grouping made 2 candidates part")
    assert (
        "talk: missed belief 'I could never leave this house' (found as nothing; "
        "read as a belief, then made part of a situation by grouping)"
    ) in notes
    assert (
        "talk: one rune stands for 'rewriting messages' and 'rehearsing calls' "
        "(brought together by grouping)"
    ) in notes
    # What is beyond the fixture: said once, or one more telling under another name.
    assert (
        "talk: of those, resting on one statement: 1 behaviour, 1 feeling, 1 person, 1 trait"
        in notes
    )
    assert any(note.endswith("likely one more telling of it: behaviour on keys") for note in notes)
    assert "talk: forbidden feeling (stated), matches 'going blank', left as read" in notes


def test_only_the_owners_own_words_say_that_their_life_turned(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """A reader may think an occasion was a turning point (D-192). It is kept as said only
    when the owner said it, and what the owner decides is theirs alone to set."""
    read = [
        concept("k", "event", "Handing in the shop keys", cites="T6", kind="life_event",
                attributes={"life_turned": "said", "turning_point": "turning_point"}),
        concept("s", "event", "Learning to swim", "implied", cites="T7",
                attributes={"life_turned": "said"}),
    ]  # fmt: skip
    heard(providers, user_id, [], read)
    runes = stored(db)
    keys, swim = runes["Handing in the shop keys"], runes["Learning to swim"]
    assert (keys.kind, keys.attributes) == ("life_event", {"life_turned": "said"})
    assert swim.attributes == {"life_turned": "suggested"}
    assert labels_of("event", keys.attributes) == {"turning_point": "turning_point_said"}
    assert labels_of("event", swim.attributes) == {"turning_point": "turning_point_suggested"}
    decided = {**swim.attributes, "turning_point": "not_a_turning_point"}
    assert labels_of("event", decided) == {}
    assert labels_of("event", {**decided, "turning_point": "turning_point"}) == {
        "turning_point": "turning_point"
    }


def test_no_line_only_says_that_a_rune_is_the_owners(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    beliefs = [
        concept("own", "belief", "I must be ready", cites="T1"),
        concept("old", "belief", "A house is for life", cites="T4"),
        concept("both", "belief", "Water is safe", cites="T7"),
        concept("v", "person", "Vera", cites="T7"),
        concept("club", "group", "the swimming club", cites="T7"),
        concept("n", "need", "quiet", cites="T2"),
    ]
    scripted(
        providers,
        STATEMENTS,
        {
            "concepts": beliefs,
            "relationships": [
                line("HOLDS", "N1", "own", "T1"),
                line("HAS", "N1", "n", "T2"),
                line("ABOUT", "own", "N1", "T1"),
                line("HOLDS", "N1", "old", "T4", valid_to="2026-01-01"),
                line("HOLDS", "N1", "both", "T7"),
                line("HOLDS", "v", "both", "T7"),
                line("BELONGS_TO", "N1", "club", "T7"),
            ],
        },
    )
    process(user_id, providers, TALK)
    names = {n.id: name for name, n in stored(db).items()}
    kept = {(e.type, names[e.to_node_id]) for e in db.scalars(select(Edge))}
    # What they no longer hold, what they hold with somebody, and where they belong.
    assert kept == {
        ("HOLDS", "A house is for life"),
        ("HOLDS", "Water is safe"),
        ("BELONGS_TO", "the swimming club"),
    }


def test_two_runes_of_one_type_never_share_a_name(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    """A candidate renamed to what another is already called is that other (D-200)."""
    source_id, _ = heard(
        providers, user_id, [rune(["rewriting messages"], "behaviour", "rehearsing calls")]
    )
    runes = stored(db)
    assert "rewriting messages" not in runes
    assert said_for(db, runes["rehearsing calls"]) == set(SAID[0:2])
    assert run_counts(db, source_id, "concepts")["folded"] == 1


def test_a_feeling_under_a_new_name_is_stated_only_by_words_that_name_it(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    named = [concept("c", "feeling", "scared of going blank", cites="T3")]
    heard(providers, user_id, [], named)
    assert stored(db)["scared of going blank"].status == "stated"


def test_a_feeling_renamed_to_one_nobody_named_is_a_guess(
    db: Session, user_id: uuid.UUID, providers: Providers
) -> None:
    named = [concept("c", "feeling", "scared of going blank", cites="T3"), CONCEPTS[0]]
    heard(
        providers, user_id, [rune(["scared of going blank"], "feeling", "anger at the school")],
        named,
    )  # fmt: skip
    found = stored(db)
    assert found["anger at the school"].status == "hypothesis", sorted(found)
