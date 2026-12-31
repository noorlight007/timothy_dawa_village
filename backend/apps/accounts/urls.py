from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AdminUserViewSet, LoginView, LogoutView, MeView, RefreshView

router = DefaultRouter()
router.register("", AdminUserViewSet, basename="admins")

auth_urlpatterns = [
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
]

admin_urlpatterns = [
    path("", include(router.urls)),
]
