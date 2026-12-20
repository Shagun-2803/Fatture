from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view, inline_serializer,
)
from rest_framework import serializers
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

CLIENT_PARAM = OpenApiParameter(
    'client', int, description='Only this client (must be one you can see).')
BAD_PARAM = OpenApiResponse(description='Invalid query parameter; the body names the field.')
ID_PARAM = OpenApiParameter('id', int, OpenApiParameter.PATH)

_period_totals = inline_serializer('PeriodTotals', {
    'total': serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True),
    'count': serializers.IntegerField(),
})


@extend_schema_view(
    retrieve=extend_schema(parameters=[ID_PARAM]),
    update=extend_schema(parameters=[ID_PARAM]),
    partial_update=extend_schema(parameters=[ID_PARAM]),
    destroy=extend_schema(parameters=[ID_PARAM], description=(
        'Only the client who owns the invoice may delete it (accountants get 403).')),
)
class InvoiceViewSet(viewsets.ModelViewSet):
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):   # schema generation, no real user
            return Invoice.objects.none()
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

    @extend_schema(parameters=[ID_PARAM], request=InvoiceCommentCreateSerializer,
                   responses={201: InvoiceCommentCreateSerializer, 400: BAD_PARAM, 404: None})
    @action(detail=True, methods=['post'])
    def add_comment(self, request, pk=None):
        invoice = self.get_object()
        serializer = InvoiceCommentCreateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(invoice=invoice, author=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        summary='Unusual invoice amounts (robust z-score + IQR)',
        description=(
            'Scores every invoice against the other invoices of the same client and type. '
            'Groups with fewer than 8 invoices are reported as insufficient_data. '
            'Maths and response fields: docs/anomaly-detection.md.'),
        parameters=[CLIENT_PARAM, OpenApiParameter('type', str, enum=['expense', 'revenue'])],
        responses={200: OpenApiResponse(OpenApiTypes.OBJECT, description=(
            '{method: {thresholds}, groups: [{client, invoice_type, status, n, median, ...}], '
            'anomalies: [{invoice_id, amount, score, robust_z, iqr_distance, direction, flagged_by, ...}] '
            '(highest score first)}')), 400: BAD_PARAM},
    )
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

    @extend_schema(
        summary='Monthly revenue / expense forecast with backtest',
        description=(
            'Least-squares trend on complete monthly totals, ~95% prediction interval, '
            'naive baseline and rolling-origin backtest (MAE/RMSE/skill). '
            'Maths and response fields: docs/cash-flow-forecast.md.'),
        parameters=[
            CLIENT_PARAM,
            OpenApiParameter('months', int, description='Forecast horizon, 1-12 (default 3).'),
            OpenApiParameter('exclude_outliers', bool, description=(
                'Leave strong anomalies (score >= 2) out of the fit (default true).')),
        ],
        responses={200: OpenApiResponse(OpenApiTypes.OBJECT, description=(
            '{as_of, horizon_months, exclude_outliers, method, clients: [{client, client_name, '
            'last_complete_month, series: {revenue|expense: {status, history, forecast: '
            '[{month, value, lower, upper}], naive_forecast, slope_per_month, backtest}}, '
            'net_forecast, excluded_outliers}]}')), 400: BAD_PARAM},
    )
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

    @extend_schema(
        summary='Expense and revenue totals for a period (default: last 30 days)',
        parameters=[OpenApiParameter('start_date', OpenApiTypes.DATE),
                    OpenApiParameter('end_date', OpenApiTypes.DATE)],
        responses=inline_serializer('InvoiceSummary', {
            'period': inline_serializer('SummaryPeriod', {
                'start_date': serializers.DateField(), 'end_date': serializers.DateField()}),
            'expenses': _period_totals,
            'revenue': _period_totals,
        }),
    )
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

@extend_schema_view(retrieve=extend_schema(parameters=[ID_PARAM]))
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
        if getattr(self, 'swagger_fake_view', False):
            return InvoiceComment.objects.none()
        return InvoiceComment.objects.filter(
            Q(invoice__client=self.request.user) |
            Q(invoice__client__in=self.request.user.clients.all())
        ).order_by('created_at')
