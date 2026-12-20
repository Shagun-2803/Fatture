"""Glue between the Invoice table and the pure scoring code in core/anomaly.py.

Groups invoices by (client, invoice_type), because expenses and revenue
have different typical sizes and every client's business is different: a
5,000 EUR invoice can be routine for one client and extraordinary for
another.
"""
from collections import defaultdict

from core.anomaly import score_amounts


def _client_name(row):
    full = f"{row['client__first_name']} {row['client__last_name']}".strip()
    return row['client__company_name'] or full or row['client__username']


def _r(x, digits=2):
    return None if x is None else round(x, digits)


def find_anomalies(invoices):
    """invoices: an Invoice queryset that is ALREADY limited to what the
    requesting user may see (InvoiceViewSet.get_queryset)."""
    rows = invoices.order_by('client_id', 'invoice_type', 'date', 'id').values(
        'id', 'client_id', 'client__username', 'client__company_name',
        'client__first_name', 'client__last_name', 'invoice_type', 'amount',
        'date', 'description', 'supplier_name', 'customer_name',
    )

    grouped = defaultdict(list)
    for row in rows:
        grouped[(row['client_id'], row['invoice_type'])].append(row)

    groups, anomalies = [], []
    for (client_id, invoice_type), members in grouped.items():
        result = score_amounts([m['amount'] for m in members])
        groups.append({
            'client': client_id,
            'client_name': _client_name(members[0]),
            'invoice_type': invoice_type,
            'n': result.n,
            'status': result.status,
            'median': _r(result.median),
            'mad': _r(result.mad),
            'sigma': _r(result.sigma),
            'scale_method': result.scale_method,
            'q1': _r(result.q1),
            'q3': _r(result.q3),
            'flagged': len(result.flagged),
        })
        for point in result.flagged:
            row = members[point.index]
            anomalies.append({
                'invoice_id': row['id'],
                'client': client_id,
                'client_name': _client_name(row),
                'invoice_type': invoice_type,
                'date': row['date'],
                'amount': row['amount'],
                'counterparty': row['supplier_name'] or row['customer_name'] or '',
                'description': row['description'],
                'score': _r(point.score, 3),
                'robust_z': _r(point.robust_z, 3),
                'iqr_distance': _r(point.iqr_distance, 3),
                'direction': point.direction,
                'flagged_by': point.flagged_by,
                'group_median': _r(result.median),
            })

    anomalies.sort(key=lambda a: a['score'], reverse=True)
    return {'groups': groups, 'anomalies': anomalies}
