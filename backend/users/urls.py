from django.urls import path, include
from rest_framework.routers import SimpleRouter
from .views import UserViewSet

# config/urls.py already mounts this module at "api/users/", so the viewset is
# registered with an empty prefix. (Registering it as "users" produced
# /api/users/users/, which the frontend never called.)
router = SimpleRouter()
router.register(r'', UserViewSet, basename='user')

urlpatterns = [
    path('', include(router.urls)),
]
