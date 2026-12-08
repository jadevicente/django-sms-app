# =============================================================================
# OWNER: M2 (Frontend / UX)
# File:  sms_app/forms.py
# What:  The Send SMS form and its validation rules:
#        - Philippine mobile numbers only, saved as +639XXXXXXXXX
#        - message required, max 459 characters (3 SMS parts)
# =============================================================================

import re

from django import forms

MAX_MESSAGE_LENGTH = 459  # 3 SMS parts x 153 characters

# Error messages shown under the fields (same wording as the project plan).
MSG_NUMBER_EMPTY = "Enter the recipient's mobile number."
MSG_NUMBER_NOT_DIGITS = "Numbers only, please."
MSG_NUMBER_LENGTH = "PH mobile numbers have 11 digits (09XX XXX XXXX)."
MSG_NUMBER_NOT_MOBILE = "Enter a mobile number starting with 09."
MSG_NUMBER_FOREIGN = "Only Philippine (+63) numbers are allowed."
MSG_MESSAGE_EMPTY = "Write a message before sending."
MSG_MESSAGE_TOO_LONG = f"Message is too long (max {MAX_MESSAGE_LENGTH} characters)."

# Only digits, spaces, dashes and one leading "+" are allowed in the input.
ALLOWED_NUMBER_CHARS = re.compile(r"^\+?[\d\s-]+$")


def normalize_ph_number(raw):
    """Turn any accepted PH mobile format into +639XXXXXXXXX.

    Accepted: 09171234567, +639171234567, 639171234567,
              0917 123 4567, 0917-123-4567
    Raises forms.ValidationError with a friendly message otherwise.
    """
    value = (raw or "").strip()
    if not value:
        raise forms.ValidationError(MSG_NUMBER_EMPTY)

    if not ALLOWED_NUMBER_CHARS.match(value):
        raise forms.ValidationError(MSG_NUMBER_NOT_DIGITS)

    # Step 1: remove spaces and dashes
    value = re.sub(r"[\s-]", "", value)

    # Step 2: change a leading +63, 63 or 0 into a 10-digit "rest" (9XXXXXXXXX)
    if value.startswith("+"):
        if not value.startswith("+63"):
            raise forms.ValidationError(MSG_NUMBER_FOREIGN)
        rest = value[3:]
    elif value.startswith("63"):
        rest = value[2:]
    elif value.startswith("0"):
        rest = value[1:]
    else:
        raise forms.ValidationError(MSG_NUMBER_NOT_MOBILE)

    # Step 3: PH mobile numbers are 9 + 9 more digits
    if not rest.startswith("9"):
        raise forms.ValidationError(MSG_NUMBER_NOT_MOBILE)
    if len(rest) != 10:
        raise forms.ValidationError(MSG_NUMBER_LENGTH)

    # We do NOT check network prefixes (0917 = Globe, etc.): because of mobile
    # number portability, a number can move to another network.
    return "+63" + rest


class SendSMSForm(forms.Form):
    recipient = forms.CharField(
        label="Recipient mobile number",
        required=False,  # we give our own "empty" message in clean_recipient
        max_length=20,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "0917 123 4567",
                "inputmode": "tel",
                "autocomplete": "off",
                "id": "id_recipient",
                "aria-describedby": "recipientHelp",
            }
        ),
    )
    message = forms.CharField(
        label="Message",
        required=False,  # we give our own "empty" message in clean_message
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": "Type your message here...",
                "id": "id_message",
                "data-max-length": MAX_MESSAGE_LENGTH,
                "aria-describedby": "messageCounter",
            }
        ),
    )

    def clean_recipient(self):
        return normalize_ph_number(self.cleaned_data.get("recipient"))

    def clean_message(self):
        text = (self.cleaned_data.get("message") or "").strip()
        if not text:
            raise forms.ValidationError(MSG_MESSAGE_EMPTY)
        if len(text) > MAX_MESSAGE_LENGTH:
            raise forms.ValidationError(MSG_MESSAGE_TOO_LONG)
        return text
