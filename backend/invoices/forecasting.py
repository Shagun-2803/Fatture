"""Turn invoices into monthly totals and run core.forecast on them.

Monthly series rules
--------------------
* One series per client per invoice type, summing invoice amounts by the
  calendar month of the invoice date.
* The series starts at the client's first invoice month (either type, so
  revenue and expenses line up) and ends at the last *complete* month,
  i.e. the month before `today`. The current month is excluded because a
  half-finished month would look like a sudden drop and drag the trend down.
* Months with no invoices count as 0: no invoices means no money that month.
* One-off invoices are excluded (exclude_outliers=True): invoices that the
  Task 3 anomaly detector rates "strong" (score >= STRONG_OUTLIER_SCORE).
  Least squares squares every error, so one 14,500 invoice in a ~3,700/month
  series would tilt the line and blow up the uncertainty band, and a one-off
  is by definition not expected to repeat. Borderline anomalies (score 1-2)
  stay in: removing ordinary invoices would bias the totals down. Excluded
  invoices are listed in the response so nothing disappears silently.
"""
import datetime
from collections import defaultdict

from django.db.models import Sum
from django.db.models.functions import TruncMonth

from core.forecast import forecast_series

from .anomalies import find_anomalies

STRONG_OUTLIER_SCORE = 2.0


def month_index(d):
    return d.year * 12 + d.month - 1


def month_label(index):
    return f'{index // 12:04d}-{index % 12 + 1:02d}'


def _client_name(row):
    full = f"{row['client__first_name']} {row['client__last_name']}".strip()
    return row['client__company_name'] or full or row['client__username']


def _r(x, digits=2):
    return None if x is None else round(x, digits)


def build_forecasts(invoices, today, horizon=3, exclude_outliers=True):
    """invoices: a queryset ALREADY limited to what the user may see."""
    excluded = []
    if exclude_outliers:
        excluded = [a for a in find_anomalies(invoices)['anomalies'] if a['score'] >= STRONG_OUTLIER_SCORE]
        invoices = invoices.exclude(pk__in=[a['invoice_id'] for a in excluded])

    last_complete = month_index(today) - 1
    cutoff = datetime.date(today.year, today.month, 1)   # exclude current month and later

    rows = (
        invoices.filter(date__lt=cutoff)
        .annotate(month=TruncMonth('date'))
        .values('client_id', 'client__username', 'client__company_name',
                'client__first_name', 'client__last_name', 'invoice_type', 'month')
        .annotate(total=Sum('amount'))
        .order_by('client_id', 'month')
    )

    totals = defaultdict(lambda: defaultdict(dict))   # client -> type -> month_index -> total
    names, first_month = {}, {}
    for row in rows:
        cid, m = row['client_id'], month_index(row['month'])
        totals[cid][row['invoice_type']][m] = float(row['total'])
        names[cid] = _client_name(row)
        first_month[cid] = min(first_month.get(cid, m), m)

    clients = []
    for cid in sorted(totals):
        months = list(range(first_month[cid], last_complete + 1))
        future = [month_label(last_complete + h) for h in range(1, horizon + 1)]
        series = {}
        for invoice_type in ('revenue', 'expense'):
            values = [totals[cid][invoice_type].get(m, 0.0) for m in months]
            result = forecast_series(values, horizon=horizon)
            series[invoice_type] = {
                'status': result.status,
                'n_months': result.n,
                'history': [{'month': month_label(m), 'total': _r(v)} for m, v in zip(months, values)],
                'forecast': [
                    {'month': label, 'value': _r(p['value']), 'lower': _r(p['lower']), 'upper': _r(p['upper'])}
                    for label, p in zip(future, result.forecast)
                ],
                'naive_forecast': [_r(v) for v in result.naive],
                'slope_per_month': _r(result.slope),
                'intercept': _r(result.intercept),
                'residual_std': _r(result.residual_std),
                'backtest': {k: (_r(v, 3) if isinstance(v, float) else v) for k, v in result.backtest.items()},
            }

        net = []
        if series['revenue']['status'] == series['expense']['status'] == 'ok':
            net = [
                {'month': r['month'], 'value': _r(r['value'] - e['value'])}
                for r, e in zip(series['revenue']['forecast'], series['expense']['forecast'])
            ]

        clients.append({
            'client': cid,
            'client_name': names[cid],
            'last_complete_month': month_label(last_complete),
            'series': series,
            'net_forecast': net,
            'excluded_outliers': [
                {k: a[k] for k in ('invoice_id', 'invoice_type', 'date', 'amount', 'score', 'counterparty')}
                for a in excluded if a['client'] == cid
            ],
        })
    return clients
