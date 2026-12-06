"""M6F-T2: turn cleanup. Invented exchanges only."""

import json
import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.db.models import Run, Segment
from atlas.pipeline import turns
from atlas.pipeline.segments import build_segments
from atlas.pipeline.stages import StageError
from atlas.providers.base import KeepEveryTurn, Providers, TurnInContext, TurnVerdict, Word
from atlas.providers.fakes import FakeTurnClassifier
from atlas.providers.typesafe import TypeSafeTurnClassifier
from tests.conftest import run_pipeline
from tests.test_ingestion import upload_audio

Script = list[tuple[str, str]]


def words(script: Script) -> list[Word]:
    out: list[Word] = []
    clock = 0
    for speaker, sentence in script:
        for token in sentence.split():
            out.append(Word(text=token, start_ms=clock, end_ms=clock + 300, speaker=speaker))
            clock += 350
        clock += 600
    return out


def texts(cleaned: turns.Cleaned) -> list[tuple[str, str]]:
    return [(segment.speaker, segment.text) for segment in build_segments(cleaned.words)]


def never(turn: TurnInContext) -> TurnVerdict:
    raise AssertionError("the classifier should not have been asked")


LISTENING: Script = [
    ("a", "I packed the car the night before"),
    ("b", "Mm-hmm."),
    ("a", "and I still left an hour late."),
    ("b", "What made you late in the end?"),
]


def test_a_listening_sound_is_dropped_by_rule_and_the_speech_joins() -> None:
    cleaned = turns.clean(words(LISTENING), never, 0.8)
    assert texts(cleaned) == [
        ("a", "I packed the car the night before and I still left an hour late."),
        ("b", "What made you late in the end?"),
    ]
    assert [(drop.by, drop.start_ms) for drop in cleaned.dropped] == [(turns.BY_RULE, 3050)]
    assert (cleaned.turns, cleaned.candidates, cleaned.classified) == (4, 1, 0)


def test_joined_speech_keeps_exact_positions_and_word_times() -> None:
    segments = build_segments(turns.clean(words(LISTENING), never, 0.8).words)
    whole = "\n".join(segment.text for segment in segments)
    assert all(whole[s.start_char : s.end_char] == s.text for s in segments)
    joined = segments[0]
    spoken = [word for word in words(LISTENING) if word.speaker == "a"]
    assert (joined.start_ms, joined.end_ms) == (spoken[0].start_ms, spoken[-1].end_ms)
    assert [timing[1] for timing in joined.words] == sorted(t[1] for t in joined.words)
    assert len(joined.words) == 14


def test_a_short_turn_after_a_question_is_an_answer_and_is_kept() -> None:
    script: Script = [
        ("a", "Do you feel ashamed when that happens?"),
        ("b", "Yeah."),
        ("a", "That sounds heavy to carry around."),
    ]
    cleaned = turns.clean(words(script), never, 0.8)
    assert [text for _, text in texts(cleaned)] == [sentence for _, sentence in script]
    assert cleaned.dropped == []


def test_an_unclear_short_turn_goes_to_the_classifier() -> None:
    script: Script = [
        ("a", "I think I always expect the worst from her"),
        ("b", "Do you?"),
        ("a", "and then I go quiet for days."),
    ]
    fake = FakeTurnClassifier()
    cleaned = turns.clean(words(script), fake.classify, 0.8)
    assert len(fake.asked) == 1
    assert fake.asked[0].turn == "Do you?"
    assert fake.asked[0].before.endswith("the worst from her")
    assert [drop.by for drop in cleaned.dropped] == [turns.BY_CLASSIFIER]
    assert len(texts(cleaned)) == 1


def test_a_meaningful_short_turn_is_kept_by_the_classifier() -> None:
    script: Script = [
        ("a", "You could tell her how it landed with you"),
        ("b", "I already did."),
        ("a", "and see what she says back."),
    ]
    cleaned = turns.clean(words(script), FakeTurnClassifier().classify, 0.8)
    assert cleaned.dropped == []
    assert len(texts(cleaned)) == 3


def test_an_unsure_classifier_drops_nothing() -> None:
    script: Script = [
        ("a", "I went back to the house"),
        ("b", "Right."),
        ("a", "and it was empty."),
    ]

    def unsure(turn: TurnInContext) -> TurnVerdict:
        return TurnVerdict(bridge=True, confidence=0.6)

    assert turns.clean(words(script), unsure, 0.8).dropped == []
    assert turns.clean(words(script), KeepEveryTurn().classify, 0.8).dropped == []


def test_long_turns_first_and_last_turns_and_three_way_talk_are_never_candidates() -> None:
    script: Script = [
        ("b", "Yeah."),
        ("a", "I went back to the house"),
        ("b", "yeah I remember you saying that before"),
        ("a", "and it was empty."),
        ("c", "Mm."),
        ("b", "Okay."),
    ]
    cleaned = turns.clean(words(script), never, 0.8)
    assert cleaned.candidates == 0
    assert len(texts(cleaned)) == len(script)


