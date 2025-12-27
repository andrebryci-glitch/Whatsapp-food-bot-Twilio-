# whatsapp_bot/webhooks.py
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from twilio.twiml.messaging_response import MessagingResponse
from .utils import get_or_create_customer, add_to_temp_cart, clear_temp_cart, create_order_from_cart, get_payment_instructions, remove_from_temp_cart
from .commands.admin_commands import handle_admin_command
import json

def get_menu_text():
    """Returns formatted menu text from database."""
    from core.models import MenuItem
    
    items = MenuItem.objects.filter(is_available=True).order_by('id')
    
    if not items:
        return "📭 Nothing to order right now. Check back in 10 minutes! ⏰"
    
    lines = ["🍽️ **OUR MENU** 🍽️", "Reply with item numbers (e.g., '1, 3, 5')", ""]
    
    for item in items:
        lines.append(f"{item.id}. {item.name} - ₦{item.price:,}")
    
    lines.append("")
    lines.append("2. Send item numbers (e.g., '1, 3' or just '1 3')")
    lines.append("3. Type 'done' when finished")
    
    return "\n".join(lines)

@csrf_exempt
def twilio_webhook(request):
    if request.method == 'POST':
        incoming_message = request.POST.get('Body', '').strip()
        sender_number = request.POST.get('From', '')
        message_lower = incoming_message.lower()
        
        print(f"📱 From: {sender_number}, Message: '{incoming_message}'")
        
        customer = get_or_create_customer(sender_number)
        current_state = customer.current_state or 'START'
        
        # ====== ADMIN COMMANDS ======
        if customer.is_admin and incoming_message.startswith('/') and incoming_message != '/setaccount':

            from whatsapp_bot.commands.admin_commands import handle_admin_command
            reply_text = handle_admin_command(customer, incoming_message)

                # ====== ADMIN QUICK COMMANDS ======
        elif customer.is_admin and message_lower.startswith('confirmed '):
            # Format: "confirmed ORD001"
            try:
                order_id = message_lower.split()[1].upper()
                from .commands.admin_commands import confirm_payment
                reply_text = confirm_payment(order_id, customer)
            except IndexError:
                reply_text = "❌ Format: 'confirmed ORD001'"
        
        elif customer.is_admin and message_lower.startswith('ready '):
            # Format: "ready ORD001"
            try:
                order_id = message_lower.split()[1].upper()
                from core.models import Order
                
                try:
                    order = Order.objects.get(order_id=order_id)
                    
                    # Update status based on delivery method
                    if order.delivery_method == 'delivery':
                        new_status = 'out_for_delivery'
                        user_message = "Order is out for delivery 🚚 Kindly ensure your phone is active for rider contact."
                    else:  # pickup
                        new_status = 'ready_for_pickup'
                        user_message = "Order is ready for pickup! Bring your receipt to the restaurant."
                    
                    order.status = new_status
                    order.save()
                    
                    # Notify customer
                    print(f"📤 Would notify customer {order.customer.phone_number}: {user_message}")
                    
                    reply_text = f"✅ Order {order_id} marked as {new_status}. Customer notified."
                    
                except Order.DoesNotExist:
                    reply_text = f"❌ Order {order_id} not found."
                    
            except IndexError:
                reply_text = "❌ Format: 'ready ORD001'"
        
        elif customer.is_admin and message_lower in ['preparing', 'delivered', 'cancelled']:
            # Admin needs to specify which order
            reply_text = f"❌ Please specify order: '{message_lower} ORD001'"
        # ====== END ADMIN QUICK COMMANDS ======

                # ====== ADMIN ORDER CONFIRMATION ======
        elif customer.is_admin and (
            message_lower.startswith('confirmed ') or 
            (message_lower == 'confirmed' and customer.current_state.startswith('CONFIRM_'))
        ):
            if message_lower.startswith('confirmed '):
                order_id = message_lower.split()[1].upper()
            else:
                # Get order_id from customer's current_state
                order_id = customer.current_state.replace('CONFIRM_', '')
            
            from .commands.admin_commands import confirm_payment
            reply_text = confirm_payment(order_id, customer)
            
            # Reset admin state
            customer.current_state = 'START'
            customer.save()
        
                # ====== INTERACTIVE /SETACCOUNT FLOW ======
        elif customer.is_admin and incoming_message == '/setaccount':
            customer.current_state = 'AWAITING_BANK_NAME'
            customer.save()
            reply_text = "Bank Name:\nPlease enter the bank name (e.g., Zenith Bank, GTBank):"

        elif current_state == 'AWAITING_BANK_NAME' and customer.is_admin:
            bank_name = incoming_message
            customer.temp_data = json.dumps({'bank_name': bank_name})
            customer.current_state = 'AWAITING_ACCOUNT_NAME'
            customer.save()
            reply_text = "'Account Name:\nPlease enter Name on Account.'"

        elif current_state == 'AWAITING_ACCOUNT_NAME' and customer.is_admin:
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            account_name = incoming_message
            temp_data['account_name'] = account_name
            customer.temp_data = json.dumps(temp_data)
            customer.current_state = 'AWAITING_ACCOUNT_NUMBER'
            customer.save()
            reply_text = "Account Number:\nPlease enter the account number:"

        elif current_state == 'AWAITING_ACCOUNT_NUMBER' and customer.is_admin:
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            account_number = incoming_message
            
            from .commands.admin_commands import set_payment_account
            reply_text = set_payment_account(
                temp_data.get('bank_name', ''),
                temp_data.get('account_name', ''),
                account_number,
                customer
            )
            
            customer.current_state = 'START'
            customer.temp_data = ''
            customer.save()

        elif customer.is_admin and incoming_message == '/setaccount':
            customer.current_state = 'AWAITING_BANK_NAME'
            customer.save()
            reply_text = "🏦 Bank Name:\nPlease enter the bank name (e.g., Zenith Bank, GTBank):"

        elif current_state == 'AWAITING_BANK_NAME':
            bank_name = incoming_message
            customer.temp_data = json.dumps({'bank_name': bank_name})
            customer.current_state = 'AWAITING_ACCOUNT_NAME'
            customer.save()
            reply_text = "👤 Account Name:\nPlease enter the account holder name:"

        elif current_state == 'AWAITING_ACCOUNT_NAME':
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            account_name = incoming_message
            temp_data['account_name'] = account_name
            customer.temp_data = json.dumps(temp_data)
            customer.current_state = 'AWAITING_ACCOUNT_NUMBER'
            customer.save()
            reply_text = "Account Number:\nPlease enter the account number:"

        elif current_state == 'AWAITING_ACCOUNT_NUMBER':
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            account_number = incoming_message
            
            # Call the actual set_payment_account function
            from .commands.admin_commands import set_payment_account
            reply_text = set_payment_account(
                temp_data.get('bank_name', ''),
                temp_data.get('account_name', ''),
                account_number,
                customer
            )
            
            # Reset state
            customer.current_state = 'START'
            customer.temp_data = ''
            customer.save()

        # ====== CUSTOMER COMMANDS ======
        elif message_lower in ['hi', 'hello', 'hey', 'start']:
            clear_temp_cart(customer)
            reply_text = "Hello! Welcome to Food Bot. Send 'menu' to see what's available."
        
        elif message_lower == 'menu':
            customer.current_state = 'AWAITING_ITEM_SELECTION'  # ← ADD THIS
            customer.save()
            reply_text = get_menu_text()
        
        elif message_lower == 'order':
            customer.current_state = 'AWAITING_ITEM_SELECTION'
            customer.save()
            reply_text = f"{get_menu_text()}\n\n📝 Send item numbers to add (e.g., '2, 5, 7' or just '2 5 7'). Send 'done' when finished."
        
        elif current_state == 'AWAITING_ITEM_SELECTION':
            # Handle item selection (both "order 2,5,7" and just "2,5,7")
            if message_lower.startswith('order '):
                numbers_text = message_lower[6:]  # Remove "order "
            else:
                numbers_text = message_lower
            
            # Handle special commands first
            if numbers_text == 'done':
                cart = json.loads(customer.temp_cart) if customer.temp_cart else []
                if not cart:
                    reply_text = "🛒 Your cart is empty! Send 'order' to start ordering."
                else:
                    # NEW: Ask pickup or delivery FIRST
                    customer.current_state = 'AWAITING_DELIVERY_METHOD'  # NEW STATE
                    customer.save()
                    reply_text = """How would you like to receive your order?
                    • Delivery
                    • Pickup

                    Reply 'delivery' or 'pickup'"""

            elif numbers_text.startswith('remove '):
                # Handle "remove X" command
                try:
                    item_num = int(numbers_text.split()[1])
                    from core.models import MenuItem
                    try:
                        menu_item = MenuItem.objects.get(id=item_num, is_available=True)
                        new_cart = remove_from_temp_cart(customer, menu_item.name)
                        
                        if new_cart:
                            cart_summary = []
                            total = 0
                            for entry in new_cart:
                                cart_summary.append(f"  • {entry['item']} x{entry['quantity']} = ₦{entry['total_price']:,}")
                                total += entry['total_price']
                            
                            reply_text = f"🗑️ Removed {menu_item.name} from cart.\n\n🛒 **Updated Cart:**\n" + "\n".join(cart_summary)
                            reply_text += f"\n\n💰 **Total: ₦{total:,}**"
                            reply_text += "\n\nSend more items, 'remove X', 'clear', or 'done'."
                        else:
                            reply_text = "🛒 Cart is now empty. Send 'menu' to start over."
                            customer.current_state = 'START'
                            customer.save()
                    except MenuItem.DoesNotExist:
                        item_count = MenuItem.objects.filter(is_available=True).count()
                        reply_text = f"❌ Item {item_num} not found. We have {item_count} available items."
                except (ValueError, IndexError):
                    reply_text = "❌ Please use format 'remove X' (e.g., 'remove 2')."
            
            elif numbers_text == 'remove':
                # Show cart when user just types "remove"
                cart = json.loads(customer.temp_cart) if customer.temp_cart else []
                if cart:
                    cart_summary = []
                    for entry in cart:
                        from core.models import MenuItem
                        try:
                            menu_item = MenuItem.objects.get(name=entry['item'])
                            item_id = menu_item.id
                        except MenuItem.DoesNotExist:
                            item_id = '?'
                        cart_summary.append(f"  {item_id}. {entry['item']} x{entry['quantity']}")
                    
                    reply_text = "🗑️ **Which item to remove?**\n" + "\n".join(cart_summary)
                    reply_text += "\n\nSend 'remove X' where X is the item number above."
                else:
                    reply_text = "🛒 Your cart is empty. Nothing to remove."
            
            elif numbers_text == 'clear':
                # Ask for confirmation
                customer.temp_data = json.dumps({'confirm_clear': True})
                customer.save()
                reply_text = "⚠️ Are you sure you want to CLEAR your entire cart? This cannot be undone.\n\nType 'yes' to confirm or 'no' to cancel."
            
            elif numbers_text == 'yes':
                # Check if this is a clear confirmation
                temp_data = json.loads(customer.temp_data) if customer.temp_data else '{}'
                if json.loads(temp_data).get('confirm_clear'):
                    clear_temp_cart(customer)
                    reply_text = "🗑️ Cart cleared. Send 'menu' to start over."
                else:
                    reply_text = "I'm still learning! Try 'menu' to see what we have."
            
            elif numbers_text == 'no':
                # Cancel clear operation
                customer.temp_data = ''
                customer.save()
                cart = json.loads(customer.temp_cart) if customer.temp_cart else []
                if cart:
                    cart_summary = []
                    total = 0
                    for entry in cart:
                        cart_summary.append(f"  • {entry['item']} x{entry['quantity']} = ₦{entry['total_price']:,}")
                        total += entry['total_price']
                    
                    reply_text = "✅ Clear cancelled.\n\n🛒 **Your Cart:**\n" + "\n".join(cart_summary)
                    reply_text += f"\n\n💰 **Total: ₦{total:,}**\n\nSend more items, 'remove X', 'clear', or 'done'."
                else:
                    reply_text = "🛒 Your cart is empty. Send 'menu' to start over."
            
            else:
                # Handle item number selection
                numbers_text = numbers_text.replace(',', ' ').replace('  ', ' ')
                number_strings = numbers_text.strip().split()
                
                added_items = []
                errors = []
                
                for num_str in number_strings:
                    try:
                        item_num = int(num_str)
                        from core.models import MenuItem
                        try:
                            selected_item = MenuItem.objects.get(id=item_num, is_available=True)
                            cart = add_to_temp_cart(customer, selected_item.name, selected_item.price)
                            added_items.append(selected_item.name)
                        except MenuItem.DoesNotExist:
                            errors.append(f"Item {item_num} not found.")
                    except ValueError:
                        errors.append(f"'{num_str}' is not a valid number.")
                
                # Build response
                if added_items and not errors:
                    cart = json.loads(customer.temp_cart) if customer.temp_cart else []
                    cart_summary = []
                    total = 0
                    for entry in cart:
                        cart_summary.append(f"  • {entry['item']} x{entry['quantity']} = ₦{entry['total_price']:,}")
                        total += entry['total_price']
                    
                    items_list = ", ".join(added_items)
                    reply_text = f"✅ Added to cart: {items_list}\n\n🛒 **Your Cart:**\n" + "\n".join(cart_summary)
                    reply_text += f"\n\n💰 **Total: ₦{total:,}**"
                    reply_text += "\n\n🔧 **Manage Cart:**"
                    reply_text += "\n• To remove: Send 'remove X' (e.g., 'remove 2')"
                    reply_text += "\n• To clear all: Send 'clear'"
                    reply_text += "\n• To finish: Send 'done'"
                
                elif added_items and errors:
                    items_list = ", ".join(added_items)
                    error_list = "\n".join([f"❌ {e}" for e in errors])
                    item_count = MenuItem.objects.filter(is_available=True).count()
                    reply_text = f"✅ Added: {items_list}\n\n{error_list}\n\nWe have {item_count} available items."
                
                else:
                    item_count = MenuItem.objects.filter(is_available=True).count()
                    if item_count > 0:
                        reply_text = f"❌ No items added. We have {item_count} available items.\nExample: '2, 5, 7' or 'order 2 5 7'"
                    else:
                        reply_text = "📭 Nothing to order right now. Check back in 10 minutes! ⏰"
        
                # ====== NEW: Handle delivery method choice ======
        elif current_state == 'AWAITING_DELIVERY_METHOD':
            if message_lower == 'delivery':
                customer.current_state = 'AWAITING_ADDRESS'
                customer.temp_data = json.dumps({'delivery_method': 'delivery'})
                customer.save()
                reply_text = "📦 Please provide your delivery address:"
            
            elif message_lower == 'pickup':
                # Skip address, go directly to confirmation
                customer.temp_data = json.dumps({
                    'delivery_method': 'pickup',
                    'address': 'PICKUP - Kitchen Collection'
                })
                customer.current_state = 'AWAITING_PHONE'
                customer.save()
                reply_text = "📞 **Contact Number:**\nPlease provide an active phone number for delivery updates:"
                
                # Show order summary without delivery fee
                cart = json.loads(customer.temp_cart) if customer.temp_cart else []
                total = sum(item['total_price'] for item in cart)
                
                summary_lines = [
                    "✅ **ORDER SUMMARY** ✅",
                    "📍 **Pickup at kitchen** (no delivery fee)",
                    "",
                    "**Your items:**"
                ]
                
                for item in cart:
                    summary_lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                
                summary_lines.append(f"\n💰 **Total Amount: ₦{total:,}**")
                summary_lines.append("\nReply 'confirm' to place this order.")
                summary_lines.append("Reply 'cancel' to start over.")
                
                reply_text = "\n".join(summary_lines)
            
            else:
                reply_text = "❌ Please reply 'delivery' or 'pickup' only."
        # ====== END NEW BLOCK ======

        elif current_state == 'AWAITING_ADDRESS':
            # Save address and show summary
            address = incoming_message
            
            cart = json.loads(customer.temp_cart) if customer.temp_cart else []
            total = sum(item['total_price'] for item in cart)
            
            summary_lines = [
                "✅ **ORDER SUMMARY** ✅",
                f"📍 Delivery to: {address}",
                ""
            ]
            
            for item in cart:
                summary_lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
            
            summary_lines.append(f"\n💰 **Total Amount: ₦{total:,}**")
            summary_lines.append("\nReply 'confirm' to place this order.")
            summary_lines.append("Reply 'cancel' to start over.")
            
            customer.temp_data = json.dumps({'address': address})
            customer.current_state = 'AWAITING_CONFIRMATION'
            customer.save()
            
            reply_text = "\n".join(summary_lines)

        elif current_state == 'AWAITING_PHONE':
            phone_number = incoming_message
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            temp_data['phone'] = phone_number
            customer.temp_data = json.dumps(temp_data)
            customer.current_state = 'AWAITING_CONFIRMATION'
            customer.save()
            
            # Show order summary with phone
            cart = json.loads(customer.temp_cart) if customer.temp_cart else []
            total = sum(item['total_price'] for item in cart)
            
            summary_lines = [
                "✅ **ORDER SUMMARY** ✅",
                f"📍 Delivery to: {temp_data.get('address', 'No address')}",
                f"📞 Contact: {phone_number}",
                f"📦 Method: Delivery",
                ""
            ]
            
            for item in cart:
                summary_lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
            
            summary_lines.append(f"\n💰 **Total Amount: ₦{total:,}**")
            summary_lines.append("\nReply 'confirm' to place this order.")
            summary_lines.append("Reply 'cancel' to start over.")
            
            reply_text = "\n".join(summary_lines)
        
        elif message_lower == 'confirm' and current_state == 'AWAITING_CONFIRMATION':
             # Get address from temp_data
            temp_data = {}
            if customer.temp_data:
                if isinstance(customer.temp_data, str):
                    temp_data = json.loads(customer.temp_data)
                else:
                    temp_data = customer.temp_data
            
            address = temp_data.get('address', 'No address provided')
            
            order = create_order_from_cart(customer, address)
            
            if order:
                payment_msg = get_payment_instructions(order)
                reply_text = f"🎉 **ORDER CONFIRMED!** 🎉\n\n{payment_msg}"
            else:
                reply_text = "❌ Could not create order. Your cart might be empty. Send 'menu' to start over."
        
        elif message_lower.startswith('paid ') and len(message_lower.split()) >= 2:
            payer_name = ' '.join(incoming_message.split()[1:])
            reply_text = f"✅ Payment claim recorded for '{payer_name}'. An admin will verify your payment shortly. We'll notify you when your order status changes."
        
        elif message_lower == 'cancel':
            clear_temp_cart(customer)
            reply_text = "❌ Order cancelled. Send 'menu' to start over."

        elif message_lower == 'status':
            from core.models import Order
            # Get customer's latest order
            latest_order = Order.objects.filter(customer=customer).order_by('-created_at').first()
            
            if not latest_order:
                reply_text = "📭 You don't have any orders yet. Send 'menu' to order."
            else:
                status_messages = {
                    'pending': "⏳ Confirming payment...",
                    'payment_claimed': "⏳ Confirming payment...",
                    'paid': "👨‍🍳 Processing your order...",
                    'preparing': "👨‍🍳 Preparing your food...",
                    'out_for_delivery': "🚚 Order is out for delivery!",
                    'delivered': "✅ Order delivered! Enjoy your meal!",
                    'cancelled': "❌ Order cancelled."
                }
                
                status_text = status_messages.get(latest_order.status, "📦 Order received.")
                
                reply_text = f"""📦 **Order Status**
    Order ID: {latest_order.order_id}
    Status: {status_text}
    Amount: ₦{latest_order.total_price:,}

    Last updated: {latest_order.updated_at.strftime('%Y-%m-%d %H:%M')}"""
        
        else:
            # Fallback for unexpected input
            if current_state != 'START':
                state_help = {
                    'AWAITING_ITEM_SELECTION': "Send item numbers to add (e.g., '2, 5') or 'done' to finish.",
                    'AWAITING_ADDRESS': "Please send your delivery address.",
                    'AWAITING_CONFIRMATION': "Reply 'confirm' to place order or 'cancel' to cancel."
                }
                reply_text = state_help.get(current_state, f"Please complete your current action. (State: {current_state})")
            else:
                reply_text = "I'm still learning! Try 'menu' to see what we have."
        
        # Log what we WOULD send
        print(f"📤 WOULD REPLY:\n{reply_text}\n{'─' * 50}")

        
        # Create Twilio response
        resp = MessagingResponse()
        resp.message(reply_text)
        return HttpResponse(str(resp), content_type='application/xml')
    
    return HttpResponse("Food Bot webhook is ready.", status=200)