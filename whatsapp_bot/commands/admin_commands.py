from core.models import MenuItem, Order, PaymentAccount
# whatsapp_bot/commands/admin_commands.py - ADD THESE IMPORTS
from core.models import MenuItem, Order, PaymentAccount, AdminAction
import json

def handle_admin_command(admin, message):
    """Handle admin commands"""
    parts = message.split()
    command = parts[0].lower()
    
    if command == '/menu':
        return get_admin_menu()
    
    elif command == '/add' and len(parts) >= 3:
        return add_menu_item(parts, admin)
    
    elif command == '/remove' and len(parts) >= 2:
        return remove_menu_item(parts[1])
    
    elif command == '/vieworders':
        return view_orders()
    
    elif command == '/help':
        return get_admin_help()
    
    elif command == '/confirmpayment' and len(parts) >= 2:
        return confirm_payment(parts[1], admin)
    
    elif command == '/status' and len(parts) >= 3:
        order_id = parts[1]
        new_status = ' '.join(parts[2:])  # Status might have spaces like "out_for_delivery"
        return update_order_status(order_id, new_status, admin)
    

    
    else:
        return f"Unknown command. Type /help for available commands."

def get_admin_menu():
    """Show current menu to admin"""
    items = MenuItem.objects.all()
    
    if not items:
        return "No menu items yet. Use /addmenu [name] [price]"
    
    menu_text = "📋 **Current Menu:**\n\n"
    for item in items:
        status = "✅" if item.is_available else "❌"
        menu_text += f"{status} {item.name} - ₦{item.price:,} (ID: {item.id})\n"
    
    return menu_text

def add_menu_item(parts, admin):
    """Add new menu item - supports multiple items"""
    try:
        # If only 3 parts, use old logic (single item)
        if len(parts) == 3:
            # Format: /add Pizza 1500
            name = parts[1]
            price = float(parts[2])
            
            item = MenuItem.objects.create(
                name=name,
                price=price,
                is_available=True
            )
            
            return f"✅ Added: {item.name} - ₦{price:,} (ID: {item.id})"
        
        # Multiple items: /add Pizza 2500 Burger 1800 Fries 800
        elif len(parts) >= 3 and len(parts) % 2 == 1:  # Odd number (command + pairs)
            results = []
            
            # Process in pairs starting from index 1
            for i in range(1, len(parts), 2):
                if i + 1 >= len(parts):
                    break
                    
                item_name = parts[i]
                price_str = parts[i + 1]
                
                try:
                    price = float(price_str)
                    
                    item, created = MenuItem.objects.get_or_create(
                        name=item_name,
                        defaults={'price': price, 'is_available': True}
                    )
                    
                    if not created:
                        item.price = price
                        item.save()
                    
                    action = "Added" if created else "Updated"
                    results.append(f"✅ {action}: {item_name} - ₦{price:,}")
                    
                except ValueError:
                    # If price not a number, combine with previous name
                    if i > 1:
                        # This is part of previous item name (e.g., "Yam & Sauce")
                        parts[i-1] = parts[i-1] + " " + parts[i]
                        # Skip processing this as separate
                        continue
                    else:
                        results.append(f"❌ '{price_str}' is not a valid price")
            
            if not results:
                return "❌ No items added. Format: /add Name Price [Name Price ...]"
            
            return "\n".join(results)
        
        else:
            return "❌ Format: /add Name Price\nOr: /add Name1 Price1 Name2 Price2 ..."
    
    except ValueError:
        return "❌ Error: Price must be a number."
    except Exception as e:
        return f"❌ Error: {str(e)}"
    
def remove_menu_item(item_id):
    """Remove menu item by ID"""
    try:
        item = MenuItem.objects.get(id=item_id)
        item_name = item.name
        item.delete()
        return f"✅ Removed: {item_name}"
    
    except MenuItem.DoesNotExist:
        return f"❌ Item with ID {item_id} not found"
    except ValueError:
        return "❌ Error: ID must be a number"

