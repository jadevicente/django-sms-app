# =============================================================================
# OWNER: M3 (Integration / QA)
# File:  sms_app/tests.py
# What:  Automated tests. Run with:   python manage.py test
#        TextBee is replaced with fake ("mock") replies, so the tests never
#        send a real SMS and never need the internet or the API key.
# =============================================================================

from datetime import timedelta
from unittest import mock

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape  # pages show ' as &#x27;

from . import forms
from .models import SMSMessage
from .services import textbee

Status = SMSMessage.Status
FAKE_SETTINGS = dict(
    TEXTBEE_API_KEY="test-key-123",
    TEXTBEE_DEVICE_ID="device-abc",
    TEXTBEE_BASE_URL="https://api.textbee.dev/api/v1",
    TEXTBEE_SIM_SLOT="",
    SMS_DAILY_LIMIT=15,
)


def fake_response(status_code=200, body=None):
    response = mock.Mock()
    response.status_code = status_code
    response.json.return_value = body if body is not None else {}
    return response


# -----------------------------------------------------------------------------
# 1. Phone number and message rules (forms.py)
# -----------------------------------------------------------------------------
class PhoneNumberRulesTests(TestCase):
    def test_accepted_formats_become_plus63(self):
        for raw in ["09171234567", "+639171234567", "639171234567",
                    "0917 123 4567", "0917-123-4567", "+63 917 123 4567"]:
            with self.subTest(raw=raw):
                self.assertEqual(forms.normalize_ph_number(raw), "+639171234567")

    def assert_rejected(self, raw, expected_message):
        with self.assertRaises(forms.forms.ValidationError) as ctx:
            forms.normalize_ph_number(raw)
        self.assertEqual(ctx.exception.messages[0], expected_message)

    def test_empty(self):
        self.assert_rejected("", forms.MSG_NUMBER_EMPTY)
        self.assert_rejected("   ", forms.MSG_NUMBER_EMPTY)

    def test_letters_or_symbols(self):
        self.assert_rejected("0917abc4567", forms.MSG_NUMBER_NOT_DIGITS)
        self.assert_rejected("0917#123#4567", forms.MSG_NUMBER_NOT_DIGITS)

    def test_wrong_length(self):
        self.assert_rejected("0917123456", forms.MSG_NUMBER_LENGTH)
        self.assert_rejected("091712345678", forms.MSG_NUMBER_LENGTH)

    def test_landline_or_not_mobile(self):
        self.assert_rejected("02 8123 4567", forms.MSG_NUMBER_NOT_MOBILE)
        self.assert_rejected("12345", forms.MSG_NUMBER_NOT_MOBILE)

    def test_foreign_number(self):
        self.assert_rejected("+14155550100", forms.MSG_NUMBER_FOREIGN)


class MessageRulesTests(TestCase):
    def test_empty_or_spaces(self):
        form = forms.SendSMSForm({"recipient": "09171234567", "message": "   "})
        self.assertFalse(form.is_valid())
        self.assertIn(forms.MSG_MESSAGE_EMPTY, form.errors["message"])

    def test_too_long(self):
        form = forms.SendSMSForm({"recipient": "09171234567", "message": "a" * 460})
        self.assertFalse(form.is_valid())
        self.assertIn(forms.MSG_MESSAGE_TOO_LONG, form.errors["message"])

    def test_valid(self):
        form = forms.SendSMSForm({"recipient": "0917 123 4567", "message": " Hello "})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["message"], "Hello")


