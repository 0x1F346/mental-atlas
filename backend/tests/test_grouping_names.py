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
