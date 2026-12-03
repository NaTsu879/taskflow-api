"""Settings for pytest.

Uses PostgreSQL when DATABASE_URL is set in the real environment (CI), otherwise in-memory SQLite.
"""

import os

# Decide before base.py reads .env: only a DATABASE_URL from the real environment counts.
_EXPLICIT_DATABASE_URL = os.environ.get("DATABASE_URL")

from .base import *  # noqa: E402,F401,F403
from .base import MIDDLEWARE  # noqa: E402

SECRET_KEY = "test-secret-key-that-is-long-enough-for-hs256-signing"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

if not _EXPLICIT_DATABASE_URL:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
