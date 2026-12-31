from django.db import models


class WhatsAppUser(models.Model):
    wp_name = models.CharField(max_length=150, blank=True, default="")
    wp_number = models.CharField(max_length=50, unique=True)
    unread_message_count = models.PositiveIntegerField(default=0)
    auto_bot_reply = models.BooleanField(default=True)
    last_user_message_datetime = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "whatsapp_users"
        ordering = ["-last_user_message_datetime", "-created_at"]
        indexes = [
            models.Index(fields=["wp_name"], name="wa_users_name_idx"),
            models.Index(fields=["last_user_message_datetime"], name="wa_users_last_msg_idx"),
            models.Index(fields=["unread_message_count"], name="wa_users_unread_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.wp_name or 'Unknown'} ({self.wp_number})"


class WhatsAppMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        BOT = "bot", "Bot"
        ADMIN = "admin", "Admin"

    user = models.ForeignKey(WhatsAppUser, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "whatsapp_messages"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="wa_msg_user_created_idx"),
            models.Index(fields=["role", "-created_at"], name="wa_msg_role_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user.wp_number} [{self.role}]: {self.content[:40]}"


class ProcessedMessageId(models.Model):
    msg_id = models.CharField(max_length=255, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "whatsapp_processed_message_ids"

    def __str__(self) -> str:
        return self.msg_id


class WhatsAppTemplate(models.Model):
    template_name = models.CharField(max_length=150)
    template_language = models.CharField(max_length=32)
    template_parameters = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "whatsapp_templates"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["template_name", "template_language"],
                name="unique_wa_template_name_lang",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.template_name} ({self.template_language})"
