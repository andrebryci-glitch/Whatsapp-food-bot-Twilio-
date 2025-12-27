from django.urls import path
from . import webhooks

urlpatterns = [
    path("webhook/", webhooks.whatsapp_webhook, name="whatsapp_webhook"),
]
