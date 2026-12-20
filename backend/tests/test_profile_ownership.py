"""Bug: you could edit or delete any profile you can *see*.

UserViewSet's queryset (correctly) lets a client see their accountant and an
accountant see their clients. But update/partial_update/destroy used the same
queryset, so being able to see someone meant being able to change or delete
their account: a client could rename their accountant or delete them.

Rule after the fix: you may change or delete only your own account
(administrators may manage anyone).
"""
import pytest

from users.models import User

pytestmark = pytest.mark.django_db


def test_client_cannot_edit_their_accountants_profile(auth, client_user, accountant):
    response = auth(client_user).patch(f'/api/users/{accountant.pk}/', {'last_name': 'Hacked'}, format='json')

    assert response.status_code == 403
    accountant.refresh_from_db()
    assert accountant.last_name != 'Hacked'


def test_client_cannot_delete_their_accountant(auth, client_user, accountant):
    response = auth(client_user).delete(f'/api/users/{accountant.pk}/')

    assert response.status_code == 403
    assert User.objects.filter(pk=accountant.pk).exists()


def test_accountant_cannot_edit_a_clients_profile(auth, accountant, client_user):
    response = auth(accountant).put(
        f'/api/users/{client_user.pk}/', {'email': 'attacker@example.com'}, format='json'
    )

    assert response.status_code == 403
    client_user.refresh_from_db()
    assert client_user.email == 'alice@example.com'


def test_accountant_can_still_view_a_clients_profile(auth, accountant, client_user):
    assert auth(accountant).get(f'/api/users/{client_user.pk}/').status_code == 200


def test_user_can_delete_own_account(auth, other_client):
    assert auth(other_client).delete(f'/api/users/{other_client.pk}/').status_code == 204


def test_staff_can_edit_any_profile(auth, staff, client_user):
    staff.clients.add(client_user)  # staff must be able to see the user too
    response = auth(staff).patch(f'/api/users/{client_user.pk}/', {'company_name': 'Fixed'}, format='json')

    assert response.status_code == 200
