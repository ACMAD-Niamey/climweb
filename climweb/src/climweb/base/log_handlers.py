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
# Wait after a failed send. Sending blocks the request, so retrying on every
# error during a mail outage would slow the whole site
RETRY_SECONDS = 60
# Redis may be the thing that is broken, so keep a per-process fallback
_local_last_sent: dict[str, float] = {}

# Runs to the last "@" of the token, because an unencoded password may itself
# hold "@", quotes or "/". Masking too much is safer than leaking part of one
_URL_PASSWORD = re.compile(r"([a-z][a-z0-9+.-]*://[^:/\s'\"]*:)\S*@", re.IGNORECASE)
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
            key = fingerprint(record)
            suppressed = self._claim_send(key)
            if suppressed is None:
                return
            try:
                mail_admins(self._subject(record), self._body(record, suppressed), fail_silently=False)
            except Exception:
                self._release_claim(key, suppressed)
                raise
        except Exception:
            # A logging handler must never break the request it is reporting on
            self.handleError(record)

    def _claim_send(self, key: str) -> int | None:
        """
        Return None if this error was already emailed within the interval,
        otherwise the number of repeats suppressed since the last email.
        """
        interval = settings.ADMIN_ERROR_EMAIL_INTERVAL_SECONDS
        now = time.monotonic()
        try:
            # add() is atomic, so only one gunicorn worker wins the right to send
            claimed = cache.add(f"{CACHE_PREFIX}:sent:{key}", 1, interval)
        except Exception:
            if now - _local_last_sent.get(key, float("-inf")) < interval:
                return None
            _local_last_sent[key] = now
            return 0

        if not claimed:
            self._count_repeat(key, interval)
            return None
        # remembered locally too, in case Redis goes away before the next one
        _local_last_sent[key] = now
        return self._take_repeat_count(key)

    def _count_repeat(self, key: str, interval: int) -> None:
        """Best effort: a lost count must never turn into an extra email."""
        count_key = f"{CACHE_PREFIX}:count:{key}"
        try:
            cache.add(count_key, 0, interval * 24)
            # raises if the sending worker deleted the key in between
            cache.incr(count_key)
        except Exception:
            pass

    def _take_repeat_count(self, key: str) -> int:
        count_key = f"{CACHE_PREFIX}:count:{key}"
        try:
            count = cache.get(count_key, 0)
            cache.delete(count_key)
            return count
        except Exception:
            return 0

    def _release_claim(self, key: str, suppressed: int) -> None:
        """Nothing was delivered, so let a later occurrence try again soon."""
        interval = settings.ADMIN_ERROR_EMAIL_INTERVAL_SECONDS
        _local_last_sent[key] = time.monotonic() - interval + RETRY_SECONDS
        try:
            cache.set(f"{CACHE_PREFIX}:sent:{key}", 1, RETRY_SECONDS)
            if suppressed:
                cache.set(f"{CACHE_PREFIX}:count:{key}", suppressed, interval * 24)
        except Exception:
            pass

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
