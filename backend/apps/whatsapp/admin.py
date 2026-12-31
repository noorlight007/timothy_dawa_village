from django.contrib import admin

from .models import ProcessedMessageId, WhatsAppMessage, WhatsAppTemplate, WhatsAppUser


@admin.register(WhatsAppUser)
class WhatsAppUserAdmin(admin.ModelAdmin):
    list_display = ("wp_name", "wp_number", "auto_bot_reply", "unread_message_count", "last_user_message_datetime")
    list_filter = ("auto_bot_reply",)
    search_fields = ("wp_name", "wp_number")


@admin.register(WhatsAppMessage)
class WhatsAppMessageAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "created_at")
    list_filter = ("role",)


@admin.register(ProcessedMessageId)
class ProcessedMessageIdAdmin(admin.ModelAdmin):
    list_display = ("msg_id", "created_at")


@admin.register(WhatsAppTemplate)
class WhatsAppTemplateAdmin(admin.ModelAdmin):
    list_display = ("template_name", "template_language", "created_at")
