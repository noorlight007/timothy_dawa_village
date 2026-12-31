from django.urls import path

from .views import (
    AdminSendWhatsAppView,
    AutoBotToggleView,
    DashboardReportExportCSVView,
    DashboardReportsView,
    DashboardStatsView,
    IncomingMessagesListView,
    LastMessageTimeframeView,
    MarkAllContactsReadView,
    MarkContactReadView,
    ResetContactConversationView,
    SendTemplateMessageView,
    TotalUnreadMessagesView,
    WebhookView,
    WhatsAppConfigView,
    WhatsAppContactListView,
    WhatsAppMessagesView,
    WhatsAppTemplateListCreateView,
)

whatsapp_urlpatterns = [
    path("config/", WhatsAppConfigView.as_view(), name="whatsapp-config"),
    path("webhook/", WebhookView.as_view(), name="whatsapp-webhook"),
    path("send/", AdminSendWhatsAppView.as_view(), name="whatsapp-send"),
    path("incoming-messages/", IncomingMessagesListView.as_view(), name="whatsapp-incoming-messages"),
    path("total-unread-messages/", TotalUnreadMessagesView.as_view(), name="whatsapp-total-unread"),
    path("unread-count/", TotalUnreadMessagesView.as_view(), name="whatsapp-unread-count"),
    path("contacts/", WhatsAppContactListView.as_view(), name="whatsapp-contacts"),
    path("contacts/mark-all-read/", MarkAllContactsReadView.as_view(), name="whatsapp-mark-all-read"),
    path("contacts/<str:wp_number>/mark-read/", MarkContactReadView.as_view(), name="whatsapp-mark-read"),
    path("contacts/<str:wp_number>/reset/", ResetContactConversationView.as_view(), name="whatsapp-contact-reset"),
    path("contacts/<str:wp_number>/auto-bot/", AutoBotToggleView.as_view(), name="whatsapp-auto-bot"),
    path(
        "contacts/<str:wp_number>/last-message-timeframe/",
        LastMessageTimeframeView.as_view(),
        name="whatsapp-last-message-timeframe",
    ),
    path("contacts/<str:wp_number>/messages/", WhatsAppMessagesView.as_view(), name="whatsapp-messages"),
    path("templates/", WhatsAppTemplateListCreateView.as_view(), name="whatsapp-templates"),
    path("templates/send/", SendTemplateMessageView.as_view(), name="whatsapp-templates-send"),
    path("send-template-message/", SendTemplateMessageView.as_view(), name="whatsapp-send-template-alias"),
]

dashboard_urlpatterns = [
    path("stats/", DashboardStatsView.as_view(), name="dashboard-stats"),
    path("reports/", DashboardReportsView.as_view(), name="dashboard-reports"),
    path("reports/export/", DashboardReportExportCSVView.as_view(), name="dashboard-reports-export"),
]
