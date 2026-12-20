"""Who an invoice belongs to when it is created.

Bug: perform_create always did serializer.save(client=request.user), so an
invoice uploaded by an accountant was stored as the *accountant's* invoice.

Fix: an accountant uploads on behalf of one of their assigned clients and
must say which (`client` field). A client's invoices are always their own.
"""
import pytest

from invoices.models import Invoice
from tests.conftest import fake_pdf

pytestmark = pytest.mark.django_db


def payload(**extra):
    data = {
        'invoice_type': 'expense', 'amount': '120.50', 'date': '2026-02-01',
        'supplier_name': 'ACME', 'file': fake_pdf(),
    }
    data.update(extra)
    return data


def test_client_invoice_belongs_to_the_client(auth, client_user):
    response = auth(client_user).post('/api/invoices/', payload(), format='multipart')

    assert response.status_code == 201, response.data
    assert Invoice.objects.get().client == client_user


def test_client_cannot_create_invoice_for_someone_else(auth, client_user, other_client):
    response = auth(client_user).post('/api/invoices/', payload(client=other_client.pk), format='multipart')

    assert response.status_code == 201, response.data
    assert Invoice.objects.get().client == client_user


def test_accountant_invoice_is_saved_under_the_chosen_client(auth, accountant, client_user):
    response = auth(accountant).post('/api/invoices/', payload(client=client_user.pk), format='multipart')

    assert response.status_code == 201, response.data
    assert Invoice.objects.get().client == client_user


def test_accountant_must_choose_a_client(auth, accountant):
    response = auth(accountant).post('/api/invoices/', payload(), format='multipart')

    assert response.status_code == 400
    assert 'client' in response.data
    assert not Invoice.objects.exists()


def test_accountant_cannot_upload_for_an_unassigned_client(auth, accountant, other_client):
    response = auth(accountant).post('/api/invoices/', payload(client=other_client.pk), format='multipart')

    assert response.status_code == 400
    assert not Invoice.objects.exists()
