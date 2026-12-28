import logging
import sys
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from climweb.base import log_handlers
from climweb.config.settings import base as base_settings


def make_record(message: str, path: str = "/a/") -> logging.LogRecord:
    try:
        raise RuntimeError(message)
    except RuntimeError:
        exc_info = sys.exc_info()
    return logging.LogRecord(
        "django.request", logging.ERROR, __file__, 1,
        "Internal Server Error: %s", (path,), exc_info,
    )


@override_settings(ADMINS=[("", "admin@example.com")], ADMIN_ERROR_EMAIL_INTERVAL_SECONDS=60)
class ThrottledAdminEmailHandlerTests(SimpleTestCase):
    def setUp(self) -> None:
        cache.clear()
        log_handlers._local_last_sent.clear()
        self.handler = log_handlers.ThrottledAdminEmailHandler()

    def test_same_error_on_different_pages_sends_one_email(self) -> None:
        for number in range(20):
            self.handler.emit(make_record(f"too many clients at 10.0.0.{number}", f"/page-{number}/"))
        self.assertEqual(len(mail.outbox), 1)

    def test_different_errors_each_send(self) -> None:
        self.handler.emit(make_record("too many clients"))
        self.handler.emit(make_record("disk full"))
        self.assertEqual(len(mail.outbox), 2)

    def test_next_email_reports_suppressed_repeats(self) -> None:
        record = make_record("too many clients")
        for _ in range(3):
            self.handler.emit(record)
        cache.delete(f"{log_handlers.CACHE_PREFIX}:sent:{log_handlers.fingerprint(record)}")
        self.handler.emit(record)
        self.assertIn("since the last message: 2", mail.outbox[1].body)

    def test_passwords_in_urls_are_masked(self) -> None:
        self.handler.emit(make_record("cannot reach redis://:s3cret@redis:6379/0"))
        self.assertNotIn("s3cret", mail.outbox[0].body + mail.outbox[0].subject)

    def test_passwords_with_awkward_characters_are_fully_masked(self) -> None:
        for password in ("pa'ss-tail", "pa@ss-tail", 'pa"ss-tail', "pa/ss-tail"):
            masked = log_handlers.redact(f"cannot reach redis://:{password}@redis:6379/0")
            self.assertEqual(masked, "cannot reach redis://:********@redis:6379/0")

    def test_failed_send_is_retried(self) -> None:
        record = make_record("too many clients")
        with mock.patch.object(log_handlers, "RETRY_SECONDS", 0), \
                mock.patch.object(self.handler, "handleError"):
            with mock.patch.object(log_handlers, "mail_admins", side_effect=OSError):
                self.handler.emit(record)
            self.handler.emit(record)
        self.assertEqual(len(mail.outbox), 1)

    def test_failed_send_is_not_retried_immediately(self) -> None:
        with mock.patch.object(self.handler, "handleError"), \
                mock.patch.object(log_handlers, "mail_admins", side_effect=OSError) as send:
            self.handler.emit(make_record("too many clients"))
            self.handler.emit(make_record("too many clients"))
        self.assertEqual(send.call_count, 1)

    def test_no_second_email_if_cache_fails_after_a_send(self) -> None:
        self.handler.emit(make_record("too many clients"))
        with mock.patch.object(log_handlers.cache, "add", side_effect=ConnectionError):
            self.handler.emit(make_record("too many clients"))
        self.assertEqual(len(mail.outbox), 1)

    def test_failed_repeat_count_does_not_send(self) -> None:
        self.handler.emit(make_record("too many clients"))
        with mock.patch.object(log_handlers.cache, "incr", side_effect=ValueError):
            log_handlers._local_last_sent.clear()
            self.handler.emit(make_record("too many clients"))
        self.assertEqual(len(mail.outbox), 1)

    def test_still_throttles_when_the_cache_is_down(self) -> None:
        with mock.patch.object(log_handlers.cache, "add", side_effect=ConnectionError):
            self.handler.emit(make_record("too many clients"))
            self.handler.emit(make_record("too many clients"))
        self.assertEqual(len(mail.outbox), 1)

    def test_production_logging_replaces_django_email_handler(self) -> None:
        # dev.py (and so the test settings) overrides LOGGING, so read base.py
        self.assertEqual(
            base_settings.LOGGING["handlers"]["mail_admins"]["class"],
            "climweb.base.log_handlers.ThrottledAdminEmailHandler",
        )
        self.assertEqual(base_settings.LOGGING["loggers"]["django"]["handlers"], ["mail_admins"])
