from django.urls import path

from .views import HotelProfileView

urlpatterns = [
    path("", HotelProfileView.as_view(), name="hotel-profile"),
]
