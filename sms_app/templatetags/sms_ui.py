# =============================================================================
# OWNER: M2 (Frontend / UX)
# File:  sms_app/templatetags/sms_ui.py
# What:  Small template helpers for the UI:
#          {% status_badge sms.status %}  -> colored badge with icon + word
#          {{ form.field|with_state }}    -> adds red "is-invalid" styling
# Colors (see static/sms_app/css/style.css):
#   Submitted = blue, Sent = teal, Delivered = green, Unknown = amber,
#   Failed = red, Not sent = red (dashed border)
# Every badge has an icon AND a word, so it still works for color-blind users.
# =============================================================================

from django import template

register = template.Library()

STATUS_STYLES = {
    "submitted": {"label": "Submitted", "icon": "bi-send-check", "hint": "TextBee accepted it; waiting for the phone"},
    "sent": {"label": "Sent", "icon": "bi-check2", "hint": "The phone sent it and the carrier accepted it"},
    "delivered": {"label": "Delivered", "icon": "bi-check2-all", "hint": "The carrier confirmed it arrived"},
    "unknown": {"label": "Unknown", "icon": "bi-question-circle", "hint": "No confirmation yet"},
    "failed": {"label": "Failed", "icon": "bi-x-circle", "hint": "The phone or carrier could not send it"},
    "not_sent": {"label": "Not sent", "icon": "bi-exclamation-octagon", "hint": "It never reached TextBee"},
}


@register.inclusion_tag("sms_app/partials/status_badge.html")
def status_badge(status):
    style = STATUS_STYLES.get(status, STATUS_STYLES["unknown"])
    return {"status": status, **style}


@register.simple_tag
def status_styles():
    """All styles, used for the color legend on the History page."""
    return [{"status": key, **value} for key, value in STATUS_STYLES.items()]


@register.filter
def with_state(field):
    """Render a form field, adding Bootstrap's red error style if it has errors."""
    css = field.field.widget.attrs.get("class", "")
    attrs = {"class": css}
    if field.errors:
        attrs["class"] = f"{css} is-invalid"
        attrs["aria-invalid"] = "true"
    return field.as_widget(attrs=attrs)
