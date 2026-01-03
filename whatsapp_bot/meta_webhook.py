# whatsapp_bot/meta_webhook.py
import json
import requests
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
import os
from dotenv import load_dotenv

load_dotenv()

META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN")
META_PHONE_NUMBER_ID = os.getenv("META_PHONE_NUMBER_ID")

print(f"🔑 Meta Token Loaded: {bool(META_ACCESS_TOKEN)}")

def send_whatsapp_message(to_number, message_text):
    """Send WhatsApp message via Meta Cloud API"""
    url = f"https://graph.facebook.com/v18.0/{META_PHONE_NUMBER_ID}/messages"
    
    headers = {
        'Authorization': f'Bearer {META_ACCESS_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    data = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text", 
        "text": {"body": message_text}
    }
    
    try:
        response = requests.post(url, headers=headers, json=data)
        print(f"📤 Sent: {message_text[:50]}...")
        return response.json()
    except Exception as e:
        print(f"❌ Meta API Error: {e}")
        return {"error": str(e)}

def send_whatsapp_buttons(to_number, message_text, buttons):
    """Send WhatsApp message with buttons"""
    url = f"https://graph.facebook.com/v18.0/{META_PHONE_NUMBER_ID}/messages"
    
    headers = {
        'Authorization': f'Bearer {META_ACCESS_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    button_objects = []
    for i, button_text in enumerate(buttons[:3]):
        button_objects.append({
            "type": "reply",
            "reply": {
                "id": f"btn_{i}",
                "title": button_text[:20]
            }
        })
    
    data = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": message_text[:1024]},
            "action": {"buttons": button_objects}
        }
    }
    
    try:
        response = requests.post(url, headers=headers, json=data)
        print(f"📤 Buttons sent: {buttons}")
        return response.json()
    except Exception as e:
        print(f"❌ Buttons Error: {e}")
        return send_whatsapp_message(to_number, message_text)

def send_whatsapp_list_menu(to_number, message_text, list_title, list_sections):
    """Send WhatsApp Interactive List Menu"""
    url = f"https://graph.facebook.com/v18.0/{META_PHONE_NUMBER_ID}/messages"
    
    headers = {
        'Authorization': f'Bearer {META_ACCESS_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    data = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": message_text},
            "action": {
                "button": "Choose Location 📍",
                "sections": list_sections
            }
        }
    }
    
    try:
        response = requests.post(url, headers=headers, json=data, timeout=10)
        response_data = response.json()
        
        if response.status_code == 200:
            print(f"✅ List menu sent: {list_title}")
        else:
            print(f"❌ List menu error {response.status_code}: {response_data}")
            
        return response_data
    except Exception as e:
        print(f"❌ List menu exception: {e}")
        return send_whatsapp_message(to_number, message_text)

def get_location_list_sections():
    """Returns formatted list sections for location selection"""
    locations = [
        {"id": "loc_aja", "title": "Abule Ijesha", "description": "Central Abule Ijesha branch"},
        {"id": "loc_yab", "title": "Akoka Yaba", "description": "Yaba main branch"},
        {"id": "loc_fes", "title": "R/A Festac", "description": "Festac Town branch"}
    ]
    
    section = {
        "title": "Select a Location",
        "rows": []
    }
    
    for loc in locations:
        section["rows"].append({
            "id": loc["id"],
            "title": loc["title"],
            "description": loc["description"]
        })
    
    return [section]

