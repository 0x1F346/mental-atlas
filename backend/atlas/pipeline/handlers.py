"""The stage handlers, in pipeline order."""

from atlas.pipeline.chat import chat_stage
from atlas.pipeline.commit import commit_stage, embed_stage
from atlas.pipeline.concepts import concepts_stage
from atlas.pipeline.ingest import (
    clean_turns_stage,
    media_stage,
    segment_text_stage,
    transcribe_stage,
)
from atlas.pipeline.place import place_stage
from atlas.pipeline.runner import Handler
from atlas.pipeline.speakers import speakers_stage
from atlas.pipeline.stages import Stage
from atlas.pipeline.statements import statements_stage
from atlas.pipeline.test_data import import_stage

HANDLERS: dict[Stage, Handler] = {
    Stage.CHAT: chat_stage,
    Stage.MEDIA: media_stage,
    Stage.TRANSCRIBE: transcribe_stage,
    Stage.CLEAN_TURNS: clean_turns_stage,
    Stage.SEGMENT_TEXT: segment_text_stage,
    Stage.IMPORT: import_stage,
    Stage.SPEAKERS: speakers_stage,
    Stage.STATEMENTS: statements_stage,
    Stage.CONCEPTS: concepts_stage,
    Stage.COMMIT: commit_stage,
    Stage.EMBED: embed_stage,
    Stage.PLACE: place_stage,
}
