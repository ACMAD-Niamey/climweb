"""
Throttled replacement for Django's ``AdminEmailHandler``.

Django emails the admins once per failed request, with a full dump of the
settings. During an outage that means hundreds of near-identical messages that
also carry connection URLs (and their passwords). This handler sends one short
message per distinct error per interval; every occurrence still reaches the
container logs through the console handler.
"""
import hashlib
import logging
import re
import time
import traceback

from django.conf import settings
from django.core.cache import cache
from django.core.mail import mail_admins

CACHE_PREFIX = "admin-error-email"
# Redis may be the thing that is broken, so keep a per-process fallback
_local_last_sent: dict[str, float] = {}

_URL_PASSWORD = re.compile(r"([a-z][a-z0-9+.-]*://[^:/\s'\"]*:)[^@\s'\"]+@", re.IGNORECASE)
_VARIABLE_PARTS = re.compile(r"'[^']*'|\"[^\"]*\"|0x[0-9a-fA-F]+|\d+")


def redact(text: str) -> str:
    """Mask passwords embedded in connection URLs."""
    return _URL_PASSWORD.sub(r"\1********@", text)


def fingerprint(record: logging.LogRecord) -> str:
    """
    Identify "the same error". The request path is deliberately left out, so one
    database outage hitting many pages produces one email, not one per page.
    """
    if record.exc_info and record.exc_info[0]:
        error = f"{record.exc_info[0].__name__}:{record.exc_info[1]}"
    else:
        # record.msg is the unformatted template, so it has no request specifics
        error = f"{record.name}:{record.msg}"
    normalised = _VARIABLE_PARTS.sub("?", error)
    return hashlib.sha256(normalised.encode()).hexdigest()[:32]


class ThrottledAdminEmailHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            suppressed = self._claim_send(fingerprint(record))
            if suppressed is None:
                return
            mail_admins(self._subject(record), self._body(record, suppressed), fail_silently=True)
        except Exception:
            # A logging handler must never break the request it is reporting on
            self.handleError(record)

    def _claim_send(self, key: str) -> int | None:
        """
        Return None if this error was already emailed within the interval,
        otherwise the number of repeats suppressed since the last email.
        """
        interval = settings.ADMIN_ERROR_EMAIL_INTERVAL_SECONDS
        sent_key = f"{CACHE_PREFIX}:sent:{key}"
        count_key = f"{CACHE_PREFIX}:count:{key}"
        try:
            # add() is atomic, so only one gunicorn worker wins the right to send
            if cache.add(sent_key, 1, interval):
                suppressed = cache.get(count_key, 0)
                cache.delete(count_key)
                return suppressed
            cache.add(count_key, 0, interval * 24)
            cache.incr(count_key)
            return None
        except Exception:
            now = time.monotonic()
            if now - _local_last_sent.get(key, float("-inf")) < interval:
                return None
            _local_last_sent[key] = now
            return 0

    def _subject(self, record: logging.LogRecord) -> str:
        if record.exc_info and record.exc_info[0]:
            summary = f"{record.exc_info[0].__name__}: {record.exc_info[1]}"
        else:
            summary = record.getMessage()
        first_line = redact(summary).strip().split("\n")[0]
        return f"{record.levelname}: {first_line}"[:150]

    def _body(self, record: logging.LogRecord, suppressed: int) -> str:
        lines = [record.getMessage()]
        request = getattr(record, "request", None)
        if request is not None and hasattr(request, "path"):
            # Query strings can carry tokens, so only the path is included
            lines.append(f"Request: {request.method} {request.path}")
        if suppressed:
            lines.append(f"Repeats not emailed since the last message: {suppressed}")
        if record.exc_info:
            lines.append("")
            lines.append("".join(traceback.format_exception(*record.exc_info)))
        lines.append("Every occurrence is in the container logs.")
        return redact("\n".join(lines))
