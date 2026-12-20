"""The OpenAPI schema and Swagger UI: served, complete, and warning-free."""
import pytest
import yaml
from django.core.management import call_command

pytestmark = pytest.mark.django_db


def test_schema_is_public_and_lists_the_custom_endpoints(api):
    response = api.get('/api/schema/')

    assert response.status_code == 200
    schema = yaml.safe_load(response.content)
    assert schema['openapi'].startswith('3.')
    for path in ('/api/invoices/', '/api/invoices/anomalies/', '/api/invoices/forecast/',
                 '/api/invoices/summary/', '/api/token/', '/api/users/me/'):
        assert path in schema['paths']


def test_schema_documents_jwt_bearer_auth(api):
    schema = yaml.safe_load(api.get('/api/schema/').content)

    assert schema['components']['securitySchemes']['jwtAuth']['scheme'] == 'bearer'


def test_forecast_query_parameters_are_typed(api):
    schema = yaml.safe_load(api.get('/api/schema/').content)
    params = {p['name']: p['schema']['type']
              for p in schema['paths']['/api/invoices/forecast/']['get']['parameters']}

    assert params == {'client': 'integer', 'months': 'integer', 'exclude_outliers': 'boolean'}


def test_swagger_ui_is_served(api):
    response = api.get('/api/docs/')

    assert response.status_code == 200
    assert b'swagger' in response.content.lower()


def test_public_docs_do_not_open_the_api(api):
    # The docs describe the endpoints; the endpoints themselves still need a JWT.
    assert api.get('/api/invoices/').status_code == 401


def test_schema_generates_without_warnings(tmp_path):
    # --fail-on-warn exits non-zero if any view can't be described (e.g. a new
    # @action without @extend_schema, or a get_queryset that breaks without a user).
    call_command('spectacular', '--validate', '--fail-on-warn', '--file', str(tmp_path / 'schema.yml'))

    assert (tmp_path / 'schema.yml').stat().st_size > 0
