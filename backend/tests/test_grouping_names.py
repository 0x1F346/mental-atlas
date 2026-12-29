"""What a rune is called when it brings together the owner's words and someone else's
(D-197). Invented data only."""

from atlas.pipeline.concepts import EvidenceDraft, Pending, Working
from atlas.pipeline.grouping import _in_own_words
from atlas.pipeline.statements import StatementDraft


def said(id_: str, role: str) -> StatementDraft:
    return StatementDraft(id_, "g", 0, role, "q", 0, 1, "t", "report")


def belief(name: str, statement: str, basis: str = "explicit") -> Pending:
    link = EvidenceDraft(statement, "supports", basis)
    return Pending("", "belief", name, f"about {name}", None, {}, None, [name], [link])


WORK = Working(statements={"T1": said("s1", "therapist"), "T2": said("s2", "self")}, existing={})
SEEN = belief("I will be caught out", "s1")
OWN = belief("I am too slow for this team", "s2")


def test_a_rune_of_both_is_named_as_the_owner_put_it() -> None:
    blend = "I am too slow and will be caught out"
    assert _in_own_words(WORK, [SEEN, OWN], blend, "both") == (OWN.name, OWN.description)
    # The owner's own name, chosen by the model, keeps the description written for it.
    assert _in_own_words(WORK, [SEEN, OWN], OWN.name, "both") == (OWN.name, "both")


def test_the_name_is_left_alone_when_all_or_none_of_it_is_the_owners() -> None:
    assert _in_own_words(WORK, [OWN, belief("I slow everyone down", "s2")], "new", "d") == (
        "new",
        "d",
    )
    assert _in_own_words(WORK, [SEEN, belief("I hide", "s2", "implied")], "new", "d") == (
        "new",
        "d",
    )


def test_two_new_runes_of_one_type_and_name_are_proposed_as_one() -> None:
    """Written as two they would be one node, with what they share written twice."""
    from atlas.pipeline.concepts import build_proposal

    work = Working(statements={"T1": said("s1", "self"), "T2": said("s2", "self")}, existing={})
    first, second = belief("I am too slow", "s1"), belief("I am too  slow", "s1")
    first.key, second.key = "P1", "P2"
    second.evidence.append(EvidenceDraft("s2", "supports", "implied"))
    work.pending = {"P1": first, "P2": second}
    nodes = build_proposal(work, [])["nodes"]
    assert len(nodes) == 1
    assert [(e["statement_id"], e["basis"]) for e in nodes[0]["evidence"]] == [
        ("s1", "explicit"),
        ("s2", "implied"),
    ]


def test_handles_are_read_alike_with_and_without_brackets() -> None:
    from atlas.pipeline.concepts import _cited

    window = {"T1": said("s1", "self"), "T2": said("s2", "self")}
    answer = {
        "concepts": [
            {"evidence": [{"statement": "[T1]"}, {"statement": " T2 "}, {"statement": ["T1"]}]}
        ]
    }
    assert _cited(answer, window) == {"T1", "T2"}
