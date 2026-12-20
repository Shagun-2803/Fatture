from django.urls import path, include
from rest_framework.routers import SimpleRouter
from .views import InvoiceViewSet, InvoiceCommentViewSet

# Mounted at "api/invoices/" by config/urls.py.
# "comments" is registered first so /api/invoices/comments/ is matched before
# the invoice detail route /api/invoices/<pk>/.
router = SimpleRouter()
router.register(r'comments', InvoiceCommentViewSet, basename='comment')
router.register(r'', InvoiceViewSet, basename='invoice')

urlpatterns = [
    path('', include(router.urls)),
]
