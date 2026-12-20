from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.shortcuts import get_object_or_404

from .permissions import IsSelfOrStaffForChanges
from .serializers import (
    UserSerializer, UserCreateSerializer,
    UserUpdateSerializer, PasswordChangeSerializer
)

User = get_user_model()

class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    permission_classes = [permissions.IsAuthenticated, IsSelfOrStaffForChanges]

    def get_permissions(self):
        # Registration (POST /api/users/) must be open to anonymous visitors;
        # every other action still requires a logged-in user.
        if self.action == 'create':
            return [permissions.AllowAny()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == 'create':
            return UserCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return UserUpdateSerializer
        return UserSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_accountant:
            # Accountants can see their own profile and their clients
            return User.objects.filter(
                Q(id=user.id) | Q(id__in=user.clients.all())
            ).order_by('id')  # stable order so pagination never repeats/skips rows
        else:
            # Clients can only see their own profile and their accountants
            return User.objects.filter(
                Q(id=user.id) | Q(id__in=user.accountants.all())
            ).order_by('id')  # stable order so pagination never repeats/skips rows

    @action(detail=False, methods=['get'])
    def me(self, request):
        serializer = self.get_serializer(request.user)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def change_password(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        if serializer.is_valid():
            user = request.user
            if not user.check_password(serializer.validated_data['old_password']):
                return Response(
                    {"old_password": ["Wrong password."]},
                    status=status.HTTP_400_BAD_REQUEST
                )
            user.set_password(serializer.validated_data['new_password'])
            user.save()
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'])
    def assign_client(self, request, pk=None):
        """Link client <pk> to the accountant given in the body. Staff only.

        Being assigned to a client grants read access to their invoices, so
        accountants cannot assign clients to themselves. The lookups below
        deliberately bypass get_queryset(): the old code used get_object(),
        whose queryset only contained clients that were *already* assigned,
        so a new client could never be found (always 404).
        """
        if not request.user.is_staff:
            return Response(
                {"detail": "Only administrators can assign clients to accountants."},
                status=status.HTTP_403_FORBIDDEN
            )

        client = get_object_or_404(User, pk=pk)
        if not client.is_client:
            return Response(
                {"detail": "Only users with the client role can be assigned."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            accountant_id = int(request.data.get('accountant'))
        except (TypeError, ValueError):
            accountant_id = None
        accountant = User.objects.filter(pk=accountant_id, role='accountant').first()
        if accountant is None:
            return Response(
                {"accountant": ["Provide the id of a user with the accountant role."]},
                status=status.HTTP_400_BAD_REQUEST
            )

        accountant.clients.add(client)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'])
    def remove_client(self, request, pk=None):
        if not request.user.is_accountant:
            return Response(
                {"detail": "Only accountants can remove clients."},
                status=status.HTTP_403_FORBIDDEN
            )
        
        client = self.get_object()
        request.user.clients.remove(client)
        return Response(status=status.HTTP_204_NO_CONTENT) 