from rest_framework.permissions import BasePermission

OWNER_ONLY_ACTIONS = ('update', 'partial_update', 'destroy')


class IsSelfOrStaffForChanges(BasePermission):
    """Seeing a profile is not the same as owning it.

    get_queryset() decides who you can *see* (yourself plus linked
    clients/accountants). This object-level check additionally decides who you
    can *change or delete*: only yourself, unless you are staff.

    It only applies to the edit/delete actions, so custom detail actions such
    as remove_client (where the object is the client, not you) keep their own
    checks.
    """
    message = 'You can only change or delete your own account.'

    def has_object_permission(self, request, view, obj):
        if view.action not in OWNER_ONLY_ACTIONS:
            return True
        return obj.pk == request.user.pk or request.user.is_staff
