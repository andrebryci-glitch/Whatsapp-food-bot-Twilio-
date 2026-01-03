# whatsapp_bot/webhooks.py
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from twilio.twiml.messaging_response import MessagingResponse
from .utils import get_or_create_customer, add_to_temp_cart, clear_temp_cart, create_order_from_cart, get_payment_instructions, remove_from_temp_cart
from .commands.admin_commands import handle_admin_command

import json

def get_menu_text(pack_label="A"):
    """Returns formatted menu text from database."""
    from core.models import MenuItem
    
    items = MenuItem.objects.filter(is_available=True).order_by('id')
    
    if not items:
        return "📭 Nothing to order right now. Check back in 10 minutes! ⏰"
    
    lines = [f"*PACK {pack_label} - TODAY'S MENU* 🍽️", ""]
    
    for item in items:
        lines.append(f"{item.id}. {item.name} - ₦{item.price:,}")
    
    lines.append("")
    lines.append("📝 Send item numbers (e.g., '1, 3' or just '1 3')")
    
    return "\n".join(lines)

@csrf_exempt
def twilio_webhook(request):
    if request.method == 'POST':

        from core.models import MenuItem, Customer, Order, OrderItem, PaymentAccount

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
            # Start with Pack A
            customer.temp_data = json.dumps({'current_pack': 'A', 'packs': {}})
            customer.save()
            reply_text = "Hello! Welcome to Food Bot. Send 'menu' to see what's available."

                            # Put this AFTER hi/hello but BEFORE state handlers
        elif message_lower == 'clear':
            # COMPLETE RESET
            clear_temp_cart(customer)
            customer.selected_location = ''  # Also clear location
            customer.save()
            reply_text = "🗑️ **All orders cleared!**\n\nSend 'menu' to start fresh or 'hi' to choose location."
        
        elif message_lower == 'menu':
            # Get current pack from temp_data
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            current_pack = temp_data.get('current_pack', 'A')
            
            customer.current_state = 'AWAITING_ITEM_SELECTION'
            customer.save()
            reply_text = get_menu_text(current_pack)
        
        elif message_lower == 'order':
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            current_pack = temp_data.get('current_pack', 'A')
            
            customer.current_state = 'AWAITING_ITEM_SELECTION'
            customer.save()
            reply_text = f"{get_menu_text(current_pack)}\n\n📝 Send item numbers to add (e.g., '2, 5, 7' or just '2 5 7'). Send 'done' when finished."
        
        elif current_state == 'AWAITING_ITEM_SELECTION':
            # Handle item selection (both "order 2,5,7" and just "2,5,7")
            if message_lower.startswith('order '):
                numbers_text = message_lower[6:]  # Remove "order "
            else:
                numbers_text = message_lower
            
            # Handle special commands first
            if numbers_text == 'done':
                # Check if cart has items for current pack
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                current_pack = temp_data.get('current_pack', 'A')
                packs = temp_data.get('packs', {})
                
                # Check if current pack has items
                current_pack_items = packs.get(current_pack, [])
                
                if not current_pack_items:
                    reply_text = f"🛒 Pack {current_pack} is empty! Send 'menu' to add items."
                else:
                    # Show ALL packs summary
                    customer.current_state = 'AWAITING_PACK_CHOICE'
                    customer.save()
                    
                    lines = []
                    grand_total = 0
                    
                    # Show summary for each pack
                    for pack_name, cart_items in sorted(packs.items()):
                        if cart_items:  # Only show non-empty packs
                            pack_total = sum(item['total_price'] for item in cart_items)
                            grand_total += pack_total
                            
                            lines.append(f"🥡 *Pack {pack_name}:*")
                            for item in cart_items:
                                lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                            lines.append(f"  *Pack Total: ₦{pack_total:,}*")
                            lines.append("")  # Empty line between packs
                    
                    # Add grand total and options
                    lines.append(f"💰 *Grand Total: ₦{grand_total:,}*")
                    lines.append("")
                    lines.append("Would you like to:")
                    lines.append("1. Add another pack")
                    lines.append("2. Edit a pack")
                    lines.append("3. Proceed to checkout")
                    lines.append("")
                    lines.append("Reply '1', '2', or '3'")
                    
                    reply_text = "\n".join(lines)
            
            elif numbers_text == 'remove':
                # Show numbered cart for removal
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                current_pack = temp_data.get('current_pack', 'A')
                packs = temp_data.get('packs', {})
                cart_items = packs.get(current_pack, []) if packs else []
                
                if cart_items:
                    lines = [f"🗑️ *PACK {current_pack} - Remove Item*", ""]
                    
                    for i, item in enumerate(cart_items, 1):
                        lines.append(f"{i}. {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                    
                    lines.append("")
                    lines.append("Enter item number to remove (e.g., '1'):")
                    
                    customer.current_state = 'AWAITING_REMOVE_SELECTION'
                    customer.save()
                    reply_text = "\n".join(lines)
                else:
                    reply_text = f"🛒 Pack {current_pack} is empty. Nothing to remove."
            

            elif numbers_text == 'clear':
                # Ask for confirmation
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                current_pack = temp_data.get('current_pack', 'A')
                
                temp_data['confirm_clear_pack'] = current_pack
                customer.temp_data = json.dumps(temp_data)
                customer.save()
                
                reply_text = f"⚠️ Clear ALL items from Pack {current_pack}? This cannot be undone.\n\nType 'yes' to confirm or 'no' to cancel."
            
            elif numbers_text == 'yes':
                # Check if this is a clear confirmation
                temp_data = json.loads(customer.temp_data) if customer.temp_data else '{}'
                if isinstance(temp_data, str):
                    temp_data = json.loads(temp_data)
                
                pack_to_clear = temp_data.get('confirm_clear_pack')
                
                if pack_to_clear:
                    # Clear the specific pack
                    if 'packs' in temp_data and pack_to_clear in temp_data['packs']:
                        temp_data['packs'][pack_to_clear] = []
                    
                    # Remove confirmation flag
                    if 'confirm_clear_pack' in temp_data:
                        del temp_data['confirm_clear_pack']
                    
                    customer.temp_data = json.dumps(temp_data)
                    customer.current_state = 'AWAITING_ITEM_SELECTION'
                    customer.save()
                    
                    reply_text = f"🗑️ Pack {pack_to_clear} cleared. Send 'menu' to add items."
                else:
                    reply_text = "I'm still learning! Try 'menu' to see what we have."
            
            elif numbers_text == 'no':
                # Cancel clear operation
                temp_data = json.loads(customer.temp_data) if customer.temp_data else '{}'
                if isinstance(temp_data, str):
                    temp_data = json.loads(temp_data)
                
                if 'confirm_clear_pack' in temp_data:
                    del temp_data['confirm_clear_pack']
                
                customer.temp_data = json.dumps(temp_data)
                customer.save()
                
                pack_to_clear = temp_data.get('current_pack', 'A')
                packs = temp_data.get('packs', {})
                cart_items = packs.get(pack_to_clear, []) if packs else []
                
                if cart_items:
                    total = sum(item['total_price'] for item in cart_items)
                    
                    lines = [f"✅ Clear cancelled.", "", f"🥡 *Pack {pack_to_clear}*", ""]
                    
                    for i, item in enumerate(cart_items, 1):
                        lines.append(f"{i}. {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                    
                    lines.append("")
                    lines.append(f"*Pack Total: ₦{total:,}*")
                    lines.append("")
                    lines.append("*Manage Pack*")
                    
                    reply_text = "\n".join(lines)
                else:
                    reply_text = f"🛒 Pack {pack_to_clear} is empty. Send 'menu' to start over."
            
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
                            
                            # Add to cart with pack tracking
                            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                            current_pack = temp_data.get('current_pack', 'A')
                            
                            if 'packs' not in temp_data:
                                temp_data['packs'] = {}
                            
                            if current_pack not in temp_data['packs']:
                                temp_data['packs'][current_pack] = []
                            
                            # Check if item already in pack
                            item_found = False
                            for cart_item in temp_data['packs'][current_pack]:
                                if cart_item['item'] == selected_item.name:
                                    cart_item['quantity'] += 1
                                    cart_item['total_price'] = float(cart_item['quantity'] * selected_item.price)
                                    item_found = True
                                    break
                            
                            if not item_found:
                                temp_data['packs'][current_pack].append({
                                    'item': selected_item.name,
                                    'price': float(selected_item.price),
                                    'quantity': 1,
                                    'total_price': float(selected_item.price)  
                                })
                            
                            customer.temp_data = json.dumps(temp_data)
                            customer.save()
                            
                            added_items.append(selected_item.name)
                        except MenuItem.DoesNotExist:
                            errors.append(f"Item {item_num} not found.")
                    except ValueError:
                        errors.append(f"'{num_str}' is not a valid number.")
                
                # Build response
                if added_items and not errors:
                    temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                    current_pack = temp_data.get('current_pack', 'A')
                    packs = temp_data.get('packs', {})
                    cart_items = packs.get(current_pack, []) if packs else []
                    
                    total = sum(item['total_price'] for item in cart_items)
                    
                    lines = [f"✅ Added to Pack {current_pack}: {', '.join(added_items)}", ""]
                    lines.append(f"🥡 *Pack {current_pack}*")
                    
                    for i, item in enumerate(cart_items, 1):
                        lines.append(f"{i}. {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                    
                    lines.append("")
                    lines.append(f"*Pack Total: ₦{total:,}*")
                    lines.append("")
                    lines.append("*Manage Pack*")
                    
                    reply_text = "\n".join(lines)
                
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

        elif current_state == 'AWAITING_REMOVE_SELECTION':
                # Handle removal by number
                try:
                    # Clean the input - remove any non-digit characters
                    clean_input = ''.join(filter(str.isdigit, incoming_message))
                    if not clean_input:
                        raise ValueError
                    
                    remove_index = int(clean_input) - 1
                    
                    temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                    current_pack = temp_data.get('current_pack', 'A')
                    
                    if 'packs' not in temp_data:
                        temp_data['packs'] = {}
                    
                    if current_pack not in temp_data['packs']:
                        temp_data['packs'][current_pack] = []
                    
                    cart_items = temp_data['packs'][current_pack]
                    
                    if 0 <= remove_index < len(cart_items):
                        removed_item = cart_items.pop(remove_index)
                        
                        # Update temp_data
                        customer.temp_data = json.dumps(temp_data)
                        customer.current_state = 'AWAITING_ITEM_SELECTION'
                        customer.save()
                        
                        # Show updated cart with buttons context
                        total = sum(item['total_price'] for item in cart_items)
                        
                        lines = [
                            f"Removed: {removed_item['item']}",
                            "",
                            f"🥡 *Pack {current_pack} UPDATED*"
                        ]
                        
                        if cart_items:
                            for i, item in enumerate(cart_items, 1):
                                lines.append(f"{i}. {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                            
                            lines.append("")
                            lines.append(f"💰 *Pack Total: ₦{total:,}*")
                            lines.append("")
                            lines.append("*Manage Pack*")
                        else:
                            lines.append("🛒 Pack is now empty")
                        
                        reply_text = "\n".join(lines)
                    else:
                        reply_text = "❌ Invalid item number. Please try again."
                        
                except (ValueError, IndexError):
                    reply_text = "❌ Please enter a valid item number (e.g., '1')."
        
        # ====== PACK CHOICE (Add another pack, edit pack, or checkout) ======
        elif current_state == 'AWAITING_PACK_CHOICE':
            if message_lower == '1' or message_lower == 'add another pack':
                # Create next pack (A → B → C, etc.)
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                current_pack = temp_data.get('current_pack', 'A')
                
                # Get next pack letter
                next_pack = chr(ord(current_pack) + 1) if current_pack < 'Z' else 'A'
                
                temp_data['current_pack'] = next_pack
                customer.temp_data = json.dumps(temp_data)
                customer.current_state = 'AWAITING_ITEM_SELECTION'
                customer.save()
                
                reply_text = get_menu_text(next_pack)
            
            elif message_lower == '2' or message_lower == 'edit pack':
                # Ask which pack to edit
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                packs = temp_data.get('packs', {})
                
                lines = ["✏️ **Which pack would you like to edit?**", ""]
                
                for pack_name in sorted(packs.keys()):
                    if packs[pack_name]:  # Only show non-empty packs
                        lines.append(f"Pack {pack_name}")
                
                lines.append("")
                lines.append("Enter the pack letter (e.g., 'A', 'B'):")
                
                customer.current_state = 'AWAITING_PACK_SELECTION'
                customer.save()
                reply_text = "\n".join(lines)
            
            elif message_lower == '3' or message_lower == 'checkout':
                # Move to delivery method
                customer.current_state = 'AWAITING_DELIVERY_METHOD'
                customer.save()
                
                # Calculate total across all packs
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                packs = temp_data.get('packs', {})
                
                total_all_packs = 0
                pack_summaries = []
                
                for pack_name, cart_items in packs.items():
                    if cart_items:  # Only include non-empty packs
                        pack_total = sum(item['total_price'] for item in cart_items)
                        total_all_packs += pack_total
                        
                        pack_lines = [f"🥡 *Pack {pack_name}:*"]
                        for item in cart_items:
                            pack_lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                        pack_lines.append(f"  *Pack Total: ₦{pack_total:,}*")
                        pack_summaries.extend(pack_lines)
                
                lines = [
                    "✅ *CHECKOUT* ✅",
                    "",
                    *pack_summaries,
                    "",
                    f"💰 *GRAND TOTAL: ₦{total_all_packs:,}*",
                    "",
                    "How would you like to receive your order?",
                    "• Delivery",
                    "• Pickup",
                    "",
                    "Reply 'delivery' or 'pickup'"
                ]
                
                reply_text = "\n".join(lines)
            
            else:
                reply_text = "❌ Please reply '1' to add another pack, '2' to edit a pack, or '3' to checkout."
        
        # ====== Handle delivery method choice ======
        elif current_state == 'AWAITING_DELIVERY_METHOD':
            if message_lower == 'delivery':
                customer.current_state = 'AWAITING_ADDRESS'
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                temp_data['delivery_method'] = 'delivery'
                customer.temp_data = json.dumps(temp_data)
                customer.save()
                reply_text = "📦 Please provide your delivery address:"
            
            elif message_lower == 'pickup':
                # Skip address, go directly to phone
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                temp_data.update({
                    'delivery_method': 'pickup',
                    'address': 'PICKUP - Kitchen Collection'
                })
                customer.temp_data = json.dumps(temp_data)
                customer.current_state = 'AWAITING_PHONE'
                customer.save()
                
                # Show order summary
                packs = temp_data.get('packs', {})
                total_all_packs = 0
                
                for pack_name, cart_items in packs.items():
                    if cart_items:
                        pack_total = sum(item['total_price'] for item in cart_items)
                        total_all_packs += pack_total
                
                lines = [
                    "*ORDER SUMMARY* ⏳",
                    "📍 *Pickup at kitchen* (no delivery fee)",
                    "",
                    "*Your items:*"
                ]
                
                for pack_name, cart_items in packs.items():
                    if cart_items:
                        lines.append(f"\n🥡 *Pack {pack_name}:*")
                        for item in cart_items:
                            lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                
                lines.append(f"\n💰 *Total Amount: ₦{total_all_packs:,}*")
                lines.append("\n📞 *Contact Number:*")
                lines.append("Please provide an active phone number for updates:")
                
                reply_text = "\n".join(lines)
            
            else:
                reply_text = "❌ Please reply 'delivery' or 'pickup' only."
        
        # ====== Address and phone handling (remain mostly the same) ======
        elif current_state == 'AWAITING_ADDRESS':
            # Save address and show summary
            address = incoming_message
            
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            packs = temp_data.get('packs', {})
            total_all_packs = 0
            
            for pack_name, cart_items in packs.items():
                if cart_items:
                    pack_total = sum(item['total_price'] for item in cart_items)
                    total_all_packs += pack_total
            
            lines = [
                " *ORDER SUMMARY*⏳",
                f"📍 Delivery to: {address}",
                ""
            ]
            
            for pack_name, cart_items in packs.items():
                if cart_items:
                    lines.append(f"🥡 *Pack {pack_name}:*")
                    for item in cart_items:
                        lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
            
            lines.append(f"\n💰 **Total Amount: ₦{total_all_packs:,}**")
            lines.append("\n📞 **Contact Number:**")
            lines.append("Please provide an active phone number for delivery updates:")
            
            temp_data['address'] = address
            customer.temp_data = json.dumps(temp_data)
            customer.current_state = 'AWAITING_PHONE'
            customer.save()
            
            reply_text = "\n".join(lines)

        elif current_state == 'AWAITING_PHONE':
            phone_number = incoming_message
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            temp_data['phone'] = phone_number
            customer.temp_data = json.dumps(temp_data)
            customer.current_state = 'AWAITING_CONFIRMATION'  # NOW GO TO CONFIRMATION
            customer.save()
            
            # Show final order summary
            packs = temp_data.get('packs', {})
            delivery_method = temp_data.get('delivery_method', 'delivery')
            address = temp_data.get('address', 'No address')
            total_all_packs = 0
            
            for pack_name, cart_items in packs.items():
                if cart_items:
                    pack_total = sum(item['total_price'] for item in cart_items)
                    total_all_packs += pack_total
            
            lines = [
                "*FINAL ORDER REVIEW* ✅",
                f"📍 Delivery to: {address}",
                f"📞 Contact: {phone_number}",
                f"📦 Method: {delivery_method.title()}",
                ""
            ]
            
            for pack_name, cart_items in packs.items():
                if cart_items:
                    lines.append(f"🥡 *Pack {pack_name}:*")
                    for item in cart_items:
                        lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
            
            lines.append(f"\n💰 *Total Amount: ₦{total_all_packs:,}*")
            lines.append("\nReply 'confirm' to place this order.")
            lines.append("Reply 'cancel' to start over.")
            
            reply_text = "\n".join(lines)
        
        elif message_lower == 'confirm' and current_state == 'AWAITING_CONFIRMATION':
            # Get order data from temp_data
            temp_data = {}
            if customer.temp_data:
                if isinstance(customer.temp_data, str):
                    temp_data = json.loads(customer.temp_data)
                else:
                    temp_data = customer.temp_data
            
            # Create order from packs
            address = temp_data.get('address', 'No address provided')
            phone = temp_data.get('phone', '')
            delivery_method = temp_data.get('delivery_method', 'delivery')
            
            # Convert packs to cart format for create_order_from_cart
            all_items = []
            packs = temp_data.get('packs', {})
            
            for pack_name, cart_items in packs.items():
                if cart_items:
                    for item in cart_items:
                        all_items.append({
                            'item': item['item'],
                            'price': item['price'],
                            'quantity': item['quantity'],
                            'total_price': item['total_price']
                        })
            
            # Save packs data in customer for order creation
            customer.temp_cart = json.dumps(all_items)
            customer.save()
            
            # Add delivery method and phone to order data
            order_data = {
                'address': address,
                'phone': phone,
                'delivery_method': delivery_method,
                'packs': packs  # Store pack structure
            }
            
            # Create order (you'll need to modify create_order_from_cart to handle packs)
            order = create_order_from_cart(customer, address, order_data)
            
            if order:
                payment_msg = get_payment_instructions(order)
                reply_text = f"🎉 **ORDER CONFIRMED!** 🎉\n\n{payment_msg}"
                
                # Clear cart data
                clear_temp_cart(customer)
                customer.temp_data = ''
                customer.current_state = 'START'
                customer.save()
            else:
                reply_text = "❌ Could not create order. Your cart might be empty. Send 'menu' to start over."
        
        elif message_lower.startswith('paid ') and len(message_lower.split()) >= 2:
            payer_name = ' '.join(incoming_message.split()[1:])
            reply_text = f"✅ Payment claim recorded for '{payer_name}'. An admin will verify your payment shortly. We'll notify you when your order status changes."
        
        elif message_lower == 'cancel':
            clear_temp_cart(customer)
            customer.temp_data = ''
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
                
                    # ====== EDIT ORDER FLOW ======
        elif current_state == 'AWAITING_EDIT_CHOICE':
            if message_lower == 'edit_pack' or message_lower == '1':
                # Ask which pack to edit
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                packs = temp_data.get('packs', {})
                
                lines = ["✏️ **Which pack would you like to edit?**", ""]
                
                for pack_name in sorted(packs.keys()):
                    if packs[pack_name]:  # Only show non-empty packs
                        lines.append(f"Pack {pack_name}")
                
                lines.append("")
                lines.append("Enter the pack letter (e.g., 'A', 'B'):")
                
                customer.current_state = 'AWAITING_PACK_SELECTION'
                customer.save()
                reply_text = "\n".join(lines)
            
            elif message_lower == 'remove_pack' or message_lower == '2':
                # Ask which pack to remove
                temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
                packs = temp_data.get('packs', {})
                
                lines = ["🗑️ **Which pack would you like to remove?**", ""]
                
                for pack_name in sorted(packs.keys()):
                    if packs[pack_name]:  # Only show non-empty packs
                        lines.append(f"Pack {pack_name}")
                
                lines.append("")
                lines.append("Enter the pack letter to remove (e.g., 'A'):")
                
                customer.current_state = 'AWAITING_PACK_REMOVAL'
                customer.save()
                reply_text = "\n".join(lines)
            
            else:
                reply_text = "❌ Please choose: '1' to edit a pack or '2' to remove a pack."
        
        # ====== PACK SELECTION FOR EDITING ======
        elif current_state == 'AWAITING_PACK_SELECTION':
            # User enters pack letter (A, B, C, etc.)
            pack_letter = incoming_message.strip().upper()
            
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            packs = temp_data.get('packs', {})
            
            if pack_letter in packs and packs[pack_letter]:
                # Set this as current pack and go to item selection
                temp_data['current_pack'] = pack_letter
                customer.temp_data = json.dumps(temp_data)
                customer.current_state = 'AWAITING_ITEM_SELECTION'
                customer.save()
                
                # Show the pack with numbered items
                cart_items = packs[pack_letter]
                total = sum(item['total_price'] for item in cart_items)
                
                lines = [f"🥡 *Pack {pack_letter}*", ""]
                
                for i, item in enumerate(cart_items, 1):
                    lines.append(f"{i}. {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                
                lines.append("")
                lines.append(f"💰 *Pack Total: ₦{total:,}*")
                lines.append("")
                lines.append("*Manage Pack*")
                
                reply_text = "\n".join(lines)
            else:
                reply_text = f"❌ Pack {pack_letter} not found or is empty. Please enter a valid pack letter."
        
        # ====== PACK REMOVAL ======
        elif current_state == 'AWAITING_PACK_REMOVAL':
            # User enters pack letter to remove
            pack_letter = incoming_message.strip().upper()
            
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            packs = temp_data.get('packs', {})
            
            if pack_letter in packs:
                # Remove the pack
                del packs[pack_letter]
                temp_data['packs'] = packs
                
                # If no packs left, reset everything
                if not any(packs.values()):
                    clear_temp_cart(customer)
                    reply_text = "🗑️ All packs removed. Send 'menu' to start over."
                else:
                    # Save and show updated order summary
                    customer.temp_data = json.dumps(temp_data)
                    customer.current_state = 'AWAITING_PACK_CHOICE'
                    customer.save()
                    
                    # Show all remaining packs
                    lines = []
                    grand_total = 0
                    
                    for pack_name, cart_items in sorted(packs.items()):
                        if cart_items:
                            pack_total = sum(item['total_price'] for item in cart_items)
                            grand_total += pack_total
                            
                            lines.append(f"🥡 *Pack {pack_name}:*")
                            for item in cart_items:
                                lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                            lines.append(f"  *Pack Total: ₦{pack_total:,}*")
                            lines.append("")
                    
                    lines.append(f"💰 *Grand Total: ₦{grand_total:,}*")
                    lines.append("")
                    lines.append("Would you like to:")
                    lines.append("1. Add another pack")
                    lines.append("2. Proceed to checkout")
                    lines.append("")
                    lines.append("Reply '1' or '2'")
                    
                    reply_text = "\n".join(lines)
            else:
                reply_text = f"❌ Pack {pack_letter} not found. Please enter a valid pack letter."

                    # ====== EDIT ORDER COMMAND ======
        elif message_lower == 'edit' and current_state == 'AWAITING_CONFIRMATION':
            # Show edit options
            temp_data = json.loads(customer.temp_data) if customer.temp_data else {}
            packs = temp_data.get('packs', {})
            
            lines = ["✏️ **Edit Order Options**", ""]
            
            # Show all packs summary
            grand_total = 0
            for pack_name, cart_items in sorted(packs.items()):
                if cart_items:
                    pack_total = sum(item['total_price'] for item in cart_items)
                    grand_total += pack_total
                    
                    lines.append(f"🥡 *Pack {pack_name}:*")
                    for item in cart_items:
                        lines.append(f"  • {item['item']} x{item['quantity']} = ₦{item['total_price']:,}")
                    lines.append(f"  *Pack Total: ₦{pack_total:,}*")
                    lines.append("")
            
            lines.append(f"💰 *Grand Total: ₦{grand_total:,}*")
            lines.append("")
            lines.append("What would you like to do?")
            lines.append("1. Edit a pack (add/remove items)")
            lines.append("2. Remove an entire pack")
            lines.append("")
            lines.append("Reply '1' or '2'")
            
            customer.current_state = 'AWAITING_EDIT_CHOICE'
            customer.save()
            reply_text = "\n".join(lines)
        
        else:
            # Fallback for unexpected input
            if current_state != 'START':
                state_help = {
                    'AWAITING_ITEM_SELECTION': "Send item numbers to add (e.g., '2, 5') or 'done' to finish.",
                    'AWAITING_REMOVE_SELECTION': "Enter item number to remove (e.g., '1').",
                    'AWAITING_PACK_CHOICE': "Reply '1' to add another pack or '2' to checkout.",
                    'AWAITING_DELIVERY_METHOD': "Reply 'delivery' or 'pickup'.",
                    'AWAITING_ADDRESS': "Please send your delivery address.",
                    'AWAITING_PHONE': "Please provide your phone number.",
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