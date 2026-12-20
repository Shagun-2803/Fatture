"""Role-based isolation: who can see and change what.

Cast (see conftest.py):
  alice  - client
  bob    - another client
  carol  - accountant assigned to alice only

Access control is done by queryset filtering, so a row that is not yours
returns 404 (it is invisible), not 403. Both mean "denied"; 404 also avoids
confirming that the id exists.
"""
import datetime

import pytest

from invoices.models import Invoice, InvoiceComment

pytestmark = pytest.mark.django_db


@pytest.fixture
def alice_invoice(client_user, make_invoice):
    return make_invoice(client_user, '100.00', description='alice original')


@pytest.fixture
def bob_invoice(other_client, make_invoice):
    return make_invoice(other_client, '200.00', description='bob original')


# --- client vs another client ------------------------------------------------

def test_client_list_contains_only_own_invoices(auth, other_client, alice_invoice, bob_invoice):
    response = auth(other_client).get('/api/invoices/')

    assert [row['id'] for row in response.data['results']] == [bob_invoice.pk]


@pytest.mark.parametrize('method,suffix,body', [
    ('get', '', None),
    ('patch', '', {'description': 'hacked'}),
    ('put', '', {'description': 'hacked', 'status': 'uploaded'}),
    ('delete', '', None),
    ('post', 'add_comment/', {'content': 'hi'}),
])
def test_client_cannot_touch_another_clients_invoice(auth, other_client, alice_invoice, method, suffix, body):
    api = auth(other_client)

    response = getattr(api, method)(f'/api/invoices/{alice_invoice.pk}/{suffix}', body, format='json')

    assert response.status_code == 404
    alice_invoice.refresh_from_db()  # still exists, unchanged
    assert alice_invoice.description == 'alice original'
    assert not alice_invoice.comments.exists()


def test_client_summary_only_counts_own_invoices(auth, other_client, make_invoice, client_user):
    day = datetime.date.today()
    make_invoice(client_user, '1000.00', 'expense', day)
    make_invoice(other_client, '5.00', 'expense', day)

    response = auth(other_client).get('/api/invoices/summary/')

    assert response.data['expenses'] == {'total': 5, 'count': 1}


# --- accountant vs assigned / unassigned clients ---------------------------------

def test_accountant_lists_assigned_clients_invoices_only(auth, accountant, alice_invoice, bob_invoice):
    response = auth(accountant).get('/api/invoices/')

    assert [row['id'] for row in response.data['results']] == [alice_invoice.pk]


def test_accountant_can_read_and_comment_on_assigned_clients_invoice(auth, accountant, alice_invoice):
    api = auth(accountant)

    assert api.get(f'/api/invoices/{alice_invoice.pk}/').status_code == 200
    assert api.post(f'/api/invoices/{alice_invoice.pk}/add_comment/', {'content': 'OK'}, format='json').status_code == 201


@pytest.mark.parametrize('method,suffix,body', [
    ('get', '', None),
    ('patch', '', {'status': 'processed'}),
    ('delete', '', None),
    ('post', 'add_comment/', {'content': 'hi'}),
])
def test_accountant_cannot_touch_unassigned_clients_invoice(auth, accountant, bob_invoice, method, suffix, body):
    response = getattr(auth(accountant), method)(f'/api/invoices/{bob_invoice.pk}/{suffix}', body, format='json')

    assert response.status_code == 404
    bob_invoice.refresh_from_db()
    assert bob_invoice.status == 'uploaded'


def test_accountant_summary_only_counts_assigned_clients(auth, accountant, make_invoice, client_user, other_client):
    day = datetime.date.today()
    make_invoice(client_user, '70.00', 'revenue', day)
    make_invoice(other_client, '9000.00', 'revenue', day)

    response = auth(accountant).get('/api/invoices/summary/')

    assert response.data['revenue'] == {'total': 70, 'count': 1}


def test_accountant_does_not_see_own_invoices_from_before(auth, accountant, make_invoice):
    # Invoices whose client is the accountant themself (possible via the admin)
    # are not part of their client work and are not listed.
    make_invoice(accountant)

    assert auth(accountant).get('/api/invoices/').data['count'] == 0


def test_removing_a_client_revokes_access(auth, accountant, client_user, alice_invoice):
    api = auth(accountant)
    assert api.post(f'/api/users/{client_user.pk}/remove_client/').status_code == 204

    assert api.get(f'/api/invoices/{alice_invoice.pk}/').status_code == 404


def test_client_cannot_call_remove_client(auth, client_user, accountant):
    response = auth(client_user).post(f'/api/users/{client_user.pk}/remove_client/')

    assert response.status_code == 403
    assert accountant.clients.filter(pk=client_user.pk).exists()


# --- comments endpoint ---------------------------------------------------------

def test_comment_list_is_scoped_to_visible_invoices(auth, client_user, other_client, accountant, alice_invoice):
    InvoiceComment.objects.create(invoice=alice_invoice, author=accountant, content='for alice')

    assert auth(other_client).get('/api/invoices/comments/').data['count'] == 0
    assert auth(client_user).get('/api/invoices/comments/').data['count'] == 1
    assert auth(accountant).get('/api/invoices/comments/').data['count'] == 1


def test_blank_comment_is_rejected(auth, client_user, alice_invoice):
    response = auth(client_user).post(f'/api/invoices/{alice_invoice.pk}/add_comment/', {'content': ''}, format='json')

    assert response.status_code == 400


# --- user directory ----------------------------------------------------------

def test_client_user_list_shows_self_and_own_accountants_only(auth, client_user, other_client, accountant):
    usernames = {u['username'] for u in auth(client_user).get('/api/users/').data['results']}

    assert usernames == {'alice', 'carol'}


def test_accountant_user_list_shows_self_and_assigned_clients_only(auth, accountant, other_client):
    usernames = {u['username'] for u in auth(accountant).get('/api/users/').data['results']}

    assert usernames == {'carol', 'alice'}


def test_unrelated_user_profile_is_404(auth, client_user, other_client):
    assert auth(client_user).get(f'/api/users/{other_client.pk}/').status_code == 404


def test_user_can_edit_own_profile_but_not_their_role(auth, client_user):
    response = auth(client_user).patch(
        f'/api/users/{client_user.pk}/', {'company_name': 'Alice Ltd', 'role': 'accountant'}, format='json'
    )

    assert response.status_code == 200
    client_user.refresh_from_db()
    assert client_user.company_name == 'Alice Ltd'
    assert client_user.role == 'client'


# Bug: destroy used the same queryset as reading, so an accountant could
# delete their client's invoices (and the stored files). Invoices are the
# client's records; the accountant reviews them but must not delete them.
def test_accountant_cannot_delete_assigned_clients_invoice(auth, accountant, alice_invoice):
    response = auth(accountant).delete(f'/api/invoices/{alice_invoice.pk}/')

    assert response.status_code == 403
    assert Invoice.objects.filter(pk=alice_invoice.pk).exists()
