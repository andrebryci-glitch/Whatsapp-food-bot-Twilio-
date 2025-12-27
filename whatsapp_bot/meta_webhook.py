# whatsapp_bot/meta_webhook.py
import json
import requests
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt

META_ACCESS_TOKEN = "EAAMR5MmjFHgBQdfWwNqONlYzV87NI7U7gljZABSu19dKKAXH8Is5Als8DCn9itvUZACkEwltS5nDbnpCZC9D7j6tKU6R4oTfeRqD3sLm3w0HwZBiWeaYZAEb5ZAk3LMQyjRpWzwUzcPAkW4FRtxl5CRxqpvGYARORPCLc6O2v3VV1Wq8otlHJajIMvVj9tXYTaFAZBCQbkMG2I66STEacKKtCoxjmjZCQQSR5c9aNhn4L3dcWJ6WdAe1KvGOo5ZBSQdKci3NRrlp9XzVUUxD61PWpT0IqfsLcdYnYKiraqgZDZD"  # YOUR TOKEN
META_PHONE_NUMBER_ID = "990480027471007"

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
        print(f"📤 Meta API Response: {response.status_code}")
        return response.json()
    except Exception as e:
        print(f"❌ Meta API Error: {e}")
        return {"error": str(e)}
# ====== END OF NEW FUNCTION ======


@csrf_exempt
def meta_webhook(request):
    if request.method == 'GET':
        hub_challenge = request.GET.get('hub.challenge')
        hub_verify_token = request.GET.get('hub.verify_token')
        
        if hub_verify_token == 'foodbot_verify_123':
            return HttpResponse(hub_challenge, status=200)
        return HttpResponse('Error', status=403)
    
    elif request.method == 'POST':
        # DEBUG: Print everything
        print("🚨 META WEBHOOK CALLED!")
        print(f"📦 Request body: {request.body}")
        
        try:
            data = json.loads(request.body)
            print("✅ Successfully parsed JSON")
            
            # Check if this is a MESSAGE or STATUS update
            changes = data['entry'][0]['changes'][0]['value']
            
            if 'messages' in changes:
                # This is an incoming message
                message = changes['messages'][0]
                sender_number = message['from']
                message_text = message['text']['body']
                
                print(f"📱 Meta MESSAGE: From {sender_number}, Text: '{message_text}'")
                
                # ====== AUTO-REPLY ======
                test_reply = f"🤖 Bot received: '{message_text}'"
                result = send_whatsapp_message(sender_number, test_reply)
                print(f"📤 Sent reply result: {result}")
                
            elif 'statuses' in changes:
                # This is a delivery status update (sent/delivered/read)
                status = changes['statuses'][0]
                print(f"📊 Meta STATUS: {status['status']} for message {status['id']}")
                
            else:
                print(f"🔍 Meta UNKNOWN: {changes.keys()}")
            
            return HttpResponse('OK', status=200)
            
        except json.JSONDecodeError as e:
            print(f"❌ JSON Error: {e}")
            return HttpResponse('Bad JSON', status=400)
            
        except KeyError as e:
            print(f"Meta parsing error: {e}")
            return HttpResponse('OK', status=200)