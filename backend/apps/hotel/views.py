from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import HotelProfile
from .serializers import HotelProfileSerializer


class HotelProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Hotel"], responses={200: HotelProfileSerializer})
    def get(self, request):
        profile = HotelProfile.get_solo()
        return Response(HotelProfileSerializer(profile).data)

    @extend_schema(
        tags=["Hotel"],
        request=HotelProfileSerializer,
        responses={200: HotelProfileSerializer},
    )
    def put(self, request):
        profile = HotelProfile.get_solo()
        serializer = HotelProfileSerializer(profile, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(
        tags=["Hotel"],
        request=HotelProfileSerializer,
        responses={200: HotelProfileSerializer},
    )
    def patch(self, request):
        profile = HotelProfile.get_solo()
        serializer = HotelProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
