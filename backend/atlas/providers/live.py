"""Real provider adapters, chosen when ATLAS_PROVIDERS=live."""

from atlas.providers.anthropic_conversation import AnthropicConversationModel
from atlas.providers.anthropic_image import AnthropicImageReader
from atlas.providers.anthropic_model import AnthropicExtractionBatches, AnthropicExtractionModel
from atlas.providers.base import BlobStore, Embedder, KeepEveryTurn, Providers, TurnClassifier
from atlas.providers.calendar_http import HttpCalendarFetcher
from atlas.providers.elevenlabs import ElevenLabsTranscriber
from atlas.providers.embeddings_http import HttpEmbedder
from atlas.providers.fakes import FakeEmbedder
from atlas.providers.typesafe import TypeSafeTurnClassifier
from atlas.settings import Settings


class ProviderConfigError(RuntimeError):
    """A live provider is selected but not configured."""


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_base_url and settings.embedding_api_key:
        return HttpEmbedder(
            settings.embedding_base_url,
            settings.embedding_api_key.get_secret_value(),
            settings.embedding_model,
            settings.embedding_dimension,
        )
    if settings.embedding_model == "fake-embedding":
        # No embedding provider configured: the local hashed embedder sends nothing outside.
        return FakeEmbedder()
    raise ProviderConfigError("ATLAS_EMBEDDING_BASE_URL and ATLAS_EMBEDDING_API_KEY are not set")


def build_turn_classifier(settings: Settings) -> TurnClassifier:
    if settings.typesafe_api_key is None:
        # No key: nothing is sent, and only the rules drop turns.
        return KeepEveryTurn()
    return TypeSafeTurnClassifier(
        settings.typesafe_api_key.get_secret_value(), settings.turn_classifier_model
    )


def build_live_providers(settings: Settings, blobs: BlobStore) -> Providers:
    if settings.elevenlabs_api_key is None:
        raise ProviderConfigError("ATLAS_ELEVENLABS_API_KEY is not set")
    embedder = build_embedder(settings)
    key = settings.anthropic_api_key
    return Providers(
        blobs=blobs,
        transcriber=ElevenLabsTranscriber(
            settings.elevenlabs_api_key.get_secret_value(),
            settings.transcription_model,
            mode=settings.transcription_mode,
            zero_retention=settings.transcription_zero_retention,
        ),
        # With no key set, the SDK falls back to its own credential chain.
        extraction=AnthropicExtractionModel(
            key.get_secret_value() if key else None,
            fallback_models=tuple(settings.fallback_models),
            fallbacks=settings.extraction_fallbacks,
        ),
        embedder=embedder,
        turn_classifier=build_turn_classifier(settings),
        conversation=AnthropicConversationModel(key.get_secret_value() if key else None),
        image_reader=AnthropicImageReader(key.get_secret_value() if key else None),
        batches=AnthropicExtractionBatches(key.get_secret_value() if key else None),
        calendar=HttpCalendarFetcher(),
    )
