"""Decide where uploaded files are stored.

Kept as a plain function (no Django imports) so the rule can be unit-tested
without reloading settings.

Rule:
  * DEBUG=True or USE_LOCAL_STORAGE=true -> local disk (FileSystemStorage,
    files under MEDIA_ROOT). No AWS account needed for development.
  * otherwise (production)               -> S3, which requires the three AWS
    variables. If they are missing we fail at startup instead of silently
    writing invoices to the container's disk, where they would be lost on
    the next deploy.
"""
from django.core.exceptions import ImproperlyConfigured

LOCAL = 'django.core.files.storage.FileSystemStorage'
S3 = 'storages.backends.s3boto3.S3Boto3Storage'


def choose_file_storage(debug, use_local_storage, aws_configured):
    if debug or use_local_storage:
        return LOCAL
    if not aws_configured:
        raise ImproperlyConfigured(
            'Production (DEBUG=False) stores uploads in S3: set AWS_ACCESS_KEY_ID, '
            'AWS_SECRET_ACCESS_KEY and AWS_STORAGE_BUCKET_NAME, or set '
            'USE_LOCAL_STORAGE=true to keep files on local disk.'
        )
    return S3
