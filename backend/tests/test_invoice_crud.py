"""Invoice create / list / retrieve / update / delete for the owner, plus
input validation and the summary endpoint. Cross-user access is covered in
test_permissions.py."""
import datetime

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile

from invoices.models import Invoice
from tests.conftest import fake_pdf

pytestmark = pytest.mark.django_db


def expense(**extra):
    data = {'invoice_type': 'expense', 'amount': '99.90', 'date': '2026-03-10',
            'supplier_name': 'ACME', 'file': fake_pdf()}
    data.update(extra)
    return data


# --- create ----------------------------------------------------------------

def test_create_returns_201_and_stores_the_file(auth, client_user):
    response = auth(client_user).post('/api/invoices/', expense(), format='multipart')

    assert response.status_code == 201, response.data
    invoice = Invoice.objects.get()
    assert invoice.status == 'uploaded'
    assert default_storage.exists(invoice.file.name)


def test_create_without_file_is_400(auth, client_user):
    data = expense()
    del data['file']

    response = auth(client_user).post('/api/invoices/', data, format='multipart')

    assert response.status_code == 400
    assert 'file' in response.data


def test_create_rejects_disallowed_file_types(auth, client_user):
    exe = SimpleUploadedFile('virus.exe', b'MZ...', content_type='application/octet-stream')

    response = auth(client_user).post('/api/invoices/', expense(file=exe), format='multipart')

    assert response.status_code == 400
    assert 'file' in response.data


@pytest.mark.parametrize('field,value', [('amount', 'abc'), ('date', '10/03/2026'), ('invoice_type', 'gift')])
def test_create_rejects_malformed_fields(auth, client_user, field, value):
    response = auth(client_user).post('/api/invoices/', expense(**{field: value}), format='multipart')

    assert response.status_code == 400
    assert field in response.data


# Bug: these rules were written in InvoiceSerializer.validate, but creation
# uses InvoiceCreateSerializer, so they never ran and nameless invoices
# were accepted.
def test_expense_requires_a_supplier_name(auth, client_user):
    data = expense()
    del data['supplier_name']

    response = auth(client_user).post('/api/invoices/', data, format='multipart')

    assert response.status_code == 400
    assert 'supplier_name' in response.data


def test_revenue_requires_a_customer_name(auth, client_user):
    data = expense(invoice_type='revenue')
    del data['supplier_name']

    response = auth(client_user).post('/api/invoices/', data, format='multipart')

    assert response.status_code == 400
    assert 'customer_name' in response.data


# --- read ------------------------------------------------------------------

def test_list_returns_own_invoices_newest_first(auth, client_user, make_invoice):
    make_invoice(client_user, date=datetime.date(2026, 1, 1))
    make_invoice(client_user, date=datetime.date(2026, 2, 1))

    response = auth(client_user).get('/api/invoices/')

    assert response.status_code == 200
    assert response.data['count'] == 2
    assert [row['date'] for row in response.data['results']] == ['2026-02-01', '2026-01-01']


def test_list_is_paginated_by_ten(auth, client_user, make_invoice):
    for _ in range(12):
        make_invoice(client_user)

    first = auth(client_user).get('/api/invoices/')
    second = auth(client_user).get('/api/invoices/?page=2')

    assert first.data['count'] == 12
    assert len(first.data['results']) == 10
    assert len(second.data['results']) == 2


def test_retrieve_includes_absolute_file_url_and_comments(auth, client_user, make_invoice):
    invoice = make_invoice(client_user)
    auth(client_user).post(f'/api/invoices/{invoice.pk}/add_comment/', {'content': 'See attached'}, format='json')

    response = auth(client_user).get(f'/api/invoices/{invoice.pk}/')

    assert response.status_code == 200
    assert response.data['file_url'].startswith('http://testserver/media/invoices/')
    assert [c['content'] for c in response.data['comments']] == ['See attached']


# --- update / delete -------------------------------------------------------

def test_owner_can_update_description(auth, client_user, make_invoice):
    invoice = make_invoice(client_user)

    response = auth(client_user).patch(f'/api/invoices/{invoice.pk}/', {'description': 'Q1 rent'}, format='json')

    assert response.status_code == 200
    invoice.refresh_from_db()
    assert invoice.description == 'Q1 rent'


def test_update_cannot_change_amount_or_owner(auth, client_user, other_client, make_invoice):
    invoice = make_invoice(client_user, amount='100.00')

    auth(client_user).patch(f'/api/invoices/{invoice.pk}/', {'amount': '1.00', 'client': other_client.pk}, format='json')

    invoice.refresh_from_db()
    assert str(invoice.amount) == '100.00'
    assert invoice.client == client_user


def test_owner_can_delete_and_file_is_removed(auth, client_user, make_invoice, django_capture_on_commit_callbacks):
    invoice = make_invoice(client_user)
    path = invoice.file.name

    # django-cleanup deletes the file in transaction.on_commit(); each test runs
    # inside a transaction that is rolled back, so run those callbacks explicitly.
    with django_capture_on_commit_callbacks(execute=True):
        response = auth(client_user).delete(f'/api/invoices/{invoice.pk}/')

    assert response.status_code == 204
    assert not Invoice.objects.exists()
    # django-cleanup deletes the stored file when the row is deleted.
    assert not default_storage.exists(path)


# --- summary ---------------------------------------------------------------

def test_summary_totals_by_type_within_date_range(auth, client_user, make_invoice):
    make_invoice(client_user, '100.00', 'expense', datetime.date(2026, 3, 1))
    make_invoice(client_user, '50.00', 'expense', datetime.date(2026, 3, 15))
    make_invoice(client_user, '400.00', 'revenue', datetime.date(2026, 3, 20))
    make_invoice(client_user, '999.00', 'expense', datetime.date(2026, 5, 1))  # outside range

    response = auth(client_user).get('/api/invoices/summary/?start_date=2026-03-01&end_date=2026-03-31')

    assert response.status_code == 200
    assert response.data['expenses'] == {'total': 150, 'count': 2}
    assert response.data['revenue'] == {'total': 400, 'count': 1}


def test_summary_defaults_to_last_30_days(auth, client_user, make_invoice):
    today = datetime.date.today()
    make_invoice(client_user, '10.00', 'expense', today - datetime.timedelta(days=5))
    make_invoice(client_user, '20.00', 'expense', today - datetime.timedelta(days=60))

    response = auth(client_user).get('/api/invoices/summary/')

    assert response.data['expenses']['count'] == 1


def test_summary_with_no_invoices_returns_null_total(auth, client_user):
    response = auth(client_user).get('/api/invoices/summary/')

    assert response.status_code == 200
    assert response.data['expenses'] == {'total': None, 'count': 0}