def get_buttons_for_context(bot_reply):
    """Return appropriate buttons based on bot's response context"""
    if not bot_reply:
        return None
    
    bot_reply_lower = bot_reply.lower()
    
    # Main welcome AFTER location selection
    if any(phrase in bot_reply_lower for phrase in ['welcome!', 'location set:', 'how can i help you today']):
        return ["📋 Menu", "📦 Order Status"]
    
    # Cart context - after adding items (Manage Pack)
    if "manage pack" in bot_reply_lower or ("pack" in bot_reply_lower and "total" in bot_reply_lower and "manage" in bot_reply_lower):
        return ["➕ Add More", "🗑️ Remove", "✅ Done"]
    
    # After removal - show cart again
    if "removed:" in bot_reply_lower and "pack" in bot_reply_lower:
        return ["➕ Add More", "🗑️ Remove", "✅ Done"]
    
    # Pack choice (add another pack, edit pack, or checkout) - FIXED
    if "would you like to:" in bot_reply_lower and ("add another pack" in bot_reply_lower or "proceed to checkout" in bot_reply_lower):
        return ["📦 Add Pack", "✏️ Edit Pack", "🚚 Checkout"]  # ADDED EDIT PACK
    
    # Empty cart or start over
    if any(phrase in bot_reply_lower for phrase in ['cart is empty', 'send \'menu\'', 'pack is empty', 'start over']):
        return ["📋 Menu"]
    
    # Delivery method choice
    if "how would you like to receive" in bot_reply_lower or "delivery or pickup" in bot_reply_lower:
        return ["🚚 Delivery", "🏪 Pickup"]
    
    # Order confirmation context - IMPROVE DETECTION
    if any(phrase in bot_reply_lower for phrase in [
        "final order review", 
        "reply 'confirm' to place this order",
        "order summary",
        "total amount: ₦"
    ]) and "reply 'confirm'" in bot_reply_lower:
        return ["✅ Confirm", "✏️ Edit Order", "❌ Cancel"]
    
    # Clear cart confirmation
    if "are you sure" in bot_reply_lower and "clear" in bot_reply_lower:
        return ["✅ Yes, Clear", "❌ No, Keep"]
    
    # Edit order context
    if "edit order options" in bot_reply_lower and "what would you like to do" in bot_reply_lower:
        return ["📝 Edit a Pack", "🗑️ Remove a Pack"]
    
    # Remove item prompt (showing numbered items)
    if "remove item" in bot_reply_lower and "enter item number" in bot_reply_lower:
        return None
    
    # Pack selection/removal context
    if any(phrase in bot_reply_lower for phrase in ["which pack would you like to edit", "which pack would you like to remove", "enter the pack letter"]):
        return None
    
    return None

