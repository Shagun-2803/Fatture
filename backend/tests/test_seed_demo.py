import pytest
from django.core.management import CommandError, call_command

from invoices.models import Invoice
from invoices.management.commands.seed_demo import placeholder_pdf
from users.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture
def debug_on(settings):
    settings.DEBUG = True


def test_seed_creates_users_roles_and_assignment(debug_on):
    call_command('seed_demo')

    accountant = User.objects.get(username='demo_accountant')
    assert accountant.is_accountant
    assert list(accountant.clients.values_list('username', flat=True)) == ['demo_client']
    assert User.objects.get(username='demo_admin').is_staff
    assert Invoice.objects.filter(client__username='demo_client').count() > 50
    assert Invoice.objects.filter(client__username='demo_client2').exists()


def test_seed_is_idempotent(debug_on):
    call_command('seed_demo')
    first = Invoice.objects.count()

    call_command('seed_demo')

    assert Invoice.objects.count() == first
    assert User.objects.filter(username='demo_client').count() == 1


def test_seed_reset_recreates_the_same_data(debug_on):
    call_command('seed_demo')
    first = Invoice.objects.count()

    call_command('seed_demo', reset=True)

    assert Invoice.objects.count() == first


def test_seed_refuses_without_debug(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command('seed_demo')


def test_seeded_accountant_sees_only_assigned_client_invoices(debug_on, auth):
    call_command('seed_demo')
    accountant = User.objects.get(username='demo_accountant')

    response = auth(accountant).get('/api/invoices/')

    # `count` is the total across all pages, not just the first 10 rows.
    assert response.data['count'] == Invoice.objects.filter(client__username='demo_client').count()
    assert {row['client']['username'] for row in response.data['results']} == {'demo_client'}


def test_placeholder_pdf_is_well_formed():
    data = placeholder_pdf('Hello')
    assert data.startswith(b'%PDF-1.4')
    assert data.rstrip().endswith(b'%%EOF')
    # startxref must point at the "xref" keyword.
    xref_at = int(data.rsplit(b'startxref\n', 1)[1].split(b'\n')[0])
    assert data[xref_at:xref_at + 4] == b'xref'
