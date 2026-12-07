# =============================================================================
# OWNER: M1 (Backend)
# File:  sms_project/urls.py
# What:  Top-level URL routes: admin, login/logout, and the SMS app pages.
# =============================================================================

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    # Logout only works with POST (the navbar uses a small form) - safer than a link.
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("sms_app.urls")),
]
