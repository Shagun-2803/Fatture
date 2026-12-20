"""Only accountants may move an invoice through uploaded -> reviewed -> processed.

Bug: InvoiceUpdateSerializer exposed `status` to everyone, so a client could
mark their own invoice as "processed by accountant".
"""
import pytest

pytestmark = pytest.mark.django_db


def test_client_cannot_change_status_of_own_invoice(auth, client_user, make_invoice):
    invoice = make_invoice(client_user)

    response = auth(client_user).patch(f'/api/invoices/{invoice.pk}/', {'status': 'processed'}, format='json')

    assert response.status_code == 400
    invoice.refresh_from_db()
    assert invoice.status == 'uploaded'


def test_client_can_still_edit_description(auth, client_user, make_invoice):
    invoice = make_invoice(client_user)

    response = auth(client_user).patch(f'/api/invoices/{invoice.pk}/', {'description': 'March rent'}, format='json')

    assert response.status_code == 200
    invoice.refresh_from_db()
    assert invoice.description == 'March rent'


def test_client_may_resend_unchanged_status(auth, client_user, make_invoice):
    """The edit form sends the whole object back; an unchanged status is fine."""
    invoice = make_invoice(client_user)

    response = auth(client_user).patch(
        f'/api/invoices/{invoice.pk}/', {'status': 'uploaded', 'description': 'x'}, format='json'
    )

    assert response.status_code == 200


def test_assigned_accountant_can_change_status(auth, accountant, client_user, make_invoice):
    invoice = make_invoice(client_user)

    response = auth(accountant).patch(f'/api/invoices/{invoice.pk}/', {'status': 'reviewed'}, format='json')

    assert response.status_code == 200
    invoice.refresh_from_db()
    assert invoice.status == 'reviewed'
