# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_app/views.py
# What:  The pages and actions of the app:
#          send_sms        GET shows the form, POST validates and sends
#          history         list of messages + dashboard counts + filters
#          refresh_status  POST: ask TextBee for the latest statuses
#          resend          POST: send a failed message again
#        Uses: forms.py (M2) for validation, services/textbee.py (M3) for TextBee.
# =============================================================================

import logging
import re
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import SendSMSForm
from .models import SMSMessage
from .services import textbee

logger = logging.getLogger("sms_app")
Status = SMSMessage.Status

MSG_SUBMITTED = "Message submitted to TextBee. Check History for its delivery status."
MSG_DAILY_LIMIT = "Daily SMS limit reached. Try again tomorrow."


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def visible_messages(user):
    """Admins (staff) see everyone's messages; members see only their own."""
    queryset = SMSMessage.objects.select_related("sender")
    return queryset if user.is_staff else queryset.filter(sender=user)


def submit_to_textbee(user, recipient, text):
    """Save the attempt, hand it to TextBee, and record the result.

    Returns (sms, error_message). error_message is None when TextBee accepted it.
    """
    sms = SMSMessage(sender=user, recipient=recipient, message=text)
    try:
        result = textbee.send_sms(recipient, text)
    except textbee.TextBeeError as exc:
        sms.status = Status.NOT_SENT
        sms.error_message = exc.user_message
        sms.save()
        logger.warning("SMS %s not sent: %s", sms.pk, exc.detail)
        return sms, exc.user_message

    sms.status = Status.SUBMITTED
    sms.provider_batch_id = result.batch_id
    sms.save()
    return sms, None


def refresh_statuses(queryset, limit, timeout=None, skip_checked_within=0):
    """Ask TextBee about messages that are not final yet.

    Returns (number_changed, error_message_or_None).
    """
    now = timezone.now()
    candidates = (
        queryset.exclude(status__in=SMSMessage.FINAL_STATUSES)
        .exclude(provider_batch_id="")
        .order_by("-created_at")[:limit]
    )
    changed = 0
    for sms in candidates:
        if (
            skip_checked_within
            and sms.status_checked_at
            and (now - sms.status_checked_at).total_seconds() < skip_checked_within
        ):
            continue
        try:
            result = textbee.get_batch_status(sms.provider_batch_id, timeout=timeout)
        except textbee.TextBeeError as exc:
            logger.warning("Status check stopped: %s", exc.detail)
            return changed, exc.user_message

        new_status = result.status
        # Never move a message backwards from "Sent" to "Unknown".
        if new_status == Status.UNKNOWN and sms.status == Status.SENT:
            new_status = Status.SENT

        if new_status != sms.status:
            changed += 1
        sms.status = new_status
        if result.error_reason:
            sms.error_message = result.error_reason
        sms.status_checked_at = now
        sms.save(update_fields=["status", "error_message", "status_checked_at", "updated_at"])
    return changed, None


def history_url(status="", q=""):
    """History page URL that keeps the current filters."""
    params = {key: value for key, value in (("status", status), ("q", q)) if value}
    url = reverse("history")
    return f"{url}?{urlencode(params)}" if params else url


# -----------------------------------------------------------------------------
# Pages
# -----------------------------------------------------------------------------
@login_required
def send_sms(request):
    sends_left = SMSMessage.sends_left_today(request.user)
    form = SendSMSForm(request.POST or None)

    if request.method == "POST":
        if sends_left <= 0:
            messages.error(request, MSG_DAILY_LIMIT)
            return redirect("send_sms")

        if form.is_valid():
            sms, error = submit_to_textbee(
                request.user, form.cleaned_data["recipient"], form.cleaned_data["message"]
            )
            if error is None:
                messages.success(request, MSG_SUBMITTED)
                # Redirect after success so refreshing the page cannot send twice.
                return redirect("send_sms")
            # Keep what the user typed so they can try again.
            messages.error(request, error)
            sends_left = SMSMessage.sends_left_today(request.user)

    context = {
        "form": form,
        "sends_left": sends_left,
        "daily_limit": settings.SMS_DAILY_LIMIT,
        "recent": SMSMessage.objects.filter(sender=request.user)[:5],
    }
    return render(request, "sms_app/send.html", context)


@login_required
def history(request):
    base = visible_messages(request.user)

    # Quick automatic check of the newest waiting messages (short timeout so
    # the page stays fast even if the internet or TextBee is down).
    refresh_statuses(base, limit=5, timeout=4, skip_checked_within=30)

    counts = base.aggregate(
        total=Count("id"),
        delivered=Count("id", filter=Q(status=Status.DELIVERED)),
        sent=Count("id", filter=Q(status=Status.SENT)),
        waiting=Count("id", filter=Q(status__in=[Status.SUBMITTED, Status.UNKNOWN])),
        failed=Count("id", filter=Q(status__in=[Status.FAILED, Status.NOT_SENT])),
    )

    # Filters: ?status=delivered  and  ?q=0917
    status_filter = request.GET.get("status", "")
    search = request.GET.get("q", "").strip()
    queryset = base
    if status_filter in Status.values:
        queryset = queryset.filter(status=status_filter)
    else:
        status_filter = ""
    if search:
        digits = re.sub(r"\D", "", search)
        digits = re.sub(r"^(63|0)", "", digits)  # 0917 / 63917 -> 917
        queryset = queryset.filter(recipient__contains=digits) if digits else queryset.none()

    page = Paginator(queryset, 15).get_page(request.GET.get("page"))

    context = {
        "page": page,
        "counts": counts,
        "status_choices": Status.choices,
        "status_filter": status_filter,
        "search": search,
        "show_sender": request.user.is_staff,
        "pending_minutes": settings.SMS_PENDING_WARNING_MINUTES,
    }
    return render(request, "sms_app/history.html", context)


@login_required
@require_POST
def refresh_status(request):
    changed, error = refresh_statuses(visible_messages(request.user), limit=25)
    if error:
        messages.error(request, error)
    elif changed:
        messages.success(request, f"Status updated for {changed} message(s).")
    else:
        messages.info(request, "Statuses are up to date.")
    return redirect(history_url(request.POST.get("status", ""), request.POST.get("q", "")))


@login_required
@require_POST
def resend(request, pk):
    original = get_object_or_404(visible_messages(request.user), pk=pk)

    if not original.can_resend:
        messages.warning(request, "Only failed or not-sent messages can be resent.")
    elif SMSMessage.sends_left_today(request.user) <= 0:
        messages.error(request, MSG_DAILY_LIMIT)
    else:
        _sms, error = submit_to_textbee(request.user, original.recipient, original.message)
        if error:
            messages.error(request, error)
        else:
            messages.success(request, MSG_SUBMITTED)
    return redirect("history")
