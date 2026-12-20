from rest_framework import serializers
from .models import Invoice, InvoiceComment
from users.models import User
from users.serializers import UserSerializer

class InvoiceCommentSerializer(serializers.ModelSerializer):
    author = UserSerializer(read_only=True)

    class Meta:
        model = InvoiceComment
        fields = ('id', 'author', 'content', 'created_at')
        read_only_fields = ('id', 'author', 'created_at')

class InvoiceSerializer(serializers.ModelSerializer):
    client = UserSerializer(read_only=True)
    comments = InvoiceCommentSerializer(many=True, read_only=True)
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = ('id', 'client', 'invoice_type', 'file', 'file_url', 'amount', 
                 'date', 'description', 'status', 'supplier_name', 'customer_name',
                 'created_at', 'updated_at', 'comments')
        read_only_fields = ('id', 'client', 'created_at', 'updated_at')

    def get_file_url(self, obj) -> str | None:
        request = self.context.get('request')
        if obj.file and hasattr(obj.file, 'url'):
            return request.build_absolute_uri(obj.file.url)
        return None

    def validate(self, data):
        validate_counterparty(data)
        return data


def validate_counterparty(data):
    """An expense needs a supplier, a revenue invoice needs a customer.

    Shared by both serializers. It used to live only in
    InvoiceSerializer.validate, but creation goes through
    InvoiceCreateSerializer, so the rule never actually ran.
    """
    if data.get('invoice_type') == 'expense' and not data.get('supplier_name'):
        raise serializers.ValidationError({"supplier_name": "Supplier name is required for expense invoices."})
    if data.get('invoice_type') == 'revenue' and not data.get('customer_name'):
        raise serializers.ValidationError({"customer_name": "Customer name is required for revenue invoices."})


class InvoiceCreateSerializer(serializers.ModelSerializer):
    # Only used when an accountant uploads on behalf of a client. The set of
    # valid ids is narrowed in __init__ to that accountant's own clients, so an
    # unassigned client id fails validation like any unknown id would.
    client = serializers.PrimaryKeyRelatedField(queryset=User.objects.none(), required=False)

    class Meta:
        model = Invoice
        fields = ('id', 'client', 'invoice_type', 'file', 'amount', 'date', 'description',
                 'supplier_name', 'customer_name')
        read_only_fields = ('id',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and user.is_accountant:
            self.fields['client'].queryset = user.clients.all()
        else:
            # A client's invoice is always their own: ignore any `client` sent.
            self.fields.pop('client')

    def validate(self, attrs):
        if 'client' in self.fields and not attrs.get('client'):
            raise serializers.ValidationError(
                {'client': 'Accountants must choose which of their clients this invoice belongs to.'}
            )
        validate_counterparty(attrs)
        return attrs

class InvoiceUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = ('status', 'description')

    def validate_status(self, value):
        # The status records the accountant's work (reviewed / processed), so
        # only accountants may change it. Re-sending the current value is
        # allowed because edit forms post the whole object back.
        user = self.context['request'].user
        if self.instance is not None and value != self.instance.status and not user.is_accountant:
            raise serializers.ValidationError('Only accountants can change the status of an invoice.')
        return value

class InvoiceCommentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceComment
        fields = ('content',) 