# -----------------------------------------------------------------------------
# 2. TextBee service (services/textbee.py)
# -----------------------------------------------------------------------------
@override_settings(**FAKE_SETTINGS)
class TextBeeServiceTests(TestCase):
    @mock.patch("sms_app.services.textbee.requests.request")
    def test_send_success_returns_batch_id(self, request):
        request.return_value = fake_response(200, {"data": {
            "success": True, "message": "SMS added to queue for processing",
            "smsBatchId": "batch-1", "recipientCount": 1}})
        result = textbee.send_sms("+639171234567", "Hello")
        self.assertEqual(result.batch_id, "batch-1")
        _method, url = request.call_args.args
        self.assertTrue(url.endswith("/gateway/send-sms"))
        self.assertEqual(request.call_args.kwargs["headers"]["x-api-key"], "test-key-123")
        self.assertEqual(request.call_args.kwargs["json"]["recipients"], ["+639171234567"])

    def assert_send_error(self, response_or_exception, expected_message):
        with mock.patch("sms_app.services.textbee.requests.request") as request:
            if isinstance(response_or_exception, Exception):
                request.side_effect = response_or_exception
            else:
                request.return_value = response_or_exception
            with self.assertRaises(textbee.TextBeeError) as ctx:
                textbee.send_sms("+639171234567", "Hello")
        self.assertEqual(ctx.exception.user_message, expected_message)
        self.assertNotIn("test-key-123", ctx.exception.user_message)  # key never shown

    def test_wrong_api_key(self):
        self.assert_send_error(
            fake_response(401, {"error": "Unauthorized", "code": "AUTH_INVALID"}), textbee.MSG_BAD_KEY)

    def test_no_device(self):
        self.assert_send_error(
            fake_response(400, {"success": False, "error": "No enabled device found"}), textbee.MSG_NO_DEVICE)

    def test_limit_reached(self):
        self.assert_send_error(fake_response(429, {"message": "Daily limit reached"}), textbee.MSG_LIMIT)

    def test_other_rejection(self):
        self.assert_send_error(fake_response(400, {"error": "Invalid recipient"}), textbee.MSG_REJECTED)

    def test_timeout(self):
        self.assert_send_error(requests.Timeout("slow"), textbee.MSG_NETWORK)

    def test_no_internet(self):
        self.assert_send_error(requests.ConnectionError("offline"), textbee.MSG_NETWORK)

    @override_settings(TEXTBEE_API_KEY="")
    def test_missing_api_key(self):
        with self.assertRaises(textbee.TextBeeError) as ctx:
            textbee.send_sms("+639171234567", "Hello")
        self.assertEqual(ctx.exception.user_message, textbee.MSG_NOT_CONFIGURED)

    @mock.patch("sms_app.services.textbee.requests.request")
    def test_batch_status_mapping(self, request):
        cases = [("pending", "submitted"), ("dispatched", "submitted"), ("sent", "sent"),
                 ("delivered", "delivered"), ("failed", "failed"), ("unknown", "unknown")]
        for provider_status, app_status in cases:
            with self.subTest(provider_status=provider_status):
                request.return_value = fake_response(200, {"data": {
                    "_id": "batch-1", "messages": [{"status": provider_status}]}})
                self.assertEqual(textbee.get_batch_status("batch-1").status, app_status)

    @mock.patch("sms_app.services.textbee.requests.request")
    def test_failed_status_keeps_reason(self, request):
        request.return_value = fake_response(200, {"data": {"messages": [
            {"status": "failed", "errorMessage": "Generic failure"}]}})
        result = textbee.get_batch_status("batch-1")
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_reason, "Generic failure")

    @mock.patch("sms_app.services.textbee.requests.request")
    def test_check_connection(self, request):
        request.return_value = fake_response(200, {"data": {"totalDeviceCount": 1}})
        self.assertTrue(textbee.check_connection())
        request.return_value = fake_response(401, {"error": "Unauthorized"})
        self.assertFalse(textbee.check_connection())


