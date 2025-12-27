import os
from twilio.rest import Client
from django.conf import settings

class TwilioWhatsAppClient:
    def __init__(self):
        self.account_sid = settings.TWILIO_ACCOUNT_SID
        self.auth_token = settings.TWILIO_AUTH_TOKEN
        self.client = Client(self.account_sid, self.auth_token)
        self.whatsapp_number = settings.TWILIO_WHATSAPP_NUMBER
    
    def send_message(self, to_number, message):
        """Send WhatsApp message"""
        try:
            message = self.client.messages.create(
                body=message,
                from_=self.whatsapp_number,
                to=f'whatsapp:{to_number}'
            )
            return message.sid
        except Exception as e:
            print(f"Error sending WhatsApp message: {e}")
            return None