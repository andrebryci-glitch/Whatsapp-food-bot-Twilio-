# whatsapp_bot/message_router.py
import json
from .meta_webhook import send_whatsapp_message

def handle_meta_message(sender_number, message_text):
    """
    Actually route to your existing Twilio bot logic.
    """
    # Import your existing webhook
    from .webhooks import twilio_webhook
    
    # Create a mock Django request with Meta data in Twilio format
    from django.http import HttpRequest
    from io import StringIO
    
    request = HttpRequest()
    request.method = 'POST'
    
    # Convert Meta format to Twilio-like format
    request.POST = {
        'From': f'whatsapp:+{sender_number}',  # Twilio format
        'Body': message_text
    }
    
    # Call your existing bot logic
    response = twilio_webhook(request)
    
    # Extract the reply text from TwiML response
    content = response.content.decode('utf-8')
    
    # Method 1: Simple XML parsing
    import re
    # Remove XML tags and get text content
    clean_text = re.sub(r'<[^>]+>', '', content)
    clean_text = clean_text.strip()
    
    if clean_text and len(clean_text) > 5:  # Has actual content
        return clean_text
    else:
        # Method 2: Try to get content between <Message> tags
        match = re.search(r'<Message[^>]*>(.*?)</Message>', content, re.DOTALL)
        if match:
            message_content = match.group(1).strip()
            # Remove any remaining inner tags
            message_content = re.sub(r'<[^>]+>', '', message_content)
            return message_content
        else:
            # Fallback
            return "Bot processed your message."