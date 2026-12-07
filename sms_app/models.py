# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_app/models.py
# What:  The SMSMessage table. Every send attempt is saved here, including
#        failed ones, so the History page and dashboard can show them.
# =============================================================================

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class SMSMessage(models.Model):
    """One SMS that a logged-in user tried to send."""

    class Status(models.TextChoices):
        # TextBee accepted it and it is waiting for / being pushed to the phone
        SUBMITTED = "submitted", "Submitted"
        # The phone sent it and the carrier accepted it
        SENT = "sent", "Sent"
        # The carrier confirmed it arrived (needs a carrier delivery report)
        DELIVERED = "delivered", "Delivered"
        # TextBee has no confirmed state yet
        UNKNOWN = "unknown", "Unknown"
        # The phone or carrier could not send it
        FAILED = "failed", "Failed"
        # Our app could not hand it to TextBee (wrong key, no internet, limit...)
        NOT_SENT = "not_sent", "Not sent"

    # Statuses that will not change any more, so we stop checking them.
    FINAL_STATUSES = {Status.DELIVERED, Status.FAILED, Status.NOT_SENT}

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sms_messages",
    )
    recipient = models.CharField(max_length=13, help_text="Saved as +639XXXXXXXXX")
    message = models.TextField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.SUBMITTED
    )
    provider_batch_id = models.CharField(max_length=64, blank=True)
    error_message = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "SMS message"

    def __str__(self):
        return f"{self.recipient} - {self.get_status_display()} ({self.created_at:%Y-%m-%d %H:%M})"

    @property
    def is_final(self):
        return self.status in self.FINAL_STATUSES

    @property
    def can_resend(self):
        return self.status in {self.Status.FAILED, self.Status.NOT_SENT}

    @property
    def is_waiting_too_long(self):
        """True when a message has been 'Submitted' for a while.

        TextBee gives no error when the gateway phone is offline - the message
        just waits - so we show an amber warning after a few minutes.
        """
        if self.status != self.Status.SUBMITTED:
            return False
        limit = timedelta(minutes=settings.SMS_PENDING_WARNING_MINUTES)
        return timezone.now() - self.created_at > limit

    # ------------------------------------------------------------------
    # Daily limit helpers
    # ------------------------------------------------------------------
    @classmethod
    def sent_today_count(cls, user):
        """How many messages this user handed to TextBee today (PH time).

        'Not sent' attempts never reached TextBee, so they do not count.
        """
        start_of_day = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        return (
            cls.objects.filter(sender=user, created_at__gte=start_of_day)
            .exclude(status=cls.Status.NOT_SENT)
            .count()
        )

    @classmethod
    def sends_left_today(cls, user):
        return max(settings.SMS_DAILY_LIMIT - cls.sent_today_count(user), 0)
