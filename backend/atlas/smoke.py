"""Live smoke tests, one per provider adapter. Run by hand with `make smoke`.

These make real, paid calls using invented material only: a one-line prompt, the
synthetic two-voice recording, one invented sentence and a blank image. Ask the owner
first.

    python -m atlas.smoke                 run every adapter that is configured
    python -m atlas.smoke --only typesafe run one adapter's check
    python -m atlas.smoke --record        also save the transcription response as the
                                          recorded fixture for tests/test_elevenlabs.py
"""

import argparse
import json
import struct
import sys
import zlib
from collections.abc import Callable

from atlas.journal import pages
from atlas.pipeline.prompts import load_prompt
from atlas.pipeline.stages import StageError
from atlas.providers.anthropic_image import AnthropicImageReader
from atlas.providers.anthropic_model import AnthropicExtractionModel
from atlas.providers.base import (
    ImageReadFailed,
    ImageReadRequest,
    TextBlock,
    ToolCall,
    TurnInContext,
)
from atlas.providers.elevenlabs import ElevenLabsTranscriber
from atlas.providers.embeddings_http import HttpEmbedder
from atlas.providers.typesafe import TypeSafeTurnClassifier
from atlas.settings import REPO_ROOT, Settings, get_settings

RECORDING = REPO_ROOT / "evals/fixtures/synthetic/audio/two_voice_session.m4a"
RECORDED = REPO_ROOT / "backend/tests/recorded/elevenlabs_scribe_synthetic.json"
TOOL = {
    "name": "answer",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["ok"],
        "properties": {"ok": {"type": "boolean"}},
    },
}


def claude(settings: Settings, model: str) -> str:
    key = settings.anthropic_api_key
    adapter = AnthropicExtractionModel(
        key.get_secret_value() if key else None,
        fallback_models=tuple(settings.fallback_models),
        fallbacks=settings.extraction_fallbacks,
    )
    result = adapter.call(
        ToolCall(
            model, [TextBlock("Reply through the schema.")], [TextBlock("Set ok to true.")], TOOL
        )
    )
    return f"model={result.model} ok={result.data.get('ok')} tokens={sum(result.usage.values())}"


def blank_page(side: int = 64) -> bytes:
    """A white square as a PNG: a page with nothing written on it."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = (b"\x00" + b"\xff" * side) * side
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def image_reader(settings: Settings) -> str:
    """Sends a blank page: the adapter works when the reader says there is no text."""
    key = settings.anthropic_api_key
    adapter = AnthropicImageReader(key.get_secret_value() if key else None)
    result = adapter.read(
        ImageReadRequest(
            model=settings.image_reader_model or settings.extraction_model,
            system=load_prompt(pages.PROMPT, pages.PROMPT_VERSION),
            image=blank_page(),
            media_type="image/png",
            max_tokens=settings.image_reader_max_tokens,
        )
    )
    blank = result.text.strip() == pages.NO_TEXT
    return f"model={result.model} said_no_text={blank} tokens={sum(result.usage.values())}"


def elevenlabs(settings: Settings, record: bool) -> str:
    if settings.elevenlabs_api_key is None:
        return "skipped: ATLAS_ELEVENLABS_API_KEY is not set"
    adapter = ElevenLabsTranscriber(
        settings.elevenlabs_api_key.get_secret_value(),
        settings.transcription_model,
        mode=settings.transcription_mode,
        zero_retention=settings.transcription_zero_retention,
    )
    job = adapter.submit(RECORDING, key_terms=["Dana"], num_speakers=2)
    result = adapter.fetch(job)
    if result is None:
        return f"submitted as {job}; not ready yet (poll mode): run again to fetch"
    if record:
        raw = {"_note": "Recorded by `make smoke` from the synthetic two-voice clip.", **result.raw}
        RECORDED.write_text(json.dumps(raw, indent=1) + "\n")
    speakers = sorted({word.speaker for word in result.words})
    return (
        f"model={result.model} words={len(result.words)} speakers={len(speakers)} recorded={record}"
    )


def embeddings(settings: Settings) -> str:
    if not (settings.embedding_base_url and settings.embedding_api_key):
        return "skipped: no embedding provider configured (D-014)"
    adapter = HttpEmbedder(
        settings.embedding_base_url,
        settings.embedding_api_key.get_secret_value(),
        settings.embedding_model,
        settings.embedding_dimension,
    )
    vectors = adapter.embed(["an invented sentence about nothing"])
    matches = len(vectors[0]) == settings.embedding_dimension
    return f"model={adapter.model} dimension={len(vectors[0])} matches_setting={matches}"


def typesafe(settings: Settings) -> str:
    if settings.typesafe_api_key is None:
        return "skipped: ATLAS_TYPESAFE_API_KEY is not set"
    adapter = TypeSafeTurnClassifier(
        settings.typesafe_api_key.get_secret_value(), settings.turn_classifier_model
    )
    bridge = adapter.classify(
        TurnInContext(
            before="So I packed the car the night before and set two alarms",
            turn="Yeah.",
            after="and I still managed to leave an hour late.",
        )
    )
    answer = adapter.classify(
        TurnInContext(
            before="I keep wondering whether you would rather we moved the trip.",
            turn="No, keep it.",
            after="All right, then I will book the ferry tonight.",
        )
    )
    return (
        f"model={adapter.model} bridge={bridge.bridge}:{bridge.confidence:.2f} "
        f"answer_is_bridge={answer.bridge}:{answer.confidence:.2f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--only", help="run only the checks whose name contains this")
    args = parser.parse_args()
    settings = get_settings()
    checks: list[tuple[str, Callable[[], str]]] = [
        ("claude extraction", lambda: claude(settings, settings.extraction_model)),
        ("claude small", lambda: claude(settings, settings.small_model)),
        ("claude page reader", lambda: image_reader(settings)),
        ("elevenlabs", lambda: elevenlabs(settings, args.record)),
        ("embeddings", lambda: embeddings(settings)),
        ("typesafe turns", lambda: typesafe(settings)),
    ]
    failed = False
    for name, check in checks:
        if args.only and args.only not in name:
            continue
        try:
            outcome = check()
        except (StageError, ImageReadFailed) as error:
            outcome, failed = f"FAILED: {error.code}", True
        sys.stdout.write(f"{name:<20}{outcome}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
