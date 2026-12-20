"""python manage.py seed_demo [--reset] [--force]

Creates demo data for local development:

  demo_admin       staff superuser (Django admin, can assign clients)
  demo_accountant  accountant, assigned to demo_client only
  demo_client      client with ~18 months of invoices, including two
                   deliberate outliers (useful for the anomaly detector)
  demo_client2     client NOT assigned to the accountant (shows isolation)

All demo users share the password from DEMO_PASSWORD (default below).
The command is idempotent: if the demo users already exist it does nothing,
unless --reset is given. It refuses to run with DEBUG=False unless --force.
"""
import datetime
import os
import random
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from invoices.models import Invoice
from users.models import User

DEFAULT_PASSWORD = 'Demo-pass-2026'
DEMO_USERNAMES = ['demo_admin', 'demo_accountant', 'demo_client', 'demo_client2']


def placeholder_pdf(title):
    """Return the bytes of a tiny, valid one-page PDF showing `title`.

    A PDF is a list of numbered objects plus a cross-reference table giving
    each object's byte offset, which is why the offsets are computed here.
    """
    text = title.replace('\\', '').replace('(', '').replace(')', '')
    stream = f'BT /F1 18 Tf 72 720 Td ({text}) Tj ET'.encode()
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
        b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    out = bytearray(b'%PDF-1.4\n')
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + body + b'\nendobj\n'
    xref_at = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1)
    for offset in offsets:
        out += b'%010d 00000 n \n' % offset
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, xref_at)
    return bytes(out)


def month_start(today, months_back):
    """First day of the month `months_back` months before today's month."""
    index = today.year * 12 + (today.month - 1) - months_back
    return datetime.date(index // 12, index % 12 + 1, 1)


class Command(BaseCommand):
    help = 'Create demo users and sample invoices for local development.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Delete existing demo users first.')
        parser.add_argument('--force', action='store_true', help='Allow running with DEBUG=False.')

    @transaction.atomic
    def handle(self, *args, reset=False, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError('Refusing to seed demo data with DEBUG=False (use --force to override).')

        if reset:
            User.objects.filter(username__in=DEMO_USERNAMES).delete()
        elif User.objects.filter(username__in=DEMO_USERNAMES).exists():
            self.stdout.write('Demo data already present; nothing to do (use --reset to recreate).')
            return

        password = os.getenv('DEMO_PASSWORD', DEFAULT_PASSWORD)
        rng = random.Random(42)  # fixed seed: the same data every time
        today = datetime.date.today()

        User.objects.create_superuser(
            'demo_admin', 'admin@demo.local', password, role='accountant',
            first_name='Demo', last_name='Admin',
        )
        accountant = User.objects.create_user(
            'demo_accountant', 'accountant@demo.local', password, role='accountant',
            first_name='Giulia', last_name='Bianchi', company_name='Bianchi Accounting',
        )
        client = User.objects.create_user(
            'demo_client', 'client@demo.local', password, role='client',
            first_name='Marco', last_name='Rossi', company_name='Rossi Design Studio',
        )
        client2 = User.objects.create_user(
            'demo_client2', 'client2@demo.local', password, role='client',
            first_name='Sara', last_name='Verdi', company_name='Verdi Bakery',
        )
        accountant.clients.add(client)

        count = 0
        # demo_client: 18 months. Revenue grows slowly; expenses are flat.
        for months_back in range(17, -1, -1):
            start = month_start(today, months_back)
            step = 17 - months_back
            for _ in range(2):
                amount = 1500 + 30 * step + rng.gauss(0, 150)
                count += self._invoice(client, 'revenue', amount, start, rng, customer_name='Studio customer')
            for _ in range(3):
                amount = 600 + rng.gauss(0, 80)
                count += self._invoice(client, 'expense', amount, start, rng, supplier_name='Office supplier')

        # Two deliberate outliers for the anomaly detector to find.
        count += self._invoice(client, 'expense', 7800, month_start(today, 4), rng,
                               supplier_name='Unusual equipment purchase')
        count += self._invoice(client, 'revenue', 14500, month_start(today, 9), rng,
                               customer_name='One-off large contract')

        # demo_client2: a short, smaller history.
        for months_back in range(5, -1, -1):
            start = month_start(today, months_back)
            count += self._invoice(client2, 'revenue', 900 + rng.gauss(0, 60), start, rng, customer_name='Cafe')
            count += self._invoice(client2, 'expense', 400 + rng.gauss(0, 40), start, rng, supplier_name='Flour Co')

        self.stdout.write(self.style.SUCCESS(
            f'Created 4 demo users and {count} invoices. Password for all demo users: {password}'
        ))
        self.stdout.write('Demo accounts are for local development only.')

    def _invoice(self, client, invoice_type, amount, month, rng, **names):
        day = min(rng.randint(1, 28), 28)
        date = month.replace(day=day)
        if date > datetime.date.today():
            date = datetime.date.today()
        amount = Decimal(str(round(max(amount, 1), 2)))
        invoice = Invoice(
            client=client, invoice_type=invoice_type, amount=amount, date=date,
            description=f'Demo {invoice_type}', status=rng.choice(['uploaded', 'reviewed', 'processed']),
            **names,
        )
        name = f'demo-{client.username}-{invoice_type}-{date.isoformat()}-{rng.randint(1000, 9999)}.pdf'
        invoice.file.save(name, ContentFile(placeholder_pdf(f'{invoice_type.title()} {amount} EUR, {date}')), save=False)
        invoice.save()
        return 1
