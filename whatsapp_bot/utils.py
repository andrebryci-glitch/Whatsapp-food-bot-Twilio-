# whatsapp_bot/utils.py
import json
import string
from django.utils import timezone

def get_or_create_customer(phone_number):
    """Gets or creates a Customer object from a WhatsApp number."""
    from core.models import Customer
    
    # Format: 'whatsapp:+2348012345678' -> '+2348012345678'
    formatted_number = phone_number.replace('whatsapp:', '')
    customer, created = Customer.objects.get_or_create(
        phone_number=formatted_number,
        defaults={'name': 'WhatsApp User', 'current_state': 'START'}
    )
    return customer

def add_to_temp_cart(customer, item_name, item_price, quantity=1, pack_label='A'):
    """Adds an item to the customer's temporary cart with pack support."""
    # Get or initialize temp_data
    temp_data = {}
    if customer.temp_data and customer.temp_data != 'null':
        try:
            temp_data = json.loads(customer.temp_data)
        except:
            temp_data = {}
    
    # Initialize packs structure if not exists
    if 'packs' not in temp_data:
        temp_data['packs'] = {}
    
    # Get cart for this pack
    cart = temp_data['packs'].get(pack_label, [])
    
    # Convert Decimal to float for JSON serialization
    price_float = float(item_price)
    
    # Check if item already exists in this pack
    item_found = False
    for entry in cart:
        if entry['item'] == item_name:
            entry['quantity'] += quantity
            entry['total_price'] = float(entry['quantity'] * price_float)
            item_found = True
            break
    
    if not item_found:
        cart.append({
            'item': item_name,
            'price': price_float,
            'quantity': quantity,
            'total_price': float(price_float * quantity),
            'pack': pack_label  # Track which pack this belongs to
        })
    
    # Update the pack
    temp_data['packs'][pack_label] = cart
    
    # Save back to customer
    customer.temp_data = json.dumps(temp_data)
    customer.save()
    
    return cart

def create_order_from_cart(customer, delivery_address, order_data=None):
    """Creates Order and OrderItem records from customer's temp_data packs."""
    from core.models import Order, OrderItem, MenuItem
    
    # Get pack data from temp_data
    if not customer.temp_data or customer.temp_data == 'null':
        return None
    
    try:
        temp_data = json.loads(customer.temp_data)
        packs = temp_data.get('packs', {})
    except:
        return None
    
    # Check if we have any items
    all_items = []
    for pack_name, cart_items in packs.items():
        if cart_items:
            all_items.extend(cart_items)
    
    if not all_items:
        return None
    
    # Calculate total
    total = sum(float(item['total_price']) for item in all_items)
    
    # Get delivery method and phone from order_data
    delivery_method = 'delivery'
    customer_phone = ''
    location = customer.selected_location or 'Unknown'  # ADD THIS

    if order_data:
        delivery_method = order_data.get('delivery_method', 'delivery')
        customer_phone = order_data.get('phone', '')
        # Include delivery address from order_data if provided
        if 'address' in order_data:
            delivery_address = order_data['address']
    
    # Create Order
    order = Order.objects.create(
        customer=customer,
        total_price=total,
        delivery_address=delivery_address,
        status='pending',
        delivery_method=delivery_method,
        customer_phone=customer_phone,
        location=location
    )
    
    # Add pack information to order notes
    pack_summary = []
    for pack_name, cart_items in packs.items():
        if cart_items:
            pack_total = sum(float(item['total_price']) for item in cart_items)
            pack_summary.append(f"Pack {pack_name}: ₦{pack_total:,}")
    
    if pack_summary:
        order.customer_notes = f"Packs: {' | '.join(pack_summary)}"
        order.save()
    
    # Create OrderItems
    for cart_item in all_items:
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
    
    # Send notification to admin
    send_order_notification_to_admin(order)
    return order

def send_order_notification_to_admin(order):
    """Send WhatsApp notification to all admins about new order"""
    from core.models import Customer
    
    # Get all admin phone numbers
    admins = Customer.objects.filter(is_admin=True)
    
    for admin in admins:
        # Format order details message
        order_items = "\n".join([
            f"  • {item.quantity}x {item.menu_item.name}" 
            for item in order.items.all()[:3]  # Show first 3 items
        ])
        
        message = f"""🆕 NEW ORDER
Order ID: {order.order_id}
{order.customer.phone_number}
₦{order.total_price:,}
Items:
{order_items}
Address: {order.delivery_address[:50]}...

To confirm payment, reply:
"confirmed {order.order_id}"
Or just "confirmed" to this message."""
        
        print(f"📤 Would notify admin {admin.phone_number}: {message[:100]}...")

def clear_temp_cart(customer):
    """Clears ALL temporary cart and state data."""
    customer.temp_cart = ''
    customer.temp_data = json.dumps({'current_pack': 'A', 'packs': {}})
    customer.current_state = 'START'
    customer.save()
    
