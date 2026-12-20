from django.contrib import admin

from .models import Invoice, InvoiceComment


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('id', 'client', 'invoice_type', 'amount', 'date', 'status')
    list_filter = ('invoice_type', 'status')


admin.site.register(InvoiceComment)
