# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_app/apps.py
# What:  Registers the SMS app with Django (listed in INSTALLED_APPS).
# =============================================================================

from django.apps import AppConfig


class SmsAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sms_app"
    verbose_name = "SMS Sender"
