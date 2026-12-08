# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_app/urls.py
# What:  URL routes of the SMS app.
# =============================================================================

from django.urls import path

from . import views

urlpatterns = [
    path("", views.send_sms, name="send_sms"),
    path("history/", views.history, name="history"),
    path("history/refresh/", views.refresh_status, name="refresh_status"),
    path("history/<int:pk>/resend/", views.resend, name="resend_sms"),
]
