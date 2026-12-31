"""
Small jobs that a visitor shouldn't wait for (sending browser alerts). Two threads per web worker with
a limited queue, so a burst can't create hundreds of threads. On shutdown the queue gets a few
seconds to finish. Jobs live in memory: only put work here that may be lost if the server crashes
(an alert is also stored as a notification in the app). Scheduled work: `manage.py daily_maintenance`.
"""
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from django.db import connections

logger = logging.getLogger(__name__)

MAX_QUEUED = 500
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="background")
_room = threading.BoundedSemaphore(MAX_QUEUED)


def run_in_background(func, *args) -> bool:
    """Queues func(*args). Returns False, and drops the job, when the queue is full."""
    if not _room.acquire(blocking=False):
        logger.error("Background queue is full; dropped %s", func.__name__)
        return False

    def job():
        try:
            func(*args)
        except Exception:
            logger.exception("Background job %s failed", func.__name__)
        finally:
            connections.close_all()  # this thread's own database connection
            _room.release()

    try:
        _executor.submit(job)
    except RuntimeError:  # the server is shutting down
        _room.release()
        return False
    return True


def finish_background_jobs(seconds: float) -> None:
    """Waits up to `seconds` for queued jobs, then drops those that haven't started."""
    deadline = time.monotonic() + seconds
    while _room._value < MAX_QUEUED and time.monotonic() < deadline:
        time.sleep(0.05)
    _executor.shutdown(wait=False, cancel_futures=True)
