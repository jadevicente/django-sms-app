# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_app/admin.py
# What:  Shows SMS messages in Django admin (/admin/) so the admin can
#        review every attempt. Accounts for M1, M2, M3 are also made there.
# =============================================================================

from django.contrib import admin

from .models import SMSMessage


@admin.register(SMSMessage)
class SMSMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "sender", "recipient", "status", "short_message", "error_message")
    list_filter = ("status", "sender", "created_at")
    search_fields = ("recipient", "message")
    readonly_fields = ("created_at", "updated_at", "status_checked_at", "provider_batch_id")
    date_hierarchy = "created_at"

    @admin.display(description="Message")
    def short_message(self, obj):
        return obj.message if len(obj.message) <= 40 else obj.message[:40] + "..."