def remove_from_temp_cart(customer, item_name, pack_label='A'):
    """Removes an item from a specific pack in customer's temp_data."""
    if not customer.temp_data or customer.temp_data == 'null':
        return []
    
    try:
        temp_data = json.loads(customer.temp_data)
        packs = temp_data.get('packs', {})
        
        if pack_label not in packs:
            return []
        
        # Remove item from the specified pack
        cart_items = packs[pack_label]
        new_cart = [item for item in cart_items if item['item'] != item_name]
        
        # Update the pack
        packs[pack_label] = new_cart
        temp_data['packs'] = packs
        
        # Save back to customer
        customer.temp_data = json.dumps(temp_data) if any(packs.values()) else ''
        customer.save()
        
        return new_cart
    except:
        return []

def remove_item_by_index(customer, remove_index, pack_label='A'):
    """Removes an item by its index in the pack."""
    if not customer.temp_data or customer.temp_data == 'null':
        return []
    
    try:
        temp_data = json.loads(customer.temp_data)
        packs = temp_data.get('packs', {})
        
        if pack_label not in packs:
            return []
        
        cart_items = packs[pack_label]
        
        if 0 <= remove_index < len(cart_items):
            removed_item = cart_items.pop(remove_index)
            
            # Update the pack
            packs[pack_label] = cart_items
            temp_data['packs'] = packs
            
            # If pack is empty, remove it
            if not cart_items:
                del packs[pack_label]
            
            # Save back to customer
            customer.temp_data = json.dumps(temp_data) if temp_data['packs'] else ''
            customer.save()
            
            return cart_items, removed_item
        else:
            return cart_items, None
    except:
        return [], None

def get_payment_instructions(order):
    """Returns formatted payment instructions for an order."""
    from core.models import PaymentAccount
    
    try:
        # Get active payment account
        account = PaymentAccount.objects.filter(is_active=True).first()
        
        if account:
            bank_details = {
                'bank_name': account.bank_name,
                'account_name': account.account_name, 
                'account_number': account.account_number
            }
        else:
            # Fallback if no account set
            bank_details = {
                'bank_name': 'Not Set',
                'account_name': 'Contact Admin',
                'account_number': '0000000000'
            }
    except:
        bank_details = {
            'bank_name': 'Error Loading',
            'account_name': 'Contact Support',
            'account_number': 'N/A'
        }
    
    # Get pack information from order notes
    pack_info = ""
    if order.customer_notes and "Packs:" in order.customer_notes:
        pack_info = f"\n{order.customer_notes}"
    
    instructions = [
        f"💰 **PAYMENT INSTRUCTIONS**",
        f"Order ID: `{order.order_id}`",
        f"Total Amount: ₦{order.total_price:,}",
        f"Delivery Method: {order.delivery_method.title()}{pack_info}",
        "",
        f"**Bank Transfer Details:**",
        f"Bank: {bank_details['bank_name']}",
        f"Account Name: {bank_details['account_name']}",
        f"Account Number: {bank_details['account_number']}",
        "",
        "After Payment:",
        "1. Send a screenshot of your transfer receipt",
        "2. Type 'paid Your Account name' (e.g., 'paid John Doe')",
        "",
        "Your order will be prepared once payment is verified."
    ]
    
    return "\n".join(instructions)

def get_cart_summary(customer, pack_label='A'):
    """Returns formatted summary of a specific pack."""
    if not customer.temp_data or customer.temp_data == 'null':
        return "", 0
    
    try:
        temp_data = json.loads(customer.temp_data)
        packs = temp_data.get('packs', {})
        
        if pack_label not in packs:
            return "", 0
        
        cart_items = packs[pack_label]
        
        if not cart_items:
            return "", 0
        
        summary_lines = []
        total = 0
        
        for i, item in enumerate(cart_items, 1):
            summary_lines.append(f"{i}. {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
            total += item['total_price']
        
        summary = "\n".join(summary_lines)
        return summary, total
    except:
        return "", 0

def get_all_packs_summary(customer):
    """Returns summary of all packs with grand total."""
    if not customer.temp_data or customer.temp_data == 'null':
        return "", 0
    
    try:
        temp_data = json.loads(customer.temp_data)
        packs = temp_data.get('packs', {})
        
        if not any(packs.values()):
            return "", 0
        
        summary_lines = []
        grand_total = 0
        
        for pack_label, cart_items in sorted(packs.items()):
            if cart_items:
                pack_total = sum(item['total_price'] for item in cart_items)
                grand_total += pack_total
                
                summary_lines.append(f"🥡 *Pack {pack_label}:*")
                for item in cart_items:
                    summary_lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                summary_lines.append(f"  *Pack Total: ₦{pack_total:,}*")
                summary_lines.append("")  # Empty line between packs
        
        summary = "\n".join(summary_lines)
        return summary, grand_total
    except:
        return "", 0