"""The scheduled backup (M28-T5; D-016).

"Schedule the backups from D-016 the same way." The job runs the same command the
owner can run by hand (`make backup`): a dump of the database into a directory the app
never reads, with dumps older than thirty days removed. Nothing here opens a dump.

The command comes from settings. The development set-up runs `scripts/backup.sh`; any
other set-up has no command until the owner gives one, and the job then fails with a
code and is not retried. What the command prints is not logged.
"""

import shlex
import subprocess
from pathlib import Path

from atlas.settings import REPO_ROOT, Settings

SCRIPT = REPO_ROOT / "scripts" / "backup.sh"
TIMEOUT_SECONDS = 15 * 60
NOT_CONFIGURED = "backup_not_configured"
FAILED = "backup_failed"
TIMED_OUT = "backup_timed_out"


class BackupFailed(Exception):
    """The backup did not run or did not finish. `code` is safe to log."""

    def __init__(self, code: str, *, retryable: bool = False) -> None:
        super().__init__(code)
        self.code, self.retryable = code, retryable


def command(settings: Settings) -> list[str] | None:
    """What to run, or None when this set-up has no backup command."""
    if settings.backup_command.strip():
        return shlex.split(settings.backup_command)
    if settings.environment == "development" and SCRIPT.is_file():
        return [str(SCRIPT)]
    return None


def run(settings: Settings, root: Path = REPO_ROOT) -> None:
    """Run the backup command from the repository's root and wait for it."""
    argv = command(settings)
    if not argv:
        raise BackupFailed(NOT_CONFIGURED)
    try:
        done = subprocess.run(
            argv,
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise BackupFailed(TIMED_OUT) from error
    except OSError as error:
        raise BackupFailed(NOT_CONFIGURED) from error
    if done.returncode != 0:
        # A database that is restarting may answer the next time.
        raise BackupFailed(FAILED, retryable=True)