def view_orders():
    """View recent orders"""
    orders = Order.objects.all().order_by('-created_at')[:10]
    
    if not orders:
        return "No orders yet."
    
    orders_text = "📦 **Recent Orders:**\n\n"
    for order in orders:
        status_emoji = {
            'pending': '⏳',
            'paid': '✅',
            'preparing': '👨‍🍳',
            'out_for_delivery': '🚚',
            'delivered': '🎉'
        }.get(order.status, '📝')
        
        orders_text += f"{status_emoji} Order {order.order_id} - ${order.total_price} - {order.get_status_display()}\n"
    
    return orders_text

# ADD THESE NEW FUNCTIONS TO YOUR EXISTING admin_commands.py

def confirm_payment(order_id, admin):
    """Confirm payment for an order"""
    try:
        order = Order.objects.get(order_id=order_id)
        
        # Allow confirmation from any status except delivered/cancelled
        if order.status in ['delivered', 'cancelled']:
            return f"❌ Order is already '{order.status}'."
        
        order.status = 'paid'
        order.save()
        
        # Log action
        AdminAction.objects.create(
            admin=admin,
            action_type='confirmed_payment',  # ✅ CORRECT FIELD NAME
            details={'order_id': order_id},  # ✅ CORRECT (dict, not json.dumps)
            target_order=order
        )
        
        # Notify customer (simulated for now)
        print(f"📤 Would notify customer {order.customer.phone_number}: Payment confirmed. Order is processing.")
        
        return f"✅ Payment confirmed for order {order_id}. Customer notified."
    
    except Order.DoesNotExist:
        return f"❌ Order {order_id} not found."

def update_order_status(order_id, new_status, admin):
    """Update order status"""
    try:
        order = Order.objects.get(order_id=order_id)
        
        # Valid statuses from your Order model
        valid_statuses = ['pending', 'payment_claimed', 'paid', 'preparing', 
                         'out_for_delivery', 'delivered', 'cancelled']
        
        if new_status not in valid_statuses:
            return f"❌ Invalid status. Use: {', '.join(valid_statuses)}"
        
        # Allow any status transition except to delivered/cancelled from those states
        if order.status in ['delivered', 'cancelled'] and new_status not in ['delivered', 'cancelled']:
            return f"❌ Cannot change '{order.status}' order."
        
        old_status = order.status
        order.status = new_status
        order.save()
        
        # Log the action
        AdminAction.objects.create(
            admin=admin,
            action_type=f"Updated order {order_id} from {old_status} to {new_status}",
            details=json.dumps({'order_id': order_id, 'old_status': old_status, 'new_status': new_status})
        )
        
        return f"✅ Order {order_id} updated: {old_status} → {new_status}"
    
    except Order.DoesNotExist:
        return f"❌ Order {order_id} not found."

def set_payment_account(bank_name, account_name, account_number, admin):
    """Set payment account details"""
    try:
        # Get or create payment account
        from core.models import PaymentAccount
        account, created = PaymentAccount.objects.get_or_create(
            defaults={
                'bank_name': bank_name,
                'account_name': account_name,
                'account_number': account_number,
                'is_active': True
            }
        )
        
        if not created:
            account.bank_name = bank_name
            account.account_name = account_name
            account.account_number = account_number
            account.save()
        
        # Log the action - FIXED THESE TWO LINES
        AdminAction.objects.create(
            admin=admin,
            action_type='updated_account',  # FIXED: use choice value
            details={'bank': bank_name, 'account_name': account_name}  # FIXED: dict not json.dumps
        )
        
        action = "Created" if created else "Updated"
        return f"✅ {action} payment account:\nBank: {bank_name}\nName: {account_name}\nNumber: {account_number}"
    
    except Exception as e:
        return f"❌ Error: {str(e)}"

# Also update your get_admin_help function to include new commands:
def get_admin_help():
    return """🛠️ **Admin Commands:**

• `/menu` - View current menu
• `/add [name] [price]` - Add menu item
• `/remove [id]` - Remove menu item
• `/vieworders` - View recent orders
• `/confirmpayment [order_id]` - Confirm payment
• `/status [order_id] [status]` - Update order status
• `/setaccount [bank] [name] [number]` - Set payment account
• `/help` - Show this help

**Status options:** pending, payment_claimed, paid, preparing, out_for_delivery, delivered, cancelled
"""