@csrf_exempt
def meta_webhook(request):
    """Meta webhook with location selection"""
    if request.method == 'GET':
        hub_challenge = request.GET.get('hub.challenge')
        hub_verify_token = request.GET.get('hub.verify_token')
        
        if hub_verify_token == 'foodbot_verify_123':
            return HttpResponse(hub_challenge, status=200)
        return HttpResponse('Error', status=403)
    
    elif request.method == 'POST':
        try:
            data = json.loads(request.body)
            changes = data['entry'][0]['changes'][0]['value']
            
            if 'messages' in changes:
                message = changes['messages'][0]
                sender_number = message['from']
                
                # ====== INTERACTIVE MESSAGES (Buttons AND List Menu) ======
                if message.get('type') == 'interactive':
                    interactive_data = message.get('interactive', {})
                    
                    # Handle LIST REPLY (location selection)
                    if interactive_data.get('type') == 'list_reply':
                        list_reply = interactive_data.get('list_reply', {})
                        location_id = list_reply.get('id', '')
                        button_text = list_reply.get('title', '')
                        
                        print(f"📍 LIST REPLY: {sender_number} selected '{button_text}' (ID: {location_id})")
                        
                        # Save location
                        from .utils import get_or_create_customer
                        customer = get_or_create_customer(sender_number)
                        
                        location_map = {
                            "loc_aja": "Abule Ijesha",
                            "loc_yab": "Akoka Yaba", 
                            "loc_fes": "R/A Festac"
                        }
                        location_name = location_map.get(location_id, "Unknown")
                        customer.selected_location = location_name
                        customer.save()
                        
                        # Send welcome message with buttons
                        welcome_msg = f"📍 Location set: *{location_name}*\n\nWelcome! How can I help you today?"
                        result = send_whatsapp_buttons(sender_number, welcome_msg, ["📋 Menu", "📦 Order Status"])
                    
                    # Handle BUTTON REPLY (regular buttons)
                    elif interactive_data.get('type') == 'button_reply':
                        button_reply = interactive_data.get('button_reply', {})
                        button_text = button_reply.get('title', '')
                        
                        print(f"🟢 Button: {sender_number} tapped '{button_text}'")
                        
                        # Special handler for Order Status with no orders
                        if button_text == "📦 Order Status":
                            from .utils import get_or_create_customer
                            from core.models import Order
                            customer = get_or_create_customer(sender_number)
                            latest_order = Order.objects.filter(customer=customer).order_by('-created_at').first()
                            
                            if not latest_order:
                                result = send_whatsapp_buttons(
                                    sender_number,
                                    "📭 You don't have an active order in progress.\n\nClick below to order:",
                                    ["📋 Menu"]
                                )
                                return HttpResponse('OK', status=200) 
                            else:
                                # Route through webhooks.py
                                from .message_router import handle_meta_message
                                bot_reply = handle_meta_message(sender_number, "status")
                                result = send_whatsapp_message(sender_number, bot_reply)
                        
                        else:
                            # Map button text to commands
                            button_to_command = {
                                "📋 Menu": "menu",
                                "📦 Order Status": "status",
                                "➕ Add More": "menu",
                                "🗑️ Remove": "remove",
                                "✅ Done": "done",
                                "✏️ Edit Pack": "2",  # NEW - for editing pack during pack choice
                                "🚚 Checkout": "3",   # CHANGED from "2" to "3"

                                "🚚 Delivery": "delivery",
                                "🏪 Pickup": "pickup",

                                "✅ Confirm": "confirm",
                                "✏️ Edit Order": "edit",  # Goes to edit order flow
                                "❌ Cancel": "cancel",
                                "✅ Yes, Clear": "yes",
                                "❌ No, Keep": "no",
                                "📝 Edit a Pack": "edit_pack",
                                "🗑️ Remove a Pack": "remove_pack",
                            }
                            
                            command = button_to_command.get(button_text, button_text)
                            
                            # Route through webhooks.py
                            from .message_router import handle_meta_message
                            bot_reply = handle_meta_message(sender_number, command)
                            
                            # Check if we should show buttons
                            buttons = get_buttons_for_context(bot_reply)
                            
                            if buttons:
                                result = send_whatsapp_buttons(sender_number, bot_reply, buttons)
                            else:
                                result = send_whatsapp_message(sender_number, bot_reply)
                
                # ====== TEXT MESSAGES ======
                else:
                    message_text = message.get('text', {}).get('body', '').strip()
                    
                    # Skip empty interactive messages
                    if not message_text and message.get('type') == 'interactive':
                        print(f"📱 Interactive message, skipping text processing")
                        return HttpResponse('OK', status=200)
                    
                    print(f"📱 Text: {sender_number} said '{message_text}'")
                    
                    # Get customer
                    from .utils import get_or_create_customer
                    customer = get_or_create_customer(sender_number)
                    message_lower = message_text.lower()
                    
                    # ====== ALWAYS SHOW LOCATION FOR START COMMANDS ======
                    if message_lower in ['hi', 'hello', 'hey', 'start', '/start']:
                        # Clear any old location and show location selector
                        customer.selected_location = ''
                        customer.save()
                        print(f"📍 Showing location selector for {sender_number}")
                        
                        # Send location list menu
                        welcome_msg = "Welcome to Thiancee Restaurant! 👋 Please select the location closest to you."
                        list_sections = get_location_list_sections()
                        result = send_whatsapp_list_menu(sender_number, welcome_msg, "Select Location", list_sections)
                    
                    # ====== All other text messages ======
                    else:
                        # Route through webhooks.py
                        from .message_router import handle_meta_message
                        bot_reply = handle_meta_message(sender_number, message_text)
                        
                        # Check if we should show buttons
                        buttons = get_buttons_for_context(bot_reply)
                        
                        if buttons:
                            result = send_whatsapp_buttons(sender_number, bot_reply, buttons)
                        else:
                            result = send_whatsapp_message(sender_number, bot_reply)
            
            elif 'statuses' in changes:
                pass  # Ignore delivery statuses
            
            return HttpResponse('OK', status=200)
            
        except Exception as e:
            print(f"❌ Meta Webhook Error: {e}")
            import traceback
            traceback.print_exc()
            return HttpResponse('Error', status=500)