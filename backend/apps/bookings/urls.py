from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import BookingNotificationViewSet, BookingViewSet

router = DefaultRouter()
router.register("notifications", BookingNotificationViewSet, basename="booking-notifications")
router.register("", BookingViewSet, basename="bookings")

urlpatterns = [
    path("", include(router.urls)),
]
