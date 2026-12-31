"""Settings for tests only: a throwaway key and nothing read from the real setup."""

import os
import secrets
import tempfile

os.environ["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(50)
os.environ["DJANGO_DEBUG"] = "False"
os.environ["DJANGO_ALLOWED_HOSTS"] = "testserver,localhost,127.0.0.1"
os.environ["DJANGO_MEDIA_ROOT"] = tempfile.mkdtemp(prefix="osce-test-media-")
os.environ["DJANGO_DB_PATH"] = os.path.join(os.environ["DJANGO_MEDIA_ROOT"], "test.sqlite3")
os.environ["DJANGO_HTTPS"] = "False"
os.environ["DJANGO_TRUST_X_FORWARDED_PROTO"] = "False"
os.environ["DJANGO_CSRF_TRUSTED_ORIGINS"] = ""
os.environ["OSCE_ALLOW_LOOPBACK"] = "True"
for name in ("LOOKUP_RATE", "UPLOAD_RATE", "LOGIN_RATE"):
    os.environ[f"{name}_PER_MINUTE"] = "0"
os.environ["OSCE_MAX_REQUESTS_PER_SECOND"] = "0"
# Point at a host that cannot resolve, so an unmocked request can never reach a real service.
os.environ["OSCE_FUP_BASE"] = "https://fup.invalid"
os.environ["OSCE_PERFILPROV_BASE"] = "https://perfil.invalid"

from osce_fup_portal.settings import *  # noqa: E402, F403
