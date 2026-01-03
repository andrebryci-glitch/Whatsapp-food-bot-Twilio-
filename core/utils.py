import random
import string
from datetime import datetime
from django.utils import timezone

def generate_order_id():
    """Generate unique order ID"""
    timestamp = datetime.now().strftime('%y%m%d')
    random_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"ORD{timestamp}{random_str}"

def format_currency(amount):
    """Format amount as currency"""
    if isinstance(amount, (int, float)):
        return f"${amount:,.2f}"
    elif isinstance(amount, str):
        try:
            num = float(amount)
            return f"${num:,.2f}"
        except ValueError:
            return f"${amount}"
    else:
        return f"${amount}"

def format_phone_number(phone):
    """Format phone number consistently"""
    if not phone:
        return ""
    
    # Remove any non-digit characters
    digits = ''.join(filter(str.isdigit, str(phone)))
    
    # Add country code if missing (assuming Nigeria)
    if digits.startswith('0'):
        digits = '234' + digits[1:]
    elif len(digits) == 10:
        digits = '234' + digits
    
    return digits