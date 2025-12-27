from django.contrib import admin
from .models import Customer, MenuCategory, MenuItem, Order, Payment, PaymentAccount

# Register all models simply
admin.site.register(Customer)
admin.site.register(MenuCategory)
admin.site.register(MenuItem)
admin.site.register(Order)
admin.site.register(Payment)
admin.site.register(PaymentAccount)

# We'll add OrderItem, AdminAction, Notification later if needed
