"""Settings used by pytest (see pytest.ini).

Uses DATABASE_URL when it is set (CI and docker run the tests against
Postgres), otherwise an in-memory SQLite database so the suite runs with no
services at all.
"""
import os
import tempfile

import dj_database_url

from .settings import *  # noqa: F401,F403

DATABASES = {
    'default': dj_database_url.parse(os.environ['DATABASE_URL'])
    if os.getenv('DATABASE_URL')
    else {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}
}

# Uploaded test files go to a throwaway folder, never to S3.
MEDIA_ROOT = tempfile.mkdtemp(prefix='fatture-test-media-')
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

# Hashing passwords with PBKDF2 is deliberately slow; tests don't need that.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
