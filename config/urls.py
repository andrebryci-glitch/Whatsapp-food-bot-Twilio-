from django.contrib import admin
from django.urls import path
from core.views import home
from whatsapp_bot.webhooks import twilio_webhook
from whatsapp_bot.meta_webhook import meta_webhook  # ← ADD THIS IMPORT

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    path('whatsapp/webhook/', twilio_webhook, name='twilio_webhook'),
    path('meta/webhook/', meta_webhook, name='meta_webhook'),  # ← ADD THIS LINE
    # path("dashboard/", include("dashboard.urls")),
    # path("api/", include("orders.urls")),
]