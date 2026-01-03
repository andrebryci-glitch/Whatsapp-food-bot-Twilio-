from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone

class Customer(models.Model):
    """WhatsApp customer/user"""
    phone_number = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100, blank=True, null=True)
    is_admin = models.BooleanField(default=False)
    temp_data = models.TextField(blank=True, null=True)
    
    # Conversation state
    current_state = models.CharField(max_length=50, default='START')
    temp_cart = models.JSONField(default=dict, blank=True)  # {'items': [{'id': 1, 'qty': 2}]}
    last_interaction = models.DateTimeField(auto_now=True)
    
    # Delivery info
    default_address = models.TextField(blank=True, null=True)

    selected_location = models.CharField(max_length=100, blank=True, null=True)
    location_options = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.phone_number} ({'Admin' if self.is_admin else 'Customer'})"


class MenuCategory(models.Model):
    """Food categories (Pizza, Burger, etc.)"""
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    display_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        verbose_name_plural = "Menu Categories"
        ordering = ['display_order', 'name']
    
    def __str__(self):
        return self.name


class MenuItem(models.Model):
    """Food items"""
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.ForeignKey(MenuCategory, on_delete=models.SET_NULL, null=True, related_name='items')
    is_available = models.BooleanField(default=True)
    image_url = models.URLField(blank=True, null=True)
    preparation_time = models.IntegerField(default=15)  # minutes
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['category__display_order', 'name']
    
    def __str__(self):
        return f"{self.name} - ${self.price}"


class Order(models.Model):
    """Customer order"""
    ORDER_STATUS = [
        ('pending', 'Pending Payment'),
        ('payment_claimed', 'Payment Claimed - Pending Verification'),
        ('paid', 'Paid'),
        ('preparing', 'Preparing'),
        ('out_for_delivery', 'Out for Delivery'),
        ('ready_for_pickup', 'Ready for Pickup'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]
    
    DELIVERY_METHODS = [
        ('delivery', 'Delivery'),
        ('pickup', 'Pickup'),
    ]
    
    location = models.CharField(max_length=100, blank=True, null=True)

    order_id = models.CharField(max_length=20, unique=True)  # ORD001, ORD002
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='orders')
    
    status = models.CharField(max_length=20, choices=ORDER_STATUS, default='pending')
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    delivery_address = models.TextField()
    delivery_method = models.CharField(max_length=20, choices=DELIVERY_METHODS, default='delivery')
    customer_phone = models.CharField(max_length=20, blank=True)
    customer_notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Order {self.order_id} - {self.customer.phone_number} - {self.get_status_display()}"
    
    def save(self, *args, **kwargs):
        if not self.order_id:
            # Generate order ID: ORD001, ORD002, etc.
            last_order = Order.objects.order_by('-id').first()
            if last_order:
                last_id = int(last_order.order_id[3:]) if last_order.order_id.startswith('ORD') else 0
            else:
                last_id = 0
            self.order_id = f"ORD{last_id + 1:03d}"
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    """Items in an order"""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    menu_item = models.ForeignKey(MenuItem, on_delete=models.CASCADE)
    quantity = models.IntegerField(default=1)
    price_at_time = models.DecimalField(max_digits=10, decimal_places=2)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.quantity}x {self.menu_item.name} in Order {self.order.order_id}"
    
    def save(self, *args, **kwargs):
        if not self.price_at_time:
            self.price_at_time = self.menu_item.price
        super().save(*args, **kwargs)


class Payment(models.Model):
    """Payment information"""
    PAYMENT_STATUS = [
        ('claimed', 'Payment Claimed'),
        ('verified', 'Verified'),
        ('rejected', 'Rejected'),
        ('disputed', 'Disputed'),
    ]
    
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='payment')
    
    claimed_at = models.DateTimeField(auto_now_add=True)
    claimed_payer_name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    
    verified_at = models.DateTimeField(null=True, blank=True)
    actual_payer_name = models.CharField(max_length=200, blank=True)
    verified_by = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_payments')
    verification_notes = models.TextField(blank=True)
    
    status = models.CharField(max_length=20, choices=PAYMENT_STATUS, default='claimed')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-claimed_at']
    
    def __str__(self):
        return f"Payment for {self.order.order_id} - {self.get_status_display()}"


class PaymentAccount(models.Model):
    """Bank account details for payments"""
    bank_name = models.CharField(max_length=100)
    account_name = models.CharField(max_length=100)
    account_number = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)
    instructions = models.TextField(blank=True, help_text="Special instructions for customers")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-is_active', 'bank_name']
    
    def __str__(self):
        return f"{self.bank_name} - {self.account_name}"


class AdminAction(models.Model):
    """Audit log for admin actions"""
    ACTION_TYPES = [
        ('added_menu', 'Added Menu Item'),
        ('updated_menu', 'Updated Menu Item'),
        ('removed_menu', 'Removed Menu Item'),
        ('confirmed_payment', 'Confirmed Payment'),
        ('rejected_payment', 'Rejected Payment'),
        ('updated_order_status', 'Updated Order Status'),
        ('updated_account', 'Updated Payment Account'),
    ]
    
    admin = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='actions')
    action_type = models.CharField(max_length=50, choices=ACTION_TYPES)
    details = models.JSONField(default=dict)
    target_order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True)
    target_menu_item = models.ForeignKey(MenuItem, on_delete=models.SET_NULL, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.admin.phone_number} - {self.get_action_type_display()} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"


class Notification(models.Model):
    """Message notifications sent/received"""
    NOTIFICATION_TYPES = [
        ('whatsapp', 'WhatsApp'),
        ('system', 'System'),
        ('alert', 'Alert'),
    ]
    
    recipient = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES, default='whatsapp')
    message = models.TextField()
    sent_at = models.DateTimeField(auto_now_add=True)
    is_sent = models.BooleanField(default=True)
    error_message = models.TextField(blank=True)
    
    class Meta:
        ordering = ['-sent_at']
    
    def __str__(self):
        return f"{self.notification_type} to {self.recipient.phone_number if self.recipient else 'All'}"