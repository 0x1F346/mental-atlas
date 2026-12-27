"""Administrative commands. These run as the database owner, outside the API.

python -m atlas.cli set-password    set the seeded user's password
python -m atlas.cli dev-password    development only: give a locked seed user a password
python -m atlas.cli phone-check     whether the password will do for a network (D-181)
python -m atlas.cli reembed         embed every statement and node again with the configured
                                    embedding model (D-062). Paid when the model is hosted.
python -m atlas.cli reembed --dry-run   only count the rows that would be embedded
"""

import argparse
import getpass
import sys

from sqlalchemy import create_engine, text

from atlas.api.security import hash_password, verify_password
from atlas.db.seed import LOCKED_PASSWORD_HASH
from atlas.settings import Settings, get_settings

DEV_PASSWORD = "atlas-dev"


def _set_password(email: str, password: str, only_if_locked: bool = False) -> int:
    """Sets it, and signs out every browser and phone."""
    engine = create_engine(get_settings().database_owner_url.get_secret_value())
    sql = "UPDATE users SET password_hash = :hash WHERE email = :email"
    if only_if_locked:
        sql += " AND password_hash = :locked"
    with engine.begin() as connection:
        changed = connection.execute(
            text(sql),
            {"hash": hash_password(password), "email": email, "locked": LOCKED_PASSWORD_HASH},
        ).rowcount
        if changed:
            # A new password is also how to be rid of whoever had the old one.
            connection.execute(
                text(
                    "DELETE FROM sessions WHERE user_id = "
                    "(SELECT id FROM users WHERE email = :email)"
                ),
                {"email": email},
            )
    engine.dispose()
    return int(changed)


def _has_password(email: str, password: str) -> bool:
    engine = create_engine(get_settings().database_owner_url.get_secret_value())
    with engine.connect() as connection:
        kept = connection.execute(
            text("SELECT password_hash FROM users WHERE email = :email"), {"email": email}
        ).scalar()
    engine.dispose()
    return kept is not None and verify_password(kept, password)


def _reembed(settings: Settings, dry_run: bool) -> int:
    """Re-embed each user's atlas. Prints counts and the model only, never text."""
    from atlas.db.session import user_session
    from atlas.pipeline.reembed import pending, reembed_user
    from atlas.providers.live import build_embedder

    embedder = build_embedder(settings)
    if embedder.model == "fake-embedding" and not dry_run:
        sys.stderr.write("no embedding provider is configured (D-014); nothing to do\n")
        return 1
    engine = create_engine(settings.database_owner_url.get_secret_value())
    with engine.connect() as connection:
        user_ids = [row[0] for row in connection.execute(text("SELECT id FROM users"))]
    engine.dispose()
    statements = nodes = 0
    for user_id in user_ids:
        if dry_run:
            with user_session(user_id) as session:
                done = pending(session, embedder.model)
        else:
            done = reembed_user(user_id, embedder)
        statements += done.statements
        nodes += done.nodes
    verb = "would embed" if dry_run else "embedded"
    sys.stdout.write(
        f"model={embedder.model} users={len(user_ids)} "
        f"{verb}: statements={statements} nodes={nodes}\n"
    )
    return 0


def _relayout(settings: Settings) -> int:
    """Place every user's landmarks under the current layout version. Prints counts only."""
    from atlas.db.session import user_session
    from atlas.pipeline.place import place_new_concepts

    engine = create_engine(settings.database_owner_url.get_secret_value())
    with engine.connect() as connection:
        user_ids = [row[0] for row in connection.execute(text("SELECT id FROM users"))]
    engine.dispose()
    placed = 0
    for user_id in user_ids:
        with user_session(user_id) as session:
            placed += place_new_concepts(session, user_id)
    sys.stdout.write(f"users={len(user_ids)} placed={placed}\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "set-password",
            "dev-password",
            "phone-check",
            "bucket-versioning",
            "ensure-bucket",
            "reembed",
            "relayout",
        ],
    )
    parser.add_argument("--email", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    email = (args.email or settings.seed_user_email).lower()

    if args.command == "reembed":
        return _reembed(settings, args.dry_run)
    if args.command == "relayout":
        return _relayout(settings)

    if args.command == "ensure-bucket":
        from atlas.providers.blob_s3 import S3BlobStore

        S3BlobStore(settings).ensure_bucket()
        return 0

    if args.command == "bucket-versioning":
        from atlas.providers.blob_s3 import S3BlobStore

        store = S3BlobStore(settings)
        store.ensure_bucket()
        status = store.enable_versioning()
        sys.stdout.write(f"bucket versioning: {status or 'not enabled'}\n")
        return 0 if status == "Enabled" else 1

    if args.command == "dev-password":
        if settings.environment != "development":
            sys.stderr.write("dev-password only runs in the development environment\n")
            return 1
        configured = settings.seed_user_password
        password = configured.get_secret_value() if configured else DEV_PASSWORD
        _set_password(email, password, only_if_locked=True)
        return 0

    if args.command == "phone-check":
        if _has_password(email, DEV_PASSWORD):
            sys.stderr.write(
                "your atlas still has the password from the instructions. Choose your own first:\n"
                "  cd backend && uv run python -m atlas.cli set-password\n"
            )
            return 1
        return 0

    configured = settings.seed_user_password
    password = configured.get_secret_value() if configured else getpass.getpass("New password: ")
    if len(password) < 12:
        sys.stderr.write("password must be at least 12 characters\n")
        return 1
    if not _set_password(email, password):
        sys.stderr.write("no such user\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
