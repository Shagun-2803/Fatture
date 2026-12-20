import datetime
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from invoices.models import Invoice
from users.models import User

PASSWORD = 'S3cure-test-pass!'


@pytest.fixture
def api():
    """An unauthenticated DRF test client."""
    return APIClient()


@pytest.fixture
def make_user(db):
    def _make(username, role='client', **extra):
        return User.objects.create_user(
            username=username, password=PASSWORD, role=role,
            email=f'{username}@example.com', **extra,
        )
    return _make


@pytest.fixture
def client_user(make_user):
    return make_user('alice')


@pytest.fixture
def other_client(make_user):
    return make_user('bob')


@pytest.fixture
def accountant(make_user, client_user):
    """An accountant who is assigned to `client_user` (alice) only."""
    acc = make_user('carol', role='accountant')
    acc.clients.add(client_user)
    return acc


@pytest.fixture
def staff(make_user):
    return make_user('admin', role='accountant', is_staff=True)


@pytest.fixture
def auth(api):
    """auth(user) -> APIClient authenticated as that user (JWT-less shortcut)."""
    def _auth(user):
        api.force_authenticate(user=user)
        return api
    return _auth


def fake_pdf(name='invoice.pdf'):
    return SimpleUploadedFile(name, b'%PDF-1.4 test', content_type='application/pdf')


@pytest.fixture
def make_invoice(db):
    def _make(client, amount='100.00', invoice_type='expense', date=None, **extra):
        defaults = {'supplier_name': 'ACME'} if invoice_type == 'expense' else {'customer_name': 'Globex'}
        defaults.update(extra)
        return Invoice.objects.create(
            client=client, invoice_type=invoice_type, amount=Decimal(amount),
            date=date or datetime.date(2026, 1, 15), file=fake_pdf(), **defaults,
        )
    return _make
