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
