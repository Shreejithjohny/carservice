"""Log lines as JSON, one per line, with passwords, tokens and personal details removed."""
import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone

request_id: ContextVar[str] = ContextVar("request_id", default="")

_PATTERNS = [
    (re.compile(r"eyJ[\w-]{5,}\.[\w-]+\.[\w-]*"), "[token]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]{8,}"), r"\1 [token]"),
    # password=..., "otp_code": "...", SECRET_KEY='...'
    (
        re.compile(
            r"(?i)([\w-]*(?:password|passwd|secret|token|otp|credential|authorization|cookie|signature|api_?key|dsn)[\w-]*[\"']?\s*[:=]\s*)"
            r"(\"[^\"]*\"|'[^']*'|[^\s,;&}]+)"
        ),
        r"\1[hidden]",
    ),
    (re.compile(r"(\w+://)[^\s/@]+@"), r"\1[hidden]@"),  # postgres://user:pass@host
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<![\w.-])(?:\d[ -]?){13,19}(?![\w-])"), "[card]"),
    (re.compile(r"(?<![\w.])(?:\+91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?![\w.])"), "[phone]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class JsonFormatter(logging.Formatter):
    """Extra fields go in `extra={"data": {...}}`."""

    def format(self, record):
        line = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        if request_id.get():
            line["request_id"] = request_id.get()
        for key, value in (getattr(record, "data", None) or {}).items():
            line[key] = redact(value) if isinstance(value, str) else value
        if record.exc_info:
            line["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(line, ensure_ascii=False, default=str)


class OnlyCrashes(logging.Filter):
    """
    For Django's own request log: keeps errors with a stack trace, without the address, which can hold
    a token. RequestLogMiddleware already logs the status of every request.
    """

    def filter(self, record):
        if not record.exc_info:
            return False
        record.msg, record.args = "Unhandled error", ()
        return True


def scrub_error_report(event, hint):
    """For Sentry: the report keeps where the code failed, not the visitor's data."""
    if event.get("logger") == "access":  # the log line of the same failed request
        return None
    for key in ("request", "user", "breadcrumbs", "extra"):
        event.pop(key, None)
    for error in (event.get("exception") or {}).get("values") or []:
        error["value"] = redact(str(error.get("value") or ""))
    if event.get("logentry"):
        event["logentry"] = {"message": redact(str(event["logentry"].get("formatted") or event["logentry"].get("message") or ""))}
    event.setdefault("tags", {})["request_id"] = request_id.get() or "none"
    return event
