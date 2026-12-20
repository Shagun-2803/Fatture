from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Count, Sum, Q
from django.utils import timezone
from datetime import timedelta
from core.anomaly import IQR_K, MIN_RELATIVE_SPREAD, MIN_SAMPLES, Z_THRESHOLD
from core.forecast import MIN_TRAIN

from .anomalies import find_anomalies
from .forecasting import build_forecasts
from .models import Invoice, InvoiceComment
from .serializers import (
    InvoiceSerializer, InvoiceCreateSerializer,
    InvoiceUpdateSerializer, InvoiceCommentSerializer,
    InvoiceCommentCreateSerializer
)

class InvoiceViewSet(viewsets.ModelViewSet):
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.is_accountant:
            # Accountants can see invoices of their clients
            return Invoice.objects.filter(client__in=user.clients.all())
        else:
            # Clients can only see their own invoices
            return Invoice.objects.filter(client=user)

    def get_serializer_class(self):
        if self.action == 'create':
            return InvoiceCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return InvoiceUpdateSerializer
        return InvoiceSerializer

    def perform_create(self, serializer):
        # Accountants upload on behalf of a client (validated by the
        # serializer to be one of theirs); clients always own their uploads.
        if self.request.user.is_accountant:
            serializer.save()
        else:
            serializer.save(client=self.request.user)

    def destroy(self, request, *args, **kwargs):
        # get_object() first, so an invoice you cannot see is still a 404.
        invoice = self.get_object()
        if invoice.client_id != request.user.pk:
            return Response(
                {"detail": "Only the client who owns an invoice can delete it."},
                status=status.HTTP_403_FORBIDDEN
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def add_comment(self, request, pk=None):
        invoice = self.get_object()
        serializer = InvoiceCommentCreateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(invoice=invoice, author=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'])
    def anomalies(self, request):
        """GET /api/invoices/anomalies/ - unusual invoice amounts per client.

        Optional filters: ?client=<id> (accountants), ?type=expense|revenue.
        Uses get_queryset(), so a user only ever sees anomalies among the
        invoices they are already allowed to see.
        """
        invoices = self.get_queryset()

        client = request.query_params.get('client')
        if client is not None:
            if not client.isdigit():
                return Response({"client": ["Must be a numeric user id."]}, status=status.HTTP_400_BAD_REQUEST)
            invoices = invoices.filter(client_id=int(client))

        invoice_type = request.query_params.get('type')
        if invoice_type is not None:
            if invoice_type not in dict(Invoice.INVOICE_TYPES):
                return Response({"type": ["Must be 'expense' or 'revenue'."]}, status=status.HTTP_400_BAD_REQUEST)
            invoices = invoices.filter(invoice_type=invoice_type)

        return Response({
            'method': {
                'robust_z_threshold': Z_THRESHOLD,
                'iqr_k': IQR_K,
                'min_samples': MIN_SAMPLES,
                'min_relative_spread': MIN_RELATIVE_SPREAD,
                'flag_if_score_at_least': 1.0,
            },
            **find_anomalies(invoices),
        })

    @action(detail=False, methods=['get'])
    def forecast(self, request):
        """GET /api/invoices/forecast/ - next months' revenue and expenses.

        One entry per visible client. Optional ?client=<id>, ?months=1..12
        (default 3). Uses get_queryset(), so scoping matches the invoice list.
        """
        invoices = self.get_queryset()

        client = request.query_params.get('client')
        if client is not None:
            if not client.isdigit():
                return Response({"client": ["Must be a numeric user id."]}, status=status.HTTP_400_BAD_REQUEST)
            invoices = invoices.filter(client_id=int(client))

        months = request.query_params.get('months', '3')
        if not months.isdigit() or not 1 <= int(months) <= 12:
            return Response({"months": ["Must be a whole number from 1 to 12."]}, status=status.HTTP_400_BAD_REQUEST)

        exclude = request.query_params.get('exclude_outliers', 'true').lower()
        if exclude not in ('true', 'false'):
            return Response({"exclude_outliers": ["Must be 'true' or 'false'."]}, status=status.HTTP_400_BAD_REQUEST)

        today = timezone.localdate()
        return Response({
            'as_of': today,
            'horizon_months': int(months),
            'exclude_outliers': exclude == 'true',
            'method': {
                'model': 'least-squares linear trend on monthly totals',
                'baseline': 'naive (next month = last complete month)',
                'interval': 'approximate 95% prediction interval',
                'backtest': f'rolling origin, first fit uses {MIN_TRAIN} months',
                'outliers': 'invoices with anomaly score >= 2 are excluded unless exclude_outliers=false',
            },
            'clients': build_forecasts(invoices, today, horizon=int(months), exclude_outliers=exclude == 'true'),
        })

    @action(detail=False, methods=['get'])
    def summary(self, request):
        user = request.user
        if user.is_accountant:
            invoices = Invoice.objects.filter(client__in=user.clients.all())
        else:
            invoices = Invoice.objects.filter(client=user)

        # Get date range from query params
        start_date = request.query_params.get('start_date')
        end_date = request.query_params.get('end_date')

        if start_date and end_date:
            invoices = invoices.filter(date__range=[start_date, end_date])
        else:
            # Default to last 30 days
            end_date = timezone.now().date()
            start_date = end_date - timedelta(days=30)
            invoices = invoices.filter(date__range=[start_date, end_date])

        # Calculate summaries
        expense_summary = invoices.filter(invoice_type='expense').aggregate(
            total=Sum('amount'),
            count=Count('id')
        )

        revenue_summary = invoices.filter(invoice_type='revenue').aggregate(
            total=Sum('amount'),
            count=Count('id')
        )

        return Response({
            'period': {
                'start_date': start_date,
                'end_date': end_date
            },
            'expenses': expense_summary,
            'revenue': revenue_summary
        })

class InvoiceCommentViewSet(viewsets.ReadOnlyModelViewSet):
    """List/read comments on invoices you can see.

    Read-only on purpose. Comments are created through the scoped
    POST /api/invoices/<id>/add_comment/ and are an append-only record of the
    client-accountant conversation. As a ModelViewSet, POST here crashed (no
    invoice field -> IntegrityError) and PATCH/DELETE let a client rewrite or
    remove the accountant's notes.
    """
    serializer_class = InvoiceCommentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return InvoiceComment.objects.filter(
            Q(invoice__client=self.request.user) |
            Q(invoice__client__in=self.request.user.clients.all())
        ).order_by('created_at')
