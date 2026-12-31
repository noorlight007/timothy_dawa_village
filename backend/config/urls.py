from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.accounts.urls import admin_urlpatterns, auth_urlpatterns
from apps.whatsapp.urls import dashboard_urlpatterns, whatsapp_urlpatterns
from apps.whatsapp.views import (
    SendTemplateMessageView,
    TotalUnreadMessagesView,
    WebhookView,
    privacy_page,
    terms_page,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    # OpenAPI / Swagger / ReDoc
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    # API v1
    path("api/v1/auth/", include(auth_urlpatterns)),
    path("api/v1/admins/", include(admin_urlpatterns)),
    path("api/v1/hotel/", include("apps.hotel.urls")),
    path("api/v1/rooms/", include("apps.rooms.urls")),
    path("api/v1/bookings/", include("apps.bookings.urls")),
    path("api/v1/whatsapp/", include(whatsapp_urlpatterns)),
    path("api/v1/dashboard/", include(dashboard_urlpatterns)),
    # Meta & main-branch compatible root routes
    path("webhook", WebhookView.as_view(), name="meta-webhook"),
    path("send_template_message", SendTemplateMessageView.as_view(), name="compat-send-template-message"),
    path("total_unread_messages", TotalUnreadMessagesView.as_view(), name="compat-total-unread-messages"),
    path("privacy", privacy_page, name="privacy"),
    path("terms", terms_page, name="terms"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