# --- The stage ---------------------------------------------------------------

SESSION: Script = [
    ("speaker_0", "So what has been on your mind since we last spoke?"),
    ("speaker_1", "I felt a lot of dread before the review with Dana on Monday"),
    ("speaker_0", "Mm-hmm."),
    ("speaker_1", "and afterwards I went quiet and stopped replying to her."),
    ("speaker_0", "Yeah."),
    ("speaker_1", "I want to stop avoiding her and just answer."),
    ("speaker_0", "Do you want to say more about the dread?"),
    ("speaker_1", "Maybe."),
    ("speaker_0", "Take your time with it."),
]


def test_the_stage_cleans_a_recording_and_records_counts_only(
    db: Session, user_id: uuid.UUID, providers: Providers, audio_bytes: bytes, tmp_path: Path
) -> None:
    providers.transcriber.script = SESSION  # type: ignore[attr-defined]
    source_id = upload_audio(user_id, providers, audio_bytes, tmp_path)
    run_pipeline(providers)

    segments = db.scalars(
        select(Segment).where(Segment.source_id == source_id).order_by(Segment.idx)
    ).all()
    assert [segment.text for segment in segments] == [
        "So what has been on your mind since we last spoke?",
        "I felt a lot of dread before the review with Dana on Monday and afterwards I went "
        "quiet and stopped replying to her. I want to stop avoiding her and just answer.",
        "Do you want to say more about the dread?",
        "Maybe.",
        "Take your time with it.",
    ]
    kinds = db.scalars(
        select(Run.kind).where(Run.source_id == source_id).order_by(Run.started_at, Run.id)
    ).all()
    assert kinds[:4] == ["media", "transcribe", "clean_turns", "speakers"]
    run = db.scalars(select(Run).where(Run.kind == "clean_turns")).one()
    assert run.raw_output is not None
    assert [drop["by"] for drop in run.raw_output["dropped"]] == ["rule", "classifier"]
    assert (run.raw_output["candidates"], run.raw_output["classified"]) == (3, 1)
    assert run.prompt_version == str(turns.CLEANUP_VERSION)
    stored = json.dumps(run.raw_output)
    assert "Mm-hmm" not in stored and "Yeah" not in stored, "no transcript text on the run"


# --- The TypeSafe adapter, against a stub of the documented response -----------


def stub(handler: httpx.MockTransport) -> TypeSafeTurnClassifier:
    client = httpx.Client(base_url="https://api.typesafe.test", transport=handler)
    return TypeSafeTurnClassifier("an-invented-key", "jev-latest", client=client)


TURN = TurnInContext(before="I packed the car", turn="Yeah.", after="and left late.")


def test_the_adapter_sends_one_choice_question_and_reads_the_answer() -> None:
    seen: list[dict[str, object]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append({"path": request.url.path, "body": json.loads(request.content)})
        return httpx.Response(
            200,
            json={
                "model": "jev-1.13.0",
                "answers": {
                    "turn": {
                        "type": "choice",
                        "choice": "bridge",
                        "confidence": 0.7,
                        "probabilities": {"bridge": 0.91, "response": 0.09},
                    }
                },
                "usage": {"input_tokens": 140, "output_tokens": 6},
            },
        )

    verdict = stub(httpx.MockTransport(handle)).classify(TURN)
    assert verdict == TurnVerdict(bridge=True, confidence=0.91)
    assert seen[0]["path"] == "/v1/systemone"
    body = seen[0]["body"]
    assert isinstance(body, dict)
    assert body["model"] == "jev-latest"
    assert body["state"] == {"before": TURN.before, "turn": TURN.turn, "after": TURN.after}
    question = body["questions"]["turn"]
    assert question["type"] == "choice"
    assert set(question["criteria"]) == {"bridge", "response"}


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (401, "classifier_auth_failed", False),
        (422, "classifier_rejected_request", False),
        (429, "classifier_unavailable", True),
        (529, "classifier_unavailable", True),
    ],
)
def test_the_adapter_maps_errors_to_codes(status: int, code: str, retryable: bool) -> None:
    adapter = stub(httpx.MockTransport(lambda request: httpx.Response(status, json={})))
    with pytest.raises(StageError) as raised:
        adapter.classify(TURN)
    assert (raised.value.code, raised.value.retryable) == (code, retryable)


def test_an_answer_outside_the_two_choices_is_refused() -> None:
    body = {"answers": {"turn": {"type": "choice", "choice": "other", "confidence": 1}}}
    adapter = stub(httpx.MockTransport(lambda request: httpx.Response(200, json=body)))
    with pytest.raises(StageError) as raised:
        adapter.classify(TURN)
    assert raised.value.code == "classifier_output_invalid"
