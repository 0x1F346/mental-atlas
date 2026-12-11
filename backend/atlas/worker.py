"""Background worker. It is the only part that calls AI providers and writes to the atlas."""

import signal
import threading
import time

from atlas.logging import get_logger
from atlas.pipeline import queue
from atlas.pipeline.handlers import HANDLERS
from atlas.pipeline.runner import work_once
from atlas.providers.registry import get_providers
from atlas.schedule import scheduler
from atlas.settings import get_settings

log = get_logger("atlas.worker")
# How often the worker looks for schedules that are due.
SCHEDULE_SECONDS = 30.0


def main() -> None:
    settings = get_settings()
    providers = get_providers()
    ensure_bucket = getattr(providers.blobs, "ensure_bucket", None)
    if ensure_bucket is not None and settings.environment == "development":
        ensure_bucket()

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    # Anything this worker held when it last stopped goes back on the queue.
    released = queue.release(settings.worker_name)
    log.info("worker.started", released=released, providers=settings.providers)
    looked_at = 0.0
    while not stop.is_set():
        # What is due is looked for on the first turn and then every so often. A time
        # missed while the worker was stopped is run once, here, on the next start.
        if time.monotonic() - looked_at >= SCHEDULE_SECONDS:
            looked_at = time.monotonic()
            try:
                queued = scheduler.tick()
                if queued:
                    log.info("worker.scheduled", queued=queued)
            except Exception as error:
                log.error("worker.schedule_error", error=error)
        try:
            worked = work_once(HANDLERS, providers, settings)
        except Exception as error:
            log.error("worker.loop_error", error=error)
            worked = False
        if not worked:
            stop.wait(settings.worker_poll_seconds)
    log.info("worker.stopped")


if __name__ == "__main__":
    main()
