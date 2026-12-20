"""Bug: /api/invoices/comments/ was a full read-write ModelViewSet.

- POST had no way to say which invoice the comment is for (the serializer
  has no `invoice` field), so it crashed with an IntegrityError -> HTTP 500.
- PATCH/DELETE worked on any comment on an invoice you can see, so a client
  could rewrite or delete the accountant's review notes.

Fix: the endpoint is read-only. Comments are created through the properly
scoped POST /api/invoices/<id>/add_comment/ and are an append-only record.
"""
import pytest

from invoices.models import InvoiceComment

pytestmark = pytest.mark.django_db


@pytest.fixture
def accountant_note(accountant, client_user, make_invoice):
    invoice = make_invoice(client_user)
    return InvoiceComment.objects.create(invoice=invoice, author=accountant, content='Missing VAT number')


def test_creating_through_the_comments_endpoint_is_not_allowed(auth, client_user):
    response = auth(client_user).post('/api/invoices/comments/', {'content': 'hello'}, format='json')

    assert response.status_code == 405
    assert not InvoiceComment.objects.exists()


def test_client_cannot_rewrite_the_accountants_comment(auth, client_user, accountant_note):
    response = auth(client_user).patch(
        f'/api/invoices/comments/{accountant_note.pk}/', {'content': 'All fine'}, format='json'
    )

    assert response.status_code == 405
    accountant_note.refresh_from_db()
    assert accountant_note.content == 'Missing VAT number'


def test_client_cannot_delete_the_accountants_comment(auth, client_user, accountant_note):
    response = auth(client_user).delete(f'/api/invoices/comments/{accountant_note.pk}/')

    assert response.status_code == 405
    assert InvoiceComment.objects.filter(pk=accountant_note.pk).exists()


def test_comments_can_still_be_listed_and_read(auth, client_user, accountant_note):
    api = auth(client_user)

    assert api.get('/api/invoices/comments/').data['count'] == 1
    assert api.get(f'/api/invoices/comments/{accountant_note.pk}/').data['content'] == 'Missing VAT number'
