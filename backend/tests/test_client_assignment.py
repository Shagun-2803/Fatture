"""assign_client: who may link a client to an accountant.

Bug: the action called get_object() on a queryset already filtered to the
accountant's *existing* clients, so assigning a new client always 404'd.

Design decision for the fix: being assigned to a client grants read access
to that client's invoices, so an accountant must not be able to self-assign
arbitrary clients. Assignment is an administrator (is_staff) action:
POST /api/users/<client_id>/assign_client/ {"accountant": <accountant_id>}
"""
import pytest

pytestmark = pytest.mark.django_db


def url(user):
    return f'/api/users/{user.pk}/assign_client/'


def test_staff_can_assign_a_new_client_to_an_accountant(auth, staff, accountant, other_client):
    response = auth(staff).post(url(other_client), {'accountant': accountant.pk}, format='json')

    assert response.status_code == 204
    assert accountant.clients.filter(pk=other_client.pk).exists()


def test_accountant_cannot_self_assign_an_arbitrary_client(auth, accountant, other_client):
    response = auth(accountant).post(url(other_client), {'accountant': accountant.pk}, format='json')

    assert response.status_code == 403
    assert not accountant.clients.filter(pk=other_client.pk).exists()


def test_client_cannot_assign_clients(auth, client_user, other_client, accountant):
    response = auth(client_user).post(url(other_client), {'accountant': accountant.pk}, format='json')

    assert response.status_code == 403


def test_only_client_users_can_be_assigned(auth, staff, accountant, make_user):
    another_accountant = make_user('dave', role='accountant')
    response = auth(staff).post(url(another_accountant), {'accountant': accountant.pk}, format='json')

    assert response.status_code == 400


def test_target_must_be_an_accountant(auth, staff, client_user, other_client):
    response = auth(staff).post(url(other_client), {'accountant': client_user.pk}, format='json')

    assert response.status_code == 400


@pytest.mark.parametrize('bad_value', [None, 'abc', 999999])
def test_missing_or_invalid_accountant_id_is_a_400(auth, staff, other_client, bad_value):
    body = {} if bad_value is None else {'accountant': bad_value}
    response = auth(staff).post(url(other_client), body, format='json')

    assert response.status_code == 400
