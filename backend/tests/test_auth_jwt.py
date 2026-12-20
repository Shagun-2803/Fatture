"""Registration, login and JWT behaviour, exercised through real tokens.

Most other test files use force_authenticate() to skip token handling; these
tests deliberately go through /api/token/ so the JWT setup itself is covered.
"""
import pytest

from tests.conftest import PASSWORD
from users.models import User

pytestmark = pytest.mark.django_db

SIGNUP = {
    'username': 'newbie', 'password': 'Unusual-pass-123', 'password2': 'Unusual-pass-123',
    'email': 'newbie@example.com', 'first_name': 'New', 'last_name': 'User',
}


def obtain(api, username, password=PASSWORD):
    return api.post('/api/token/', {'username': username, 'password': password}, format='json')


def bearer(api, token):
    api.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return api


# --- login -----------------------------------------------------------------

def test_login_returns_access_and_refresh_tokens(api, client_user):
    response = obtain(api, 'alice')

    assert response.status_code == 200
    assert set(response.data) == {'access', 'refresh'}


def test_wrong_password_is_rejected(api, client_user):
    assert obtain(api, 'alice', 'not-the-password').status_code == 401


def test_unknown_user_is_rejected(api, db):
    assert obtain(api, 'nobody').status_code == 401


def test_inactive_user_cannot_log_in(api, client_user):
    client_user.is_active = False
    client_user.save()

    assert obtain(api, 'alice').status_code == 401


# --- using tokens ----------------------------------------------------------

def test_access_token_authenticates_requests(api, client_user):
    access = obtain(api, 'alice').data['access']

    response = bearer(api, access).get('/api/users/me/')

    assert response.status_code == 200
    assert response.data['username'] == 'alice'


def test_request_without_token_is_401(api, db):
    assert api.get('/api/users/me/').status_code == 401
    assert api.get('/api/invoices/').status_code == 401


def test_garbage_token_is_401(api, db):
    assert bearer(api, 'not.a.jwt').get('/api/users/me/').status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(api, client_user):
    # SimpleJWT stores token_type in the payload and checks it, so a long-lived
    # refresh token cannot be replayed as a short-lived access token.
    refresh = obtain(api, 'alice').data['refresh']

    assert bearer(api, refresh).get('/api/users/me/').status_code == 401


def test_refresh_endpoint_issues_a_working_access_token(api, client_user):
    refresh = obtain(api, 'alice').data['refresh']

    response = api.post('/api/token/refresh/', {'refresh': refresh}, format='json')

    assert response.status_code == 200
    # ROTATE_REFRESH_TOKENS=True: a new refresh token comes back too.
    assert 'refresh' in response.data
    assert bearer(api, response.data['access']).get('/api/users/me/').status_code == 200


def test_tampered_token_is_rejected(api, client_user):
    access = obtain(api, 'alice').data['access']
    header, payload, signature = access.split('.')
    tampered = f'{header}.{payload}.{signature[:-2]}xx'

    assert bearer(api, tampered).get('/api/users/me/').status_code == 401


# --- registration ----------------------------------------------------------

def test_register_then_log_in_end_to_end(api, db):
    assert api.post('/api/users/', SIGNUP, format='json').status_code == 201

    response = obtain(api, 'newbie', 'Unusual-pass-123')

    assert response.status_code == 200


def test_registration_never_echoes_the_password(api, db):
    response = api.post('/api/users/', SIGNUP, format='json')

    assert 'password' not in response.data
    assert 'password2' not in response.data
    # Stored hashed, never in plain text.
    assert User.objects.get(username='newbie').password != 'Unusual-pass-123'


def test_mismatched_passwords_are_rejected(api, db):
    response = api.post('/api/users/', {**SIGNUP, 'password2': 'Different-pass-456'}, format='json')

    assert response.status_code == 400
    assert 'password' in response.data


@pytest.mark.parametrize('weak', ['123', 'password', '12345678901'])
def test_weak_passwords_are_rejected(api, db, weak):
    response = api.post('/api/users/', {**SIGNUP, 'password': weak, 'password2': weak}, format='json')

    assert response.status_code == 400
    assert not User.objects.filter(username='newbie').exists()


def test_duplicate_username_is_rejected(api, client_user):
    response = api.post('/api/users/', {**SIGNUP, 'username': 'alice'}, format='json')

    assert response.status_code == 400


# --- change password -------------------------------------------------------

def test_change_password_requires_the_old_password(auth, client_user):
    response = auth(client_user).post('/api/users/change_password/', {
        'old_password': 'wrong', 'new_password': 'Brand-new-pass-789', 'new_password2': 'Brand-new-pass-789',
    }, format='json')

    assert response.status_code == 400


def test_change_password_then_old_password_stops_working(api, client_user):
    access = obtain(api, 'alice').data['access']
    response = bearer(api, access).post('/api/users/change_password/', {
        'old_password': PASSWORD, 'new_password': 'Brand-new-pass-789', 'new_password2': 'Brand-new-pass-789',
    }, format='json')
    api.credentials()

    assert response.status_code == 204
    assert obtain(api, 'alice').status_code == 401
    assert obtain(api, 'alice', 'Brand-new-pass-789').status_code == 200
