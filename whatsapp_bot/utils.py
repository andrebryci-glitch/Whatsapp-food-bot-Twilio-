# whatsapp_bot/utils.py
import json
import string
from django.utils import timezone

# REMOVE this line from the top:
# from core.models import Customer

def get_or_create_customer(phone_number):
    """Gets or creates a Customer object from a WhatsApp number."""
    # IMPORT HERE, inside the function
    from core.models import Customer
    
    # Format: 'whatsapp:+2348012345678' -> '+2348012345678'
    formatted_number = phone_number.replace('whatsapp:', '')
    customer, created = Customer.objects.get_or_create(
        phone_number=formatted_number,
        defaults={'name': 'WhatsApp User', 'current_state': 'START'}
    )
    return customer

def add_to_temp_cart(customer, item_name, item_price, quantity=1):
    """Adds an item to the customer's temporary cart (JSON)."""
    if customer.temp_cart:
        try:
            cart = json.loads(customer.temp_cart)
        except:
            cart = []
    else:
        cart = []
    
    # Convert Decimal to float for JSON serialization
    price_float = float(item_price)
    
    # Check if item already exists
    for entry in cart:
        if entry['item'] == item_name:
            entry['quantity'] += quantity
            entry['total_price'] = float(entry['quantity'] * price_float)  # Convert to float
            break
    else:
        cart.append({
            'item': item_name,
            'price': price_float,  # Store as float
            'quantity': quantity,
            'total_price': float(price_float * quantity)  # Store as float
        })
    
    customer.temp_cart = json.dumps(cart)
    customer.save()
    return cart

def create_order_from_cart(customer, delivery_address):
    """Creates Order and OrderItem records from customer's temp_cart."""
    from core.models import Order, OrderItem, MenuItem
    
    # Parse cart from JSON
    cart_items = json.loads(customer.temp_cart) if customer.temp_cart else []
    if not cart_items:
        return None
    
    # Calculate total
    total = sum(float(item['total_price']) for item in cart_items)
    
    # Create Order (using YOUR Order model - it auto-generates order_id)
    order = Order.objects.create(
        customer=customer,
        total_price=total,
        delivery_address=delivery_address,
        status='pending'  # This matches your ORDER_STATUS choices
    )
    
    # Create OrderItems
    for cart_item in cart_items:
        try:
            menu_item = MenuItem.objects.get(name=cart_item['item'])
        except MenuItem.DoesNotExist:
            # Create a temporary menu item if it doesn't exist
            menu_item, created = MenuItem.objects.get_or_create(
                name=cart_item['item'],
                defaults={'price': cart_item['price'], 'category_id': 1}
            )
        
        OrderItem.objects.create(
            order=order,
            menu_item=menu_item,
            quantity=cart_item['quantity'],
            price_at_time=cart_item['price']
        )
    
    # Clear customer's cart and state
    clear_temp_cart(customer)
    
    return order

def clear_temp_cart(customer):
    """Clears the temporary cart and state."""
    customer.temp_cart = ''
    customer.current_state = 'START'
    customer.save()

# whatsapp_bot/utils.py - ADD THIS AFTER clear_temp_cart function

def remove_from_temp_cart(customer, item_name):
    """Removes an item from the customer's temporary cart."""
    if not customer.temp_cart:
        return []
    
    cart = json.loads(customer.temp_cart)
    
    # Find and remove the item
    new_cart = [item for item in cart if item['item'] != item_name]
    
    customer.temp_cart = json.dumps(new_cart) if new_cart else ''
    customer.save()
    return new_cart

def get_payment_instructions(order):
    """Returns formatted payment instructions for an order."""
    # TODO: Replace with actual PaymentAccount from database
    bank_details = {
        'bank_name': 'Your Bank Name',
        'account_name': 'Food Bot Inc.',
        'account_number': '1234567890'
    }
    
    instructions = [
        f"💰 **PAYMENT INSTRUCTIONS**",
        f"Order ID: `{order.order_id}`",
        f"Total Amount: ₦{order.total_price:,}",
        "",
        f"**Bank Transfer Details:**",
        f"Bank: {bank_details['bank_name']}",
        f"Account Name: {bank_details['account_name']}",
        f"Account Number: {bank_details['account_number']}",
        "",
        "**After Payment:**",
        "1. Send a screenshot of your transfer receipt",
        "2. Type 'paid YOUR_NAME' (e.g., 'paid John Doe')",
        "",
        "Your order will be prepared once payment is verified."
    ]
    
    return "\n".join(instructions)