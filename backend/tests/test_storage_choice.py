import pytest
from django.core.exceptions import ImproperlyConfigured

from config.storage import LOCAL, S3, choose_file_storage


@pytest.mark.parametrize('aws_configured', [True, False])
def test_debug_always_uses_local_disk(aws_configured):
    # Even with real AWS keys present, development never touches the bucket.
    assert choose_file_storage(debug=True, use_local_storage=False, aws_configured=aws_configured) == LOCAL


def test_use_local_storage_overrides_production():
    assert choose_file_storage(debug=False, use_local_storage=True, aws_configured=True) == LOCAL


def test_production_with_aws_uses_s3():
    assert choose_file_storage(debug=False, use_local_storage=False, aws_configured=True) == S3


def test_production_without_aws_fails_loudly():
    with pytest.raises(ImproperlyConfigured):
        choose_file_storage(debug=False, use_local_storage=False, aws_configured=False)