# -----------------------------------------------------------------------------
# 3. Pages (views.py) - login, sending, history, privacy, limits
# -----------------------------------------------------------------------------
@override_settings(**FAKE_SETTINGS)
class ViewTests(TestCase):
    def setUp(self):
        cache.clear()
        # Navbar connection dot: pretend TextBee is reachable.
        patcher = mock.patch("sms_app.context_processors.textbee.check_connection", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.member = User.objects.create_user("m2", password="pass-12345")
        self.other = User.objects.create_user("m3", password="pass-12345")
        self.admin = User.objects.create_user("m1", password="pass-12345", is_staff=True)
        self.client.login(username="m2", password="pass-12345")

    def send(self, recipient="09171234567", message="Hello"):
        return self.client.post(reverse("send_sms"), {"recipient": recipient, "message": message}, follow=True)

    # --- login / security ---------------------------------------------------
    def test_logged_out_user_is_redirected_to_login(self):
        self.client.logout()
        for name in ("send_sms", "history"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response["Location"])

    def test_wrong_password_shows_error(self):
        self.client.logout()
        response = self.client.post(reverse("login"), {"username": "m2", "password": "wrong"})
        self.assertContains(response, "Wrong username or password")

    def test_send_page_has_csrf_token(self):
        self.assertContains(self.client.get(reverse("send_sms")), "csrfmiddlewaretoken")

    # --- sending --------------------------------------------------------------
    @mock.patch("sms_app.views.textbee.send_sms")
    def test_valid_send_is_saved_as_submitted(self, send_sms):
        send_sms.return_value = textbee.SendResult(batch_id="batch-1", provider_message="queued")
        response = self.send("0917 123 4567", "Hello")
        sms = SMSMessage.objects.get()
        self.assertEqual(sms.status, Status.SUBMITTED)
        self.assertEqual(sms.recipient, "+639171234567")
        self.assertEqual(sms.provider_batch_id, "batch-1")
        self.assertContains(response, "Message submitted to TextBee")
        self.assertNotContains(response, "delivered successfully")  # never claims delivery

    @mock.patch("sms_app.views.textbee.send_sms")
    def test_empty_fields_are_rejected_and_nothing_is_sent(self, send_sms):
        response = self.send("", "")
        self.assertContains(response, escape(forms.MSG_NUMBER_EMPTY))
        self.assertContains(response, escape(forms.MSG_MESSAGE_EMPTY))
        send_sms.assert_not_called()
        self.assertEqual(SMSMessage.objects.count(), 0)

    @mock.patch("sms_app.views.textbee.send_sms")
    def test_invalid_number_shows_field_error(self, send_sms):
        response = self.send("0917abc", "Hello")
        self.assertContains(response, escape(forms.MSG_NUMBER_NOT_DIGITS))
        send_sms.assert_not_called()

    @mock.patch("sms_app.views.textbee.send_sms")
    def test_provider_error_is_saved_as_not_sent(self, send_sms):
        send_sms.side_effect = textbee.TextBeeError(textbee.MSG_BAD_KEY, "HTTP 401")
        response = self.send()
        sms = SMSMessage.objects.get()
        self.assertEqual(sms.status, Status.NOT_SENT)
        self.assertEqual(sms.error_message, textbee.MSG_BAD_KEY)
        self.assertContains(response, escape(textbee.MSG_BAD_KEY))
        self.assertNotContains(response, "test-key-123")

    @override_settings(SMS_DAILY_LIMIT=1)
    @mock.patch("sms_app.views.textbee.send_sms")
    def test_daily_limit_blocks_extra_sends(self, send_sms):
        send_sms.return_value = textbee.SendResult(batch_id="b1", provider_message="")
        self.send()
        response = self.send()
        self.assertEqual(send_sms.call_count, 1)
        self.assertContains(response, "Daily SMS limit reached")

    # --- history ----------------------------------------------------------------
    def make_sms(self, user, status=Status.SUBMITTED, recipient="+639171234567", batch="b1"):
        return SMSMessage.objects.create(
            sender=user, recipient=recipient, message="Hi", status=status, provider_batch_id=batch)

    @mock.patch("sms_app.views.textbee.get_batch_status")
    def test_member_sees_only_own_messages(self, _status):
        self.make_sms(self.member, Status.DELIVERED, "+639171111111")
        self.make_sms(self.other, Status.DELIVERED, "+639172222222")
        response = self.client.get(reverse("history"))
        self.assertContains(response, "+639171111111")
        self.assertNotContains(response, "+639172222222")

    @mock.patch("sms_app.views.textbee.get_batch_status")
    def test_admin_sees_everyone(self, _status):
        self.make_sms(self.member, Status.DELIVERED, "+639171111111")
        self.make_sms(self.other, Status.DELIVERED, "+639172222222")
        self.client.login(username="m1", password="pass-12345")
        response = self.client.get(reverse("history"))
        self.assertContains(response, "+639171111111")
        self.assertContains(response, "+639172222222")

    @mock.patch("sms_app.views.textbee.get_batch_status")
    def test_refresh_updates_status(self, get_status):
        sms = self.make_sms(self.member, Status.SUBMITTED)
        get_status.return_value = textbee.StatusResult(status="delivered", error_reason="")
        response = self.client.post(reverse("refresh_status"), follow=True)
        sms.refresh_from_db()
        self.assertEqual(sms.status, Status.DELIVERED)
        self.assertContains(response, "Status updated for 1 message(s).")

    @mock.patch("sms_app.views.textbee.get_batch_status")
    def test_refresh_network_error_shows_message(self, get_status):
        self.make_sms(self.member, Status.SUBMITTED)
        get_status.side_effect = textbee.TextBeeError(textbee.MSG_NETWORK, "offline")
        response = self.client.post(reverse("refresh_status"), follow=True)
        self.assertContains(response, escape(textbee.MSG_NETWORK))

    @mock.patch("sms_app.views.textbee.get_batch_status")
    def test_waiting_too_long_shows_amber_note(self, get_status):
        get_status.side_effect = textbee.TextBeeError(textbee.MSG_NETWORK, "offline")
        sms = self.make_sms(self.member, Status.SUBMITTED)
        SMSMessage.objects.filter(pk=sms.pk).update(created_at=timezone.now() - timedelta(minutes=30))
        response = self.client.get(reverse("history"))
        self.assertContains(response, "The gateway phone may be offline")

    @mock.patch("sms_app.views.textbee.send_sms")
    def test_resend_failed_message(self, send_sms):
        send_sms.return_value = textbee.SendResult(batch_id="b2", provider_message="")
        failed = self.make_sms(self.member, Status.FAILED)
        self.client.post(reverse("resend_sms", args=[failed.pk]))
        self.assertEqual(SMSMessage.objects.count(), 2)
        self.assertEqual(SMSMessage.objects.first().status, Status.SUBMITTED)

    def test_cannot_resend_someone_elses_message(self):
        theirs = self.make_sms(self.other, Status.FAILED)
        response = self.client.post(reverse("resend_sms", args=[theirs.pk]))
        self.assertEqual(response.status_code, 404)
