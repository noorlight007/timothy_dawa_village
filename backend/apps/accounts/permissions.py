from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    message = "Only the owner can perform this action."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "is_owner", False)
        )
