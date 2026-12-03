"""Settings for the test suite: no .env needed."""

import os

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-0123456789abcdef0123456789")
os.environ.setdefault("DEBUG", "True")

from .settings import *  # noqa: E402,F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast tests
