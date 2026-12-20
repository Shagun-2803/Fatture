"""GET /api/invoices/anomalies/: scoping, filters, edge cases, demo data."""
import datetime
from decimal import Decimal

import pytest
from django.core.management import call_command

from users.models import User

pytestmark = pytest.mark.django_db

URL = '/api/invoices/anomalies/'
NORMAL = ['600.00', '610.00', '590.00', '620.00', '580.00', '605.00', '595.00', '615.00']


@pytest.fixture
def with_outlier(make_invoice):
    """Give `user` eight ordinary expenses plus one huge one."""
    def _make(user, outlier='7800.00'):
        for i, amount in enumerate(NORMAL):
            make_invoice(user, amount, 'expense', datetime.date(2026, 1, i + 1))
        return make_invoice(user, outlier, 'expense', datetime.date(2026, 2, 1))
    return _make


def test_requires_authentication(api):
    assert api.get(URL).status_code == 401


def test_client_gets_own_outlier(auth, client_user, with_outlier):
    outlier = with_outlier(client_user)

    data = auth(client_user).get(URL).data

    assert [a['invoice_id'] for a in data['anomalies']] == [outlier.pk]
    assert data['anomalies'][0]['direction'] == 'high'
    assert data['groups'][0]['n'] == 9
    assert data['method']['robust_z_threshold'] == 3.5


def test_client_never_sees_another_clients_anomalies(auth, other_client, client_user, with_outlier):
    with_outlier(client_user)

    data = auth(other_client).get(URL).data

    assert data == {**data, 'groups': [], 'anomalies': []}


def test_accountant_sees_assigned_client_only(auth, accountant, client_user, other_client, with_outlier):
    mine = with_outlier(client_user)
    with_outlier(other_client)  # bob is not carol's client

    data = auth(accountant).get(URL).data

    assert [a['invoice_id'] for a in data['anomalies']] == [mine.pk]
    assert {g['client'] for g in data['groups']} == {client_user.pk}


def test_client_filter_cannot_reach_unassigned_clients(auth, accountant, other_client, with_outlier):
    with_outlier(other_client)

    data = auth(accountant).get(f'{URL}?client={other_client.pk}').data

    assert data['anomalies'] == [] and data['groups'] == []


def test_type_filter(auth, client_user, with_outlier, make_invoice):
    with_outlier(client_user)
    make_invoice(client_user, '100.00', 'revenue')

    data = auth(client_user).get(f'{URL}?type=revenue').data

    assert {g['invoice_type'] for g in data['groups']} == {'revenue'}
    assert data['anomalies'] == []


@pytest.mark.parametrize('query', ['client=abc', 'type=gift'])
def test_invalid_filters_are_400(auth, client_user, query):
    assert auth(client_user).get(f'{URL}?{query}').status_code == 400


def test_small_groups_report_insufficient_data(auth, client_user, make_invoice):
    make_invoice(client_user, '100.00')
    make_invoice(client_user, '99999.00')  # extreme, but only 2 invoices

    data = auth(client_user).get(URL).data

    assert data['groups'][0]['status'] == 'insufficient_data'
    assert data['anomalies'] == []


def test_expenses_and_revenue_are_scored_separately(auth, client_user, with_outlier, make_invoice):
    # Revenue invoices of ~7,800 are normal for this client; they must not
    # make the 7,800 *expense* look ordinary, nor be flagged themselves.
    outlier = with_outlier(client_user)
    for i in range(8):
        make_invoice(client_user, str(7700 + 20 * i), 'revenue', datetime.date(2026, 3, i + 1))

    data = auth(client_user).get(URL).data

    assert [a['invoice_id'] for a in data['anomalies']] == [outlier.pk]


def test_anomalies_sorted_by_score(auth, client_user, with_outlier, make_invoice):
    with_outlier(client_user)
    make_invoice(client_user, '2000.00', 'expense', datetime.date(2026, 2, 2))

    scores = [a['score'] for a in auth(client_user).get(URL).data['anomalies']]

    assert scores == sorted(scores, reverse=True) and len(scores) == 2


def test_demo_data_planted_outliers_rank_first(auth, settings):
    settings.DEBUG = True
    call_command('seed_demo')
    accountant = User.objects.get(username='demo_accountant')

    anomalies = auth(accountant).get(URL).data['anomalies']

    top_two = [(a['invoice_type'], a['amount']) for a in anomalies[:2]]
    assert top_two == [('expense', Decimal('7800.00')), ('revenue', Decimal('14500.00'))]
    assert all(a['score'] > 10 for a in anomalies[:2])
    # Anything else flagged in the random demo data is only borderline.
    assert all(a['score'] < 2 for a in anomalies[2:])
