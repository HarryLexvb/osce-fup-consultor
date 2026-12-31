"""
OSCE FUP Portal URL Configuration.
"""

from django.contrib import admin
from django.urls import include, path

from fup_consult.ratelimit import rate_limit

admin_login = rate_limit("login", "LOGIN_RATE_PER_MINUTE")(admin.site.login)

urlpatterns = [
    path("admin/login/", admin_login),
    path("admin/", admin.site.urls),
    path("", include("fup_consult.urls")),
]
