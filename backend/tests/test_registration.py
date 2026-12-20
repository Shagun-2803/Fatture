import pytest

from users.models import User

pytestmark = pytest.mark.django_db

NEW_USER = {
    'username': 'newbie',
    'password': 'Unusual-pass-123',
    'password2': 'Unusual-pass-123',
    'email': 'newbie@example.com',
    'first_name': 'New',
    'last_name': 'User',
    'role': 'client',
}


def test_anonymous_visitor_can_register(api):
    """Bug: POST /api/users/ required a logged-in user, so nobody could sign up."""
    response = api.post('/api/users/', NEW_USER, format='json')

    assert response.status_code == 201, response.data
    assert User.objects.filter(username='newbie').exists()


def test_visitor_cannot_self_register_as_accountant(api):
    """Bug: anyone could sign up with role=accountant.

    Accountants can see their clients' invoices, so that role must be granted
    by an administrator (Django admin or the seed command), not self-chosen.
    """
    response = api.post('/api/users/', {**NEW_USER, 'role': 'accountant'}, format='json')

    assert response.status_code == 400
    assert 'role' in response.data
    assert not User.objects.filter(username='newbie').exists()


def test_registration_defaults_to_client_role(api):
    data = {k: v for k, v in NEW_USER.items() if k != 'role'}
    response = api.post('/api/users/', data, format='json')

    assert response.status_code == 201, response.data
    assert User.objects.get(username='newbie').role == 'client'
