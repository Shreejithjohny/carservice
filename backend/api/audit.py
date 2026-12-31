"""Records sensitive actions (sign-ins, refunds, deletions, staff changes) in the AuditEvent table."""
import logging

from rest_framework.throttling import BaseThrottle

from config.logs import request_id

from .models import AuditEvent

logger = logging.getLogger("audit")


def client_ip(request) -> str | None:
    """The visitor's address, read the same way as for request limits (TRUSTED_PROXY_COUNT)."""
    ip = BaseThrottle().get_ident(request) if request is not None else ""
    return ip if ip and len(ip) <= 45 and all(c in "0123456789abcdefABCDEF.:" for c in ip) else None


def audit(event: str, request=None, actor=None, target: str = "", **details) -> None:
    """Never put passwords, codes or contact details in `details`; use record ids."""
    if actor is None and request is not None:
        user = getattr(request, "user", None)
        actor = user if user is not None and user.is_authenticated else None
    AuditEvent.objects.create(
        event=event, actor=actor, target=target[:100], ip_address=client_ip(request), request_id=request_id.get(), details=details
    )
    logger.info(event, extra={"data": {"actor_id": actor.pk if actor else None, "target": target, **details}})
