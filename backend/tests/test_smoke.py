def test_me_endpoint_returns_current_user(auth, client_user):
    response = auth(client_user).get('/api/users/me/')
    assert response.status_code == 200
    assert response.data['username'] == 'alice'
