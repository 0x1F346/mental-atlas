"""Typed settings, read once from environment variables.

Every variable is prefixed ATLAS_ and listed in the example env file at the
repository root. Defaults match docker-compose.yml, so a fresh clone runs
without any local env file.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"
ENV_EXAMPLE_FILE = REPO_ROOT / ".env.example"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATLAS_", env_file=ENV_FILE, extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    # Postgres. The app role cannot bypass row-level security; the owner role runs migrations.
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://atlas_app:atlas_app@localhost:54329/atlas"
    )
    database_owner_url: SecretStr = SecretStr(
        "postgresql+psycopg://atlas_owner:atlas_owner@localhost:54329/atlas"
    )

    # S3-compatible object storage.
    s3_endpoint_url: str = "http://localhost:9100"
    s3_region: str = "us-east-1"
    s3_bucket: str = "atlas"
    s3_access_key: SecretStr = SecretStr("atlas")
    s3_secret_key: SecretStr = SecretStr("atlas-local-secret")
    signed_link_ttl_seconds: int = 300
    # "memory" keeps blobs in process memory; only tests use it.
    blob_store: Literal["s3", "memory"] = "s3"

    # Providers. "fake" uses the in-repo fakes and makes no outside call.
    providers: Literal["fake", "live"] = "fake"
    anthropic_api_key: SecretStr | None = None
    elevenlabs_api_key: SecretStr | None = None
    embedding_api_key: SecretStr | None = None
    # TypeSafe's Jev, the classifier in turn cleanup. Without a key no turn is sent
    # anywhere and only the rules drop turns.
    typesafe_api_key: SecretStr | None = None

    # Model ids live here, never in code.
    extraction_model: str = "claude-sonnet-5-5"
    small_model: str = "claude-haiku-5-5"
    extraction_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # One model per use (M6F-T12). Unset, statements and concepts follow `extraction_model`
    # and speaker roles and match decisions follow `small_model`; the two efforts follow
    # `extraction_effort`. A source can carry its own choice, from `model_choices` only.
    speakers_model: str | None = None
    statements_model: str | None = None
    concepts_model: str | None = None
    match_model: str | None = None
    statements_effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    concepts_effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    # The models offered for a run. Each needs an entry in `prices`.
    model_choices: list[str] = [
        "claude-haiku-5-5",
        "claude-sonnet-5-5",
        "claude-opus-5-5",
        "claude-fable-5-2",
    ]
    # Retry a declined request on the provider's recommended fallback model.
    extraction_fallbacks: bool = True
    # The models the server-side fallback is asked for. Only confirmed for Sonnet 5.5.
    fallback_models: list[str] = ["claude-sonnet-5-5"]
    # The model Ljós replies with, and the most tokens one reply may take. The model thinks
    # before it writes, and its thinking counts here too: never less than
    # `ROOM_TO_THINK` is asked for (D-160). How long a reply is, the prompt says.
    companion_model: str = "claude-sonnet-5-5"
    companion_max_tokens: int = 16000
    # The model that writes a conversation's summary at its end. Unset: `small_model`.
    summary_model: str | None = None
    # The safety check on every owner turn. Unset, it uses `small_model`. A check that
    # takes longer than the timeout counts as failed, and a failed check is `distress`.
    # Its thinking counts towards the tokens too, so it has the same room as a reply (D-160).
    safety_model: str | None = None
    safety_max_tokens: int = 16000
    safety_timeout_seconds: float = 6.0
    # The model that reads a photographed journal page. Unset: `extraction_model`.
    image_reader_model: str | None = None
    image_reader_max_tokens: int = 8000
    # Whether the analysis jobs are queued after a commit and after an owner's change
    # (M17). The extraction and companion scorecards switch them off: they measure
    # something else, and a live run of theirs must not pay for naming themes.
    analysis_jobs: bool = True
    # The model that names a theme from its concepts' names (M17). Unset: `small_model`.
    analysis_model: str | None = None
    # Whether a therapy session's summary is queued when the session is committed (M20).
    # The scorecards switch it off, as they do the analysis jobs. The owner asking for
    # a summary on the session's page queues it either way.
    insight_jobs: bool = True
    # The model that writes a session's summary (M20). Unset: `extraction_model`.
    insight_model: str | None = None
    transcription_model: str = "scribe_v3"
    # "direct" waits for the transcript in one request; "poll" submits and asks again later.
    transcription_mode: Literal["direct", "poll"] = "direct"
    # Zero-retention mode at ElevenLabs (enterprise accounts only).
    transcription_zero_retention: bool = False
    turn_classifier_model: str = "jev-latest"
    embedding_model: str = "fake-embedding"
    embedding_dimension: int = 256
    # Base URL of the hosted embedding API. Empty until the owner chooses a provider.
    embedding_base_url: str = ""

    # Prices in US dollars by model id, used only to estimate what a run cost: `input`,
    # `output`, `cache_read`, `cache_write` per million tokens; `audio_hour` per hour of
    # audio; `key_terms_hour` extra per hour when key terms are sent. Looked up 2026-12-06;
    # providers change them, so the figures shown are estimates.
    prices: dict[str, dict[str, float]] = {
        "claude-sonnet-5-5": {
            "input": 2.0, "output": 10.0, "cache_read": 0.10, "cache_write": 2.50,
        },
        "claude-haiku-5-5": {
            "input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125,
        },
        "claude-opus-5-5": {
            "input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0,
        },
        "claude-fable-5-2": {
            "input": 8.0, "output": 40.0, "cache_read": 0.20, "cache_write": 10.0,
        },
        "scribe_v3": {"audio_hour": 0.20, "key_terms_hour": 0.05},
        "voyage-4": {"input": 0.06},
        "jev-latest": {"input": 0.042},
    }  # fmt: skip

    # Pipeline thresholds (starting values from the plan; tuned in the evaluation harness).
    speaker_role_confidence_threshold: float = 0.9
    # A short turn is dropped as a bridge only when the classifier is at least this sure.
    turn_bridge_threshold: float = 0.8
    match_accept_threshold: float = 0.90
    match_review_threshold: float = 0.75
    # The same for what is felt, believed, done or needed, which is said in many ways (D-185).
    match_review_threshold_inner: float = 0.60

    # Sign-in.
    session_cookie_name: str = "atlas_session"
    session_ttl_hours: int = 24 * 14
    cookie_secure: bool = False
    # The phone app (D-181). It is locked behind the phone's own lock, so a sign-in lasts
    # longer there; the owner can end it from Settings. These are the only two pages that
    # may call the API from another address: the app on an iPhone, and on Android.
    app_session_ttl_hours: int = 24 * 90
    app_origins: list[str] = ["capacitor://localhost", "https://localhost"]
    # The largest file the app may send through the API: about nine hours of recording.
    file_max_bytes: int = 1024 * 1024 * 1024
    login_rate_limit_per_minute: int = 5
    seed_user_email: str = "owner@example.com"
    seed_user_password: SecretStr | None = None

    web_origin: str = "http://localhost:5173"

    # Worker.
    worker_name: str = "worker-1"
    worker_poll_seconds: float = 1.0
    job_lease_seconds: int = 900
    job_max_attempts: int = 3
    # Bulk extraction through the provider's batch interface: how long before a batch
    # is asked about again, and how many batches one stage of one source may send.
    batch_poll_seconds: float = 60.0
    batch_max_rounds: int = 40

    # The command the scheduled backup runs, from the repository's root. Empty: the
    # development set-up runs scripts/backup.sh, and any other has none.
    backup_command: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
