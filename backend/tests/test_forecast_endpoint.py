"""GET /api/invoices/forecast/: monthly series, scoping, params, outliers."""
import datetime

import pytest
from django.core.management import call_command
from django.utils import timezone

from invoices.management.commands.seed_demo import month_start
from users.models import User

pytestmark = pytest.mark.django_db

URL = '/api/invoices/forecast/'


def months_ago(k, day=10):
    return month_start(timezone.localdate(), k).replace(day=day)


def label(d):
    return f'{d.year:04d}-{d.month:02d}'


@pytest.fixture
def trending(make_invoice):
    """12 complete months: revenue 1000, 1100, ..., expenses flat 500."""
    def _make(user):
        for i, k in enumerate(range(12, 0, -1)):
            make_invoice(user, str(1000 + 100 * i), 'revenue', months_ago(k))
            make_invoice(user, '500.00', 'expense', months_ago(k))
    return _make


def series(data, client_index=0, kind='revenue'):
    return data['clients'][client_index]['series'][kind]


def test_requires_authentication(api):
    assert api.get(URL).status_code == 401


def test_perfect_trend_is_forecast_exactly(auth, client_user, trending):
    trending(client_user)

    data = auth(client_user).get(URL).data
    revenue, expense = series(data), series(data, kind='expense')

    # history 1000..2100 over t = 0..11 -> next three are 2200, 2300, 2400
    assert [p['value'] for p in revenue['forecast']] == [2200, 2300, 2400]
    assert revenue['slope_per_month'] == 100
    assert [p['value'] for p in expense['forecast']] == [500, 500, 500]
    assert [n['value'] for n in data['clients'][0]['net_forecast']] == [1700, 1800, 1900]
    assert revenue['backtest']['better'] == 'model'


def test_forecast_months_follow_the_last_complete_month(auth, client_user, trending):
    trending(client_user)

    data = auth(client_user).get(URL).data

    assert data['clients'][0]['last_complete_month'] == label(months_ago(1))
    assert [p['month'] for p in series(data)['forecast']] == \
        [label(months_ago(0)), label(month_start(timezone.localdate(), -1)), label(month_start(timezone.localdate(), -2))]


def test_current_month_is_excluded_from_history(auth, client_user, trending, make_invoice):
    trending(client_user)
    make_invoice(client_user, '99999.00', 'revenue', timezone.localdate())  # partial month

    revenue = series(auth(client_user).get(URL).data)

    assert revenue['history'][-1]['month'] == label(months_ago(1))
    assert all(h['total'] < 99999 for h in revenue['history'])


def test_months_without_invoices_count_as_zero(auth, client_user, make_invoice):
    make_invoice(client_user, '300.00', 'revenue', months_ago(4))
    make_invoice(client_user, '300.00', 'revenue', months_ago(2))

    history = series(auth(client_user).get(URL).data)['history']

    assert [h['total'] for h in history] == [300, 0, 300, 0]


def test_too_little_history_is_insufficient(auth, client_user, make_invoice):
    make_invoice(client_user, '300.00', 'revenue', months_ago(2))
    make_invoice(client_user, '300.00', 'revenue', months_ago(1))

    client = auth(client_user).get(URL).data['clients'][0]

    assert client['series']['revenue']['status'] == 'insufficient_data'
    assert client['net_forecast'] == []


def test_months_parameter(auth, client_user, trending):
    trending(client_user)

    assert len(series(auth(client_user).get(f'{URL}?months=6').data)['forecast']) == 6


@pytest.mark.parametrize('query', ['months=0', 'months=13', 'months=x', 'client=abc', 'exclude_outliers=maybe'])
def test_invalid_parameters_are_400(auth, client_user, query):
    assert auth(client_user).get(f'{URL}?{query}').status_code == 400


def test_client_never_sees_another_clients_forecast(auth, client_user, other_client, trending):
    trending(client_user)

    assert auth(other_client).get(URL).data['clients'] == []


def test_accountant_gets_assigned_clients_only(auth, accountant, client_user, other_client, trending):
    trending(client_user)
    trending(other_client)

    data = auth(accountant).get(URL).data
    filtered = auth(accountant).get(f'{URL}?client={other_client.pk}').data

    assert [c['client'] for c in data['clients']] == [client_user.pk]
    assert filtered['clients'] == []


def test_strong_outliers_are_excluded_and_reported(auth, client_user, trending, make_invoice):
    trending(client_user)
    spike = make_invoice(client_user, '50000.00', 'revenue', months_ago(6, day=20))

    with_exclusion = auth(client_user).get(URL).data['clients'][0]
    without = auth(client_user).get(f'{URL}?exclude_outliers=false').data['clients'][0]

    assert [e['invoice_id'] for e in with_exclusion['excluded_outliers']] == [spike.pk]
    assert [p['value'] for p in with_exclusion['series']['revenue']['forecast']] == [2200, 2300, 2400]
    assert without['excluded_outliers'] == []
    assert max(h['total'] for h in without['series']['revenue']['history']) > 50000


def test_demo_data_excluding_outliers_improves_the_backtest(auth, settings):
    settings.DEBUG = True
    call_command('seed_demo')
    accountant = User.objects.get(username='demo_accountant')
    api = auth(accountant)

    clean = api.get(URL).data['clients'][0]['series']
    raw = api.get(f'{URL}?exclude_outliers=false').data['clients'][0]['series']

    for kind in ('revenue', 'expense'):
        assert clean[kind]['backtest']['better'] == 'model'
        assert clean[kind]['backtest']['mae_model'] < raw[kind]['backtest']['mae_model']
        assert clean[kind]['residual_std'] < raw[kind]['residual_std']
