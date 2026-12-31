from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import AdminUser
from .permissions import IsOwner
from .serializers import (
    AdminUserSerializer,
    CreateAdminSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    LogoutSerializer,
    MessageResponseSerializer,
    UpdateMeSerializer,
)


@extend_schema(tags=["Auth"], responses={200: LoginResponseSerializer})
class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer


@extend_schema(tags=["Auth"])
class RefreshView(TokenRefreshView):
    permission_classes = [AllowAny]


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Auth"],
        request=LogoutSerializer,
        responses={200: MessageResponseSerializer},
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"detail": "Logged out successfully."}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Auth"], responses={200: AdminUserSerializer})
    def get(self, request):
        return Response(AdminUserSerializer(request.user).data)

    @extend_schema(
        tags=["Auth"],
        request=UpdateMeSerializer,
        responses={200: AdminUserSerializer},
    )
    def patch(self, request):
        serializer = UpdateMeSerializer(
            instance=request.user,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(AdminUserSerializer(user).data)


@extend_schema(tags=["Admins"])
class AdminUserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """
    Manage Owner & Admin accounts.
    - Both Owner and Admins can list, inspect, and add new Admins.
    - No PUT/PATCH is exposed: nobody (not even the Owner) can edit another admin.
      Users edit their own name/email/password via PATCH /api/v1/auth/me/.
    - Only the Owner can delete Admin accounts; the Owner account itself cannot be deleted.
    """

    queryset = AdminUser.objects.all()
    search_fields = ["name", "email"]
    ordering_fields = ["created_at", "name", "email"]
    ordering = ["-role", "created_at"]

    def get_serializer_class(self):
        if self.action == "create":
            return CreateAdminSerializer
        return AdminUserSerializer

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAuthenticated(), IsOwner()]
        return [IsAuthenticated()]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.is_owner:
            return Response(
                {"detail": "The owner account cannot be deleted."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)
