"""The web server's settings; gunicorn reads this file by itself when started in this folder."""
import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"

# Processes x threads = requests handled at the same time, and also the most database connections this
# server keeps open (each thread keeps one and uses it again), plus 2 per process for browser alerts.
workers = int(os.getenv("WEB_CONCURRENCY", "2"))
worker_class = "gthread"
threads = int(os.getenv("WEB_THREADS", "4"))

timeout = 60  # a process that stops responding is replaced
# On a deploy: stop taking new requests, finish the running ones, then close. Render allows 30 seconds.
graceful_timeout = 20
keepalive = 5
# Replace each process now and then, so a slow memory leak in any library can't add up. The random
# part keeps them from restarting together.
max_requests = 2000
max_requests_jitter = 400
# Heartbeat files go in memory, not on a slow disk. The shared folder is safe here: gunicorn creates each
# file with a random name that only its own user can open, and unlinks it at once.
worker_tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None  # NOSONAR  # noqa: S108

# Requests are logged by config.middleware.RequestLogMiddleware, without addresses that hold private data
accesslog = None


def worker_exit(server, worker):
    """After the last request: give queued browser alerts a moment, then close the database connections."""
    from django.db import connections

    from api.background import finish_background_jobs

    finish_background_jobs(seconds=5)
    connections.close_all